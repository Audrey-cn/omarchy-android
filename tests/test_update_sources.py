"""Source separation, stale APT, changed launchers and pre-activation Hermes checks."""

import contextlib
import hashlib
import io
import json
import os
import runpy
import subprocess
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.client import RemoteDisconnected
from pathlib import Path
from unittest.mock import Mock, call, patch
from urllib.error import HTTPError, URLError

BIN = Path(__file__).resolve().parents[1] / "core/bin"
updates = runpy.run_path(str(BIN / "omarchy-updates"))
hermes = runpy.run_path(str(BIN / "omarchy-install-hermes"))
launchers = runpy.run_path(str(BIN / "omarchy-fix-desktops"))
downloads = runpy.run_path(str(BIN / "omarchy-download.py"))
component = runpy.run_path(str(BIN / "omarchy-component-update"))
runtime_update = runpy.run_path(str(BIN / "omarchy-runtime-update"))


class AndroidMaintenanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir="/tmp", prefix="system-")
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.request = self.directory / "request"
        identity = patch.dict(os.environ, OMARCHY_RUNTIME_KIND="proot-app",
                              OMARCHY_ANDROID_UPDATES=temp.name)
        identity.start()
        self.addCleanup(identity.stop)

    def dispatch(self, *args, choice=""):
        def forbidden(*args, **kwargs):
            self.fail("Android maintenance touched live APT, desktop state or networking")

        main = updates["main"]
        output = io.StringIO()
        with (
            patch.dict(main.__globals__, cached=dict, ensure_dns=forbidden, apply_local_proxy=forbidden,
                       refresh=forbidden, apt=forbidden, apply_desktop=forbidden, save=forbidden),
            patch("sys.argv", ["omarchy-updates", *args]),
            patch("builtins.input", return_value=choice),
            patch("subprocess.run", forbidden),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
        ):
            result = main()
        return result, output.getvalue()

    def test_cli_menu_and_combined_apply_request_confirmation_before_any_changes(self):
        for args in (["apply", "apt"], ["apply", "all"], ["apply"], ["menu"]):
            with self.subTest(args=args):
                result, text = self.dispatch(*args, choice="2")
                self.assertEqual(result, os.EX_TEMPFAIL)
                self.assertIn("系统备份与回滚", text)
                self.assertIn("完整备份", text)
                self.assertNotIn("升级完成", text)
                self.assertEqual(self.request.read_bytes(), b"")
                self.request.unlink()
        result, text = self.dispatch("menu", choice="5")
        self.assertNotEqual(result, 0)
        self.assertNotIn("autoremove", text)
        self.assertFalse(self.request.exists())

    def test_older_apk_and_invalid_session_never_fall_back_to_live_apt(self):
        for directory in ("", str(self.directory / ".."), "/var/tmp/system-123"):
            with patch.dict(os.environ, OMARCHY_ANDROID_UPDATES=directory):
                result, text = self.dispatch("apply", "apt")
                self.assertEqual(result, 1)
                self.assertIn("更新 Android 应用", text)
        other = self.directory / "other"
        other.write_text("keep")
        self.request.symlink_to(other)
        self.assertEqual(self.dispatch("apply", "apt")[0], 1)
        self.assertEqual(other.read_text(), "keep")
        self.request.unlink()
        self.request.write_text("previous")
        self.assertTrue(updates["request_android_maintenance"]())
        self.assertEqual(self.request.read_text(), "previous")

    def test_non_app_runtimes_ignore_even_a_valid_android_session_path(self):
        apply = updates["apply_target"]
        for kind in ("proot", "chroot", ""):
            upgrade = Mock()
            with (self.subTest(kind=kind), patch.dict(os.environ, OMARCHY_RUNTIME_KIND=kind),
                  patch.dict(apply.__globals__, prepare_network=Mock(), apt_upgrade=upgrade,
                             refresh=lambda: {"apt": {"state": "current"}}, signal_waybar=Mock()),
                  contextlib.redirect_stdout(io.StringIO())):
                self.assertFalse(updates["request_android_maintenance"]())
                self.assertEqual(apply("apt"), 0)
                upgrade.assert_called_once_with()
                self.assertFalse(self.request.exists())


class ApplyDesktopTests(unittest.TestCase):
    def apply(self, initial, refreshed=None, fail_install=False):
        apply = updates["apply_desktop"]
        output = io.StringIO()

        def rows(states):
            return {
                name: updates["record"](name, states.get(name, "current"), installed="1", available="2")
                for name in ("desktop", *updates["RUNTIME_SOURCES"])
            }

        before = rows(initial)

        def check(name):
            if before[name]["state"] == "failed":
                raise RuntimeError("offline fixture")
            return before[name]

        with (
            tempfile.TemporaryDirectory() as temp,
            patch.dict(apply.__globals__, BIN=Path(temp), desktop=lambda: check("desktop"),
                       runtime=check, refresh=lambda: rows(refreshed or {}), signal_waybar=Mock()),
            patch("subprocess.run") as install,
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
        ):
            for name in ("omarchy-theme-engine.py", "omarchy-deck-bridge.py"):
                (Path(temp) / name).touch()
            if fail_install:
                install.side_effect = [None, subprocess.CalledProcessError(12, "fixture")]
            status = apply()
        return status, output.getvalue(), install.call_count

    def test_bad_component_prevents_install_and_success_message(self):
        for component in ("desktop", "browser", "graphics"):
            for state in ("failed", "interrupted", "incompatible", "unknown"):
                with self.subTest(component=component, state=state):
                    rc, text, calls = self.apply({"desktop": "available", component: state})
                    self.assertNotEqual(rc, 0)
                    self.assertEqual(calls, 0)
                    self.assertNotIn("已是最新", text)
                    self.assertNotIn("更新完成", text)

    def test_no_updates_is_a_successful_noop(self):
        rc, text, calls = self.apply({"browser": "ahead"})
        self.assertEqual((rc, calls), (0, 0))
        self.assertIn("已是最新", text)

    def test_successful_install_requires_fresh_component_receipts(self):
        rc, _, installs = self.apply({"desktop": "available", "graphics": "available"})
        self.assertEqual((rc, installs), (0, 2))  # no theme rewrite or session restart
        for state in ("failed", "available", "incompatible"):
            with self.subTest(state=state):
                rc, text, calls = self.apply({"graphics": "available"}, {"graphics": state})
                self.assertNotEqual(rc, 0)
                self.assertEqual(calls, 1)
                self.assertNotIn("更新完成", text)
                self.assertNotIn("已是最新", text)

    def test_menu_and_cli_check_report_runtime_errors(self):
        main = updates["main"]
        for action in ("menu", "check"):
            for state in ("failed", "interrupted", "incompatible"):
                rows = {key: updates["record"](key, "current")
                        for key in ("desktop", "apt", *updates["RUNTIME_SOURCES"])}
                rows["browser"]["state"] = state
                with (
                    self.subTest(action=action, state=state),
                    patch.dict(main.__globals__, ensure_dns=Mock(), apply_local_proxy=Mock(),
                               signal_waybar=Mock(), cached=dict, refresh=lambda: rows),
                    patch("sys.argv", ["omarchy-updates", action]),
                    patch("builtins.input", return_value="1"),
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    self.assertNotEqual(main(), 0)

    def test_waybar_does_not_call_a_failed_desktop_current_when_apt_has_updates(self):
        rows = {key: updates["record"](key, "current")
                for key in ("desktop", "apt", *updates["RUNTIME_SOURCES"])}
        rows["graphics"]["state"] = "failed"
        rows["apt"]["state"] = "available"
        with contextlib.redirect_stdout(io.StringIO()) as output:
            updates["waybar"](rows)
        self.assertNotIn("桌面环境: 已最新", json.loads(output.getvalue())["tooltip"])

    def test_partial_install_is_not_success(self):
        rc, text, calls = self.apply({"desktop": "available", "browser": "available"},
                                     fail_install=True)
        self.assertNotEqual(rc, 0)
        self.assertEqual(calls, 2)
        self.assertNotIn("更新完成", text)


class DownloadSetupTests(unittest.TestCase):
    def test_explicit_proxy_skips_loopback_probes(self):
        detect = downloads["detect_local_proxy"]
        with patch("socket.create_connection") as tcp:
            for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
                with self.subTest(key=key):
                    self.assertIsNone(detect(env={key: "http://configured:8080"}))
        tcp.assert_not_called()

    def test_proxy_detection_skips_closed_ports_and_requires_https(self):
        detect = downloads["detect_local_proxy"]
        failed, working = Mock(), Mock()
        failed.open.side_effect = URLError("CONNECT failed")
        working.open.return_value = io.BytesIO(b"robots")
        with (
            patch("socket.create_connection", side_effect=[ConnectionRefusedError(), Mock(), Mock()]) as tcp,
            patch("urllib.request.proxy_bypass", return_value=False),
            patch("urllib.request.build_opener", side_effect=[failed, working]) as build,
        ):
            self.assertEqual(detect(env={}), "http://127.0.0.1:7897")
        self.assertEqual(tcp.call_args_list, [
            call(("127.0.0.1", port), timeout=0.15) for port in (18888, 7890, 7897)
        ])
        self.assertEqual([args.args[0].proxies for args in build.call_args_list], [
            {"https": "http://127.0.0.1:7890"},
            {"https": "http://127.0.0.1:7897"},
        ])
        for opener in (failed, working):
            opener.open.assert_called_once_with("https://github.com/robots.txt", timeout=2.0)

    def test_apply_proxy_preserves_existing_bypass(self):
        apply_proxy = downloads["apply_local_proxy"]
        url = "http://127.0.0.1:7897"
        with (
            patch.dict(os.environ, {"NO_PROXY": "example.test"}, clear=True),
            patch.dict(apply_proxy.__globals__, detect_local_proxy=lambda: url),
        ):
            apply_proxy()
            for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
                self.assertEqual(os.environ[key], url)
            self.assertEqual(os.environ["no_proxy"], "127.0.0.1,localhost")
            self.assertEqual(os.environ["NO_PROXY"], "example.test")

    def test_dns_repairs_only_missing_empty_or_dangling_files_as_root(self):
        ensure = downloads["ensure_dns"]
        expected = (
            "nameserver 223.5.5.5\nnameserver 119.29.29.29\n"
            "nameserver 8.8.8.8\nnameserver 1.1.1.1\n"
        )
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            missing, empty, dangling, valid, link = (
                root / name for name in ("missing", "empty", "dangling", "valid", "link")
            )
            empty.touch()
            dangling.symlink_to(root / "absent")
            valid.write_text("nameserver 192.0.2.1\n")
            link.symlink_to(valid)
            with patch("os.geteuid", return_value=1000):
                ensure(missing)
                self.assertFalse(missing.exists())
            with patch("os.geteuid", return_value=0):
                for path in (missing, empty, dangling, valid, link):
                    ensure(path)
            for path in (missing, empty, dangling):
                self.assertEqual(path.read_text(), expected)
                self.assertFalse(path.is_symlink())
            self.assertTrue(link.is_symlink())
            self.assertFalse((root / "absent").exists())
            self.assertEqual(valid.read_text(), "nameserver 192.0.2.1\n")

    def test_dns_tolerates_permission_error_without_leaving_temp_file(self):
        with tempfile.TemporaryDirectory() as folder, patch("os.geteuid", return_value=0):
            path = Path(folder) / "resolv.conf"
            with patch("os.replace", side_effect=PermissionError("read-only resolver")):
                downloads["ensure_dns"](path)
            self.assertEqual(list(path.parent.iterdir()), [])


class AtomFallbackTests(unittest.TestCase):
    def test_desktop_catalog_uses_atom_after_transport_errors(self):
        catalog = component["catalog"]
        for error in (URLError("DNS failed"), TimeoutError("API timed out"), RemoteDisconnected()):
            with self.subTest(error=error), patch.dict(
                catalog.__globals__,
                fetch=Mock(side_effect=error),
                atom_desktop_versions=lambda: ["1.0.9", "1.0.10"],
                download_asset=lambda version, *_: json.dumps({"version": version}),
                validate_catalog=lambda data, _version: data,
            ):
                self.assertEqual(catalog(), {"version": "1.0.10"})

    def test_desktop_catalog_uses_atom_when_catalog_transport_fails(self):
        catalog = component["catalog"]
        index = [{"tag_name": "desktop-v1.0.10", "draft": False, "prerelease": False}]
        with patch.dict(
            catalog.__globals__,
            fetch=lambda *_: json.dumps(index),
            atom_desktop_versions=lambda: ["1.0.10"],
            download_asset=Mock(side_effect=[TimeoutError("catalog timed out"), b'{"version":"1.0.10"}']),
            validate_catalog=lambda data, _version: data,
        ):
            self.assertEqual(catalog(), {"version": "1.0.10"})

    def test_runtime_candidate_uses_atom_after_transport_errors(self):
        candidate = runtime_update["candidate"]
        for error in (URLError("DNS failed"), TimeoutError("API timed out"), RemoteDisconnected()):
            with self.subTest(error=error), patch.dict(
                candidate.__globals__,
                query=Mock(side_effect=error),
                atom_runtime_candidate=lambda pkg: ({"package": pkg}, ("official route",)),
            ):
                self.assertEqual(
                    candidate("omarchy-graphics-runtime"),
                    ({"package": "omarchy-graphics-runtime"}, ("official route",)),
                )

    def test_runtime_candidate_uses_atom_when_descriptor_transport_fails(self):
        candidate = runtime_update["candidate"]
        pkg = "omarchy-graphics-runtime"
        release = {
            "tag_name": "runtime-v1.0.0", "draft": False, "prerelease": False,
            "assets": [{"name": f"{pkg}_1.0.0_arm64.json"}],
        }
        with patch.dict(
            candidate.__globals__,
            query=lambda _: [release],
            asset_routes=lambda *_: ({"size": 50}, ("API route", "official route")),
            download=Mock(side_effect=TimeoutError("descriptor timed out")),
            atom_runtime_candidate=lambda name: ({"package": name}, ("Atom route",)),
        ):
            self.assertEqual(candidate(pkg), ({"package": pkg}, ("Atom route",)))


class UpdateSourcesTests(unittest.TestCase):
    def test_checks_overlap_and_apt_sources_wait_for_refresh(self):
        check = updates["check"]
        record = updates["record"]
        concurrent_checks = threading.Barrier(6, timeout=3)
        apt_finished = threading.Event()

        def independent(name):
            concurrent_checks.wait()
            return record(name, "current")

        def apt():
            concurrent_checks.wait()
            apt_finished.set()
            return record("apt", "failed")

        def third_party(name, apt_checked):
            if name == "firefox":
                self.assertTrue(apt_finished.is_set())
                self.assertFalse(apt_checked)
                return record(name, "failed")
            return independent(name)

        with patch.dict(
            check.__globals__, apt=apt, desktop=lambda: independent("desktop"),
            apk=lambda: independent("apk"), runtime=independent, third_party=third_party,
            THIRD_PARTY={"firefox": ("Firefox", "deb", "firefox"), "cc-switch": ("CC", "deb", "cc-switch")},
        ):
            rows = check()
        self.assertEqual(list(rows), ["apt", "desktop", "apk", "browser", "graphics", "firefox", "cc-switch"])
        for name in ("desktop", "apk", "browser", "graphics", "cc-switch"):
            self.assertEqual(rows[name]["state"], "current", rows[name])
        self.assertEqual(rows["firefox"]["state"], "failed")

    def test_apk_falls_back_to_highest_stable_atom_tag(self):
        apk = updates["apk"]
        repo = "https://github.com/Audrey-cn/omarchy-android"
        tags = ("v1.9.0", "desktop-v1.0.28", "v1.10.0", "v2.0.0-rc.1", "3.0.0", "runtime-v1.0.0")
        entries = "".join(
            f'<entry><title>{tag}</title><link rel="alternate" href="{repo}/releases/tag/{tag}"/></entry>'
            for tag in tags
        )
        feed = f'<feed xmlns="http://www.w3.org/2005/Atom">{entries}</feed>'.encode()
        for rejected in ("desktop-v1.0.27", "runtime-v1.0.0", "2.0.0", 403, 429):
            with self.subTest(latest=rejected):
                urls = []

                def fetch(url, *, timeout):
                    urls.append(url)
                    if url.endswith("/latest"):
                        if isinstance(rejected, int):
                            raise HTTPError(url, rejected, "rate limited", None, None)
                        return io.BytesIO(json.dumps({"tag_name": rejected}).encode())
                    return io.BytesIO(feed)

                with patch.dict(apk.__globals__, urlopen=fetch), patch.dict(
                    os.environ, OMARCHY_APK_VERSION_NAME="1.9.0",
                ):
                    row = apk()
                self.assertEqual(urls[-1], f"{repo}/releases.atom")
                self.assertEqual(row["available_version"], "1.10.0")
                self.assertEqual(row["state"], "available")

    def test_apk_uses_valid_latest_tag_without_fetching_atom(self):
        apk = updates["apk"]
        with patch.dict(os.environ, OMARCHY_APK_VERSION_NAME="1.9.0"), patch.dict(
            apk.__globals__, urlopen=lambda url, **kwargs: io.BytesIO(b'{"tag_name":"v1.10.0-beta.1"}'),
        ):
            row = apk()
        self.assertEqual(row["available_version"], "1.10.0-beta.1")
        self.assertEqual(row["state"], "available")

    def test_refresh_failure_skips_stale_package_list_but_checks_other_sources(self):
        check = updates["check"]
        calls = []

        def failure(args):
            calls.append(args)
            raise RuntimeError("mirror failed")

        with patch.dict(
            check.__globals__,
            command=failure,
            desktop=lambda: updates["record"]("desk", "available"),
            apk=lambda: updates["record"]("apk", "current"),
            THIRD_PARTY={},
            runtime=lambda kind: updates["record"](kind, "current"),
        ):
            rows = check()
        self.assertEqual(calls, [updates["APT_REFRESH"]])
        self.assertEqual(calls[0], [
            "apt-get", "-o", "APT::Update::Error-Mode=any", "-o", "Acquire::http::Timeout=15",
            "-o", "Acquire::https::Timeout=15", "-o", "Acquire::Retries=1", "update",
        ])
        self.assertEqual(rows["apt"]["state"], "failed")
        self.assertIn("mirror failed", rows["apt"]["detail"])
        self.assertEqual(rows["desktop"]["state"], "available")

    def test_runtime_checks_are_independent_and_preserve_source_details(self):
        check = updates["check"]

        def reply(args, **kwargs):
            self.assertEqual(args[:2], [BIN / "omarchy-runtime-update", "check"])
            self.assertEqual(args[-1], "--json")
            if args[2] == "graphics":
                return subprocess.CompletedProcess(args, 1, "", "release unreachable")
            return subprocess.CompletedProcess(
                args,
                0,
                json.dumps(
                    {
                        "state": "available",
                        "installed_version": "1",
                        "available_version": "2",
                        "checked_at": "2026-11-23T06:24:00Z",
                        "sha256": "digest",
                    }
                ),
                "",
            )

        with (
            patch.dict(
                check.__globals__,
                apt=lambda: updates["record"]("apt", "current"),
                desktop=lambda: updates["record"]("desk", "current"),
                apk=lambda: updates["record"]("apk", "current"),
                THIRD_PARTY={},
            ),
            patch("subprocess.run", reply),
        ):
            rows = check()
        self.assertEqual(rows["graphics"]["state"], "failed")
        self.assertIn("release unreachable", rows["graphics"]["detail"])
        self.assertEqual(rows["browser"]["state"], "available")
        self.assertEqual(rows["browser"]["installed_version"], "1")
        self.assertEqual(rows["browser"]["available_version"], "2")
        self.assertEqual(rows["browser"]["checked_at"], "2026-11-23T06:24:00+00:00")
        self.assertIn("digest", rows["browser"]["detail"])

    def test_waybar_partial_legacy_cache_needs_check(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            updates["waybar"]({"apt": updates["record"]("apt", "current")})
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["class"], "needs-check")
        self.assertEqual(payload["text"], "󰚰")
        self.assertNotEqual(payload["text"], "?")

    def test_waybar_core_paths_states_and_icons(self):
        base = {
            "apt": updates["record"]("apt", "current"),
            "desktop": updates["record"]("desktop", "current", installed="1.0.9"),
            "graphics": updates["record"]("graphics", "not-installed"),
            "browser": updates["record"]("browser", "not-installed"),
        }
        # All current -> hidden icon
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            updates["waybar"](base)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["class"], "up-to-date")
        self.assertEqual(payload["text"], "")

        # Interrupted desktop -> amber warning icon
        interrupted = dict(base, desktop=updates["record"]("desktop", "interrupted"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            updates["waybar"](interrupted)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["class"], "interrupted")
        self.assertEqual(payload["text"], "")

        # Available update -> accented update icon
        avail = dict(base, apt=updates["record"]("apt", "available", detail="foo/noble 1.0"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            updates["waybar"](avail)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["class"], "has-updates")
        self.assertEqual(payload["text"], "󰚰")

    def test_failed_desktop_stops_combined_upgrade(self):
        apply = updates["apply_target"]
        apt = Mock()
        with patch.dict(apply.__globals__, prepare_network=Mock(), apply_desktop=lambda: 1, apt_upgrade=apt):
            self.assertEqual(apply("all"), 1)
        apt.assert_not_called()

    def test_system_upgrade_preserves_conffiles_and_user_confirmation(self):
        upgrade = updates["apt_upgrade"]
        with (tempfile.TemporaryDirectory() as directory,
              patch.dict(upgrade.__globals__, CACHE=Path(directory) / "cache.json",
                         cached=dict, apt=lambda: updates["record"]("APT", "available")),
              patch("subprocess.run") as process, contextlib.redirect_stdout(io.StringIO())):
            upgrade()
        args = process.call_args.args[0]
        self.assertIn("--no-remove", args)
        self.assertIn("Dpkg::Options::=--force-confold", args)
        self.assertNotIn("-y", args)
        self.assertEqual(args[-1], "upgrade")

    def test_apt_failure_stops_upgrade(self):
        menu = updates["menu"]
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                menu.__globals__,
                CACHE=Path(directory) / "cache.json",
                prepare_network=Mock(),
                cached=dict,
                apt=lambda: (_ for _ in ()).throw(RuntimeError("mirror failed")),
            ),
            patch("builtins.input", return_value="2"),
            patch(
                "subprocess.run",
                side_effect=subprocess.CalledProcessError(100, "apt-get"),
            ) as proc,
            contextlib.redirect_stdout(io.StringIO()),
            self.assertRaisesRegex(RuntimeError, "mirror failed"),
        ):
            menu()
        proc.assert_not_called()

    def test_apt_candidate_must_be_backed_by_registered_source(self):
        query = updates["apt_candidate"]
        policy = """firefox:
  Candidate: 10
  Version table:
 *** 10 100
        100 /var/lib/dpkg/status
     9 500
        500 https://packages.mozilla.org/apt mozilla/main arm64 Packages"""
        with patch.dict(query.__globals__, command=lambda args: policy):
            self.assertIsNone(query("firefox"))
        with patch.dict(
            query.__globals__,
            command=lambda args: policy.replace(
                "100 /var/lib/dpkg/status",
                "500 https://packages.mozilla.org/apt mozilla/main arm64 Packages",
            ),
        ):
            self.assertEqual(query("firefox"), "10")

    def test_cached_success_expires(self):
        read = updates["cached"]
        row = updates["record"]("apt", "current")
        row["checked_at"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "sources.json"
            file.write_text(json.dumps({"apt": row}))
            with patch.dict(read.__globals__, CACHE=file):
                self.assertEqual(read()["apt"]["state"], "stale")

    def test_changed_launcher_and_user_override_survive_hook(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            user = root / "custom.desktop"
            user.write_text("personal")
            launchers["publish"](root, "test", "Test", "/bin/sh", "/bin/sh")
            project = root / "omarchy-android-test.desktop"
            self.assertIn("TryExec=", project.read_text())
            project.write_text("mine")
            launchers["publish"](root, "test", "Test", "/bin/sh", "/bin/sh")
            self.assertEqual(
                (project.read_text(), user.read_text()), ("mine", "personal")
            )

    def test_unsupported_archive_never_executes_or_replaces_live_tree(self):
        install = hermes["install"]
        with tempfile.TemporaryDirectory() as directory:
            opt = Path(directory)
            live = opt / "hermes-desktop"
            live.mkdir()
            (live / "Hermes").write_bytes(b"original")
            model = opt / "profile.json"
            model.write_bytes(b"user data")

            def download(args, check):
                self.assertEqual(args[0], "curl")
                Path(args[args.index("-o") + 1]).write_bytes(b"unknown package")

            with (
                patch.dict(
                    install.__globals__, OPT=opt, REPAIR={"inspect": lambda path: None}
                ),
                patch("subprocess.run", download),
                self.assertRaisesRegex(ValueError, "SHA256"),
            ):
                install()
            self.assertEqual((live / "Hermes").read_bytes(), b"original")
            self.assertEqual(model.read_bytes(), b"user data")

    def test_unknown_existing_hermes_stops_before_any_network_or_write(self):
        install = hermes["install"]
        with tempfile.TemporaryDirectory() as directory:
            opt = Path(directory)
            live = opt / "hermes-desktop"
            live.mkdir()
            (live / "version").write_text("unreviewed")
            with (
                patch.dict(install.__globals__, OPT=opt),
                patch("subprocess.run") as call,
                self.assertRaisesRegex(RuntimeError, "Unsupported Hermes"),
            ):
                install()
            call.assert_not_called()
            self.assertEqual((live / "version").read_text(), "unreviewed")

    def test_hermes_recovery_keeps_personal_files_in_both_generations(self):
        activate, recover = hermes["activate"], hermes["recover"]

        def fixture_exchange(first, second):
            transient = first.parent / "fixture-swap"
            first.rename(transient)
            second.rename(first)
            transient.rename(second)

        with tempfile.TemporaryDirectory() as directory:
            opt = Path(directory)
            live = opt / "hermes-desktop"
            live.mkdir()
            (live / "user-extension").write_bytes(b"keep original")
            with (
                patch.dict(activate.__globals__, OPT=opt, exchange=fixture_exchange),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                with tempfile.TemporaryDirectory(dir=opt) as stage:
                    candidate = Path(stage) / "new"
                    candidate.mkdir()
                    activate(candidate, live)
                backup = opt / ".omarchy-hermes-recovery/tree"
                self.assertEqual(
                    (backup / "user-extension").read_bytes(), b"keep original"
                )
                (live / "later-edit").write_bytes(b"keep replacement")
                recover()
                self.assertEqual(
                    (live / "user-extension").read_bytes(), b"keep original"
                )
                self.assertEqual(
                    (backup / "later-edit").read_bytes(), b"keep replacement"
                )
                recover()
                self.assertTrue((live / "user-extension").exists())

    def test_unsupported_hermes_exchange_leaves_original_active_and_retryable(self):
        activate = hermes["activate"]
        with tempfile.TemporaryDirectory() as directory:
            opt = Path(directory)
            live = opt / "hermes-desktop"
            live.mkdir()
            (live / "custom").write_text("keep")
            candidate = opt / "new"
            candidate.mkdir()
            with (
                patch.dict(
                    activate.__globals__,
                    exchange=lambda *_: (_ for _ in ()).throw(OSError("unsupported")),
                ),
                self.assertRaisesRegex(OSError, "unsupported"),
            ):
                activate(candidate, live)
            self.assertEqual((live / "custom").read_text(), "keep")
            self.assertTrue(candidate.is_dir())
            self.assertFalse((opt / ".omarchy-hermes-recovery").exists())

    def test_cc_asset_api_identity_is_bound_to_release_id_and_repository(self):
        release = updates["cc_release"]
        asset = {
            "id": 42,
            "name": "CC-Switch-v1.2.3-Linux-arm64.deb",
            "browser_download_url": "https://github.com/farion1231/cc-switch/releases/download/v1.2.3/CC-Switch-v1.2.3-Linux-arm64.deb",
            "size": 4,
            "digest": "sha256:" + "0" * 64,
        }
        for resource in (
            "https://api.github.com/repos/other/cc-switch/releases/assets/42",
            "https://api.github.com/repos/farion1231/cc-switch/releases/assets/43",
        ):
            reply = json.dumps(
                {"tag_name": "v1.2.3", "assets": [{**asset, "url": resource}]}
            ).encode()
            with (
                self.subTest(resource=resource),
                patch.dict(
                    release.__globals__,
                    urlopen=lambda *args, reply=reply, **kwargs: io.BytesIO(reply),
                ),
                self.assertRaisesRegex(ValueError, "identity"),
            ):
                release()

    def test_cc_prefers_api_octet_stream_and_falls_back_only_on_transport_failure(self):
        download = updates["download_cc_asset"]
        api = "https://api.github.com/repos/farion1231/cc-switch/releases/assets/42"
        web = "https://github.com/farion1231/cc-switch/releases/download/v1.2.3/CC-Switch-v1.2.3-Linux-arm64.deb"
        content = b"test bytes"
        asset = {
            "url": api,
            "browser_download_url": web,
            "size": len(content),
            "digest": "sha256:" + hashlib.sha256(content).hexdigest(),
        }
        for blocked in (True, False):
            calls = []

            def fetch(request, timeout, calls=calls, blocked=blocked):
                if not calls:
                    calls.append(request.full_url)
                    self.assertEqual(
                        request.get_header("Accept"), "application/octet-stream"
                    )
                    if blocked:
                        raise TimeoutError("API timeout")
                else:
                    calls.append(request)
                return io.BytesIO(content)

            with (
                self.subTest(blocked=blocked),
                tempfile.TemporaryDirectory() as temp,
                patch.dict(download.__globals__, urlopen=fetch),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                target = Path(temp) / "release.deb"
                download(asset, target)
                self.assertEqual(target.read_bytes(), content)
                self.assertEqual(calls, [api, web] if blocked else [api])

    def test_damaged_cc_asset_never_reaches_dpkg_or_apt(self):
        install = updates["install_cc"]
        release = (
            "1.2.3",
            {
                "browser_download_url": "https://example.test/a.deb",
                "url": "https://api.github.com/repos/farion1231/cc-switch/releases/assets/42",
                "size": 4,
                "digest": "sha256:" + ("0" * 64),
            },
        )
        with (
            patch.dict(
                install.__globals__,
                deb_version=lambda name: "1.2.2",
                cc_release=lambda: release,
                urlopen=lambda *a, **kw: io.BytesIO(b"fake"),
            ),
            patch(
                "subprocess.run", return_value=subprocess.CompletedProcess([], 0)
            ) as proc,
            self.assertRaisesRegex(ValueError, "integrity"),
        ):
            install()
        self.assertEqual(proc.call_count, 1)
        self.assertEqual(proc.call_args.args[0][0], "dpkg")
        self.assertIn("--compare-versions", proc.call_args.args[0])


class MatchingRefsDiscoveryTests(unittest.TestCase):
    def test_desktop_api_discovers_versions_from_matching_refs(self):
        api_versions = component["api_desktop_versions"]
        refs = [
            {"ref": "refs/tags/desktop-v1.0.33"},
            {"ref": "refs/tags/desktop-v1.0.34"},
            {"ref": "refs/tags/desktop-v1.0.35-rc1"},
        ]
        with patch.dict(api_versions.__globals__, fetch=lambda url, _cap: json.dumps(refs)):
            self.assertEqual(api_versions(), ["1.0.33", "1.0.34"])

    def test_runtime_api_discovers_candidate_via_matching_refs(self):
        api_candidate = runtime_update["api_runtime_candidate"]
        pkg = "omarchy-graphics-runtime"
        deb_sha = "a" * 64
        meta = {
            "asset": f"{pkg}_1.0.0_arm64.deb",
            "package": pkg,
            "version": "1.0.0",
            "architecture": "arm64",
            "bytes": 123,
            "sha256": deb_sha,
        }
        api_base = runtime_update["API"]
        web_base = runtime_update["BASE"] + "runtime-v1.0.0/"
        release = {
            "tag_name": "runtime-v1.0.0",
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": f"{pkg}_1.0.0_arm64.json",
                    "id": 1,
                    "size": 50,
                    "url": f"{api_base}/assets/1",
                    "browser_download_url": f"{web_base}{pkg}_1.0.0_arm64.json",
                },
                {
                    "name": f"{pkg}_1.0.0_arm64.deb",
                    "id": 2,
                    "size": 123,
                    "url": f"{api_base}/assets/2",
                    "browser_download_url": f"{web_base}{pkg}_1.0.0_arm64.deb",
                    "digest": "sha256:" + deb_sha,
                },
            ],
        }

        def fake_query(url):
            if "matching-refs" in url:
                return [{"ref": "refs/tags/runtime-v1.0.0"}]
            if url.endswith("/tags/runtime-v1.0.0"):
                return release
            raise AssertionError("Unexpected URL: " + url)

        with patch.dict(
            api_candidate.__globals__,
            query=fake_query,
            download=lambda *a, **kw: json.dumps(meta).encode(),
        ):
            got_meta, routes = api_candidate(pkg)
        self.assertEqual(got_meta["version"], "1.0.0")
        self.assertTrue(any("runtime-v1.0.0" in r for r in routes))


if __name__ == "__main__":
    unittest.main()
