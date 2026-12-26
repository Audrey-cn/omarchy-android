"""Exercise real release bytes and the guest update transaction in a disposable tree."""

import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]


def load(name, relative):
    loader = importlib.machinery.SourceFileLoader(name, str(REPO / relative))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


builder = load("desktop_builder", "scripts/build-desktop-component.py")
updater = load("desktop_updater", "core/bin/omarchy-component-update")


def package_files(path):
    archive = subprocess.check_output(["ar", "p", path, "data.tar.gz"])
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tf:
        contents = {}
        for item in tf:
            if item.isfile():
                assert item.name.startswith("./" + builder.PREFIX)
                contents[item.name[len(builder.PREFIX) + 2 :]] = tf.extractfile(
                    item
                ).read()
        return contents


class DesktopComponent(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for name, rel in [
            ("PRIVATE", "usr/lib/omarchy-android/desktop"),
            ("LAUNCH", "usr/local/bin"),
            ("STATE", "var/lib/omarchy-android/desktop-updater"),
        ]:
            ctx = patch.object(updater, name, self.root / rel)
            ctx.start()
            self.addCleanup(ctx.stop)
        updater.LAUNCH.mkdir(parents=True)
        self.installed = None
        self.fail_configure = False
        for name, value in [
            ("package_state", self.pkg_status),
            ("run", self.run_dpkg),
            ("inspect_package", self.inspect_package),
        ]:
            ctx = patch.object(updater, name, value)
            ctx.start()
            self.addCleanup(ctx.stop)
        ctx = patch.object(updater.os, "geteuid", return_value=0)
        ctx.start()
        self.addCleanup(ctx.stop)
        self.cat, self.archive = self.build("1.0.0")
        self.config = self.root / "root/.config/hermes/model"
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(b"personal fixture")

    def build(self, version):
        out = self.root / version
        builder.build(version, out, "desktop menu fix")
        cat = json.loads((out / "desktop-component.json").read_text())
        return cat, out / cat["filename"]

    def pkg_status(self):
        return self.installed or (None, None)

    def inspect_package(self, path, cat):
        files = package_files(path)
        raw_manifest = files.pop("manifest.json")
        manifest = json.loads(raw_manifest)
        self.assertEqual(
            manifest["files"], {k: updater.digest(v) for k, v in files.items()}
        )
        return (
            manifest,
            json.loads(files["ownership.json"])["legacy_sha256"],
            updater.digest(raw_manifest),
        )

    def run_dpkg(self, executable, action, arg):
        self.assertEqual(executable, "dpkg")
        if action == "--install":
            files = package_files(arg)
            version = json.loads(files["manifest.json"])["version"]
            for name, data in files.items():
                path = updater.PRIVATE / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            self.installed = ("iU " if self.fail_configure else "ii ", version)
            if self.fail_configure:
                raise ValueError("simulated interruption after unpack")
        else:
            self.assertEqual(action, "--remove")
            shutil.rmtree(updater.PRIVATE)
            self.installed = None

    def install(self, cat=None, path=None):
        with patch.object(
            updater, "download_asset", return_value=(path or self.archive).read_bytes()
        ):
            updater.install(cat or self.cat)

    def test_owned_api_assets_use_binary_accept_for_explicit_version(self):
        from unittest.mock import MagicMock

        names = ["desktop-component.json", self.cat["filename"]]
        urls = [updater.API + "/assets/" + str(i) for i in (71, 72)]
        assets = [dict(name=n, id=i, url=u) for n, i, u in zip(names, (71, 72), urls)]
        tag_url = updater.API + "/tags/desktop-v1.0.0"
        release = dict(
            tag_name="desktop-v1.0.0", draft=False, prerelease=False, assets=assets
        )
        calls = []

        def serve(req, timeout):
            calls.append((req.full_url, req.get_header("Accept")))
            data = {
                tag_url: json.dumps(release).encode(),
                urls[0]: json.dumps(self.cat).encode(),
                urls[1]: b"pkg",
            }
            conn = MagicMock()
            conn.__enter__.return_value = conn
            conn.geturl.return_value = req.full_url
            conn.read.return_value = data[req.full_url]
            return conn

        updater.release_assets.cache_clear()
        self.addCleanup(updater.release_assets.cache_clear)
        with patch.object(updater.urllib.request, "urlopen", side_effect=serve):
            self.assertEqual(updater.catalog("1.0.0"), self.cat)
            self.assertEqual(updater.download_asset("1.0.0", names[1], 4), b"pkg")
            self.assertEqual(
                calls,
                [
                    (tag_url, "application/json"),
                    (urls[0], "application/octet-stream"),
                    (urls[1], "application/octet-stream"),
                ],
            )
            updater.release_assets.cache_clear()
            assets[0]["url"] = (
                "https://api.github.com/repos/untrusted/repo/releases/assets/71"
            )
            with self.assertRaisesRegex(ValueError, "asset API identity"):
                updater.catalog("1.0.0")

    def test_release_bytes_and_layout(self):
        cat2, archive2 = self.build("1.0.0")
        self.assertEqual(self.cat, cat2)
        self.assertEqual(self.cat["sha256"], updater.digest(archive2.read_bytes()))
        self.assertEqual(self.cat["size"], archive2.stat().st_size)
        files = package_files(archive2)
        self.assertIn("defaults/sway/config", files)
        self.assertIn("bin/omarchy-menu-ui", files)
        self.assertIn("LICENSE", files)
        self.assertEqual(self.cat["compatibility"]["min_apk_version_code"], 64)

    def test_pocket_server_is_packaged_and_activated_for_existing_guests(self):
        name = "omarchy-pocket-server"
        archive = subprocess.check_output(["ar", "p", self.archive, "data.tar.gz"])
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tf:
            item = tf.getmember(f"./{builder.PREFIX}bin/{name}")
            self.assertTrue(item.isfile())
            self.assertEqual(item.mode, 0o755)
            launcher = self.root / name
            launcher.write_bytes(tf.extractfile(item).read())
        self.assertIn("Oria Pocket Server", subprocess.check_output(
            ["bash", launcher, "--dry-run", "--with-tailscale", "--with-vnc"], text=True,
        ))
        self.install()
        self.assertEqual((updater.LAUNCH / name).resolve(), updater.PRIVATE / "bin" / name)

    def test_audio_bridge_package_and_launcher_activation(self):
        files = package_files(self.archive)
        command = "bin/omarchy-audio-bridge.py"
        self.assertIn(command, files.keys())
        self.assertEqual(
            files[command], (REPO / "core" / command).read_bytes()
        )
        manifest = json.loads(files["manifest.json"])
        self.assertEqual(manifest["files"][command], updater.digest(files[command]))
        self.assertIn("fcitx5-config-qt", manifest["depends"].split(", "))
        for dependency in ("pulseaudio", "pulseaudio-utils"):
            self.assertIn(dependency, manifest["depends"].split(", "))
        data = subprocess.check_output(["ar", "p", self.archive, "data.tar.gz"])
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            self.assertEqual(archive.getmember("./" + builder.PREFIX + command).mode, 0o755)
        control = subprocess.check_output(["ar", "p", self.archive, "control.tar.gz"])
        with tarfile.open(fileobj=io.BytesIO(control), mode="r:gz") as archive:
            metadata = archive.extractfile("./control").read().decode()
        self.assertIn("Depends: " + manifest["depends"] + "\n", metadata)
        self.install()
        launcher = updater.LAUNCH / "omarchy-audio-bridge.py"
        self.assertTrue(launcher.is_symlink())
        self.assertEqual(launcher.readlink(), updater.PRIVATE / command)
        self.assertEqual(launcher.read_bytes(), files[command])

    def test_deck_launched_apps_use_local_pulse_server_or_explicit_override(self):
        deck = load("audio_deck_bridge", "core/bin/omarchy-deck-bridge.py")
        with patch.object(deck, "get_swaysock", return_value="fixture-sway"):
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(deck.wl_env()["PULSE_SERVER"], "unix:/tmp/pulse/native")
            with patch.dict(os.environ, {"PULSE_SERVER": "unix:/custom/pulse"}):
                self.assertEqual(deck.wl_env()["PULSE_SERVER"], "unix:/custom/pulse")

    def test_dock_package_and_launcher_activation(self):
        files = package_files(self.archive)
        command = "bin/omarchy-dock"
        self.assertIn(command, files.keys())
        self.assertEqual(files[command], (REPO / "core" / command).read_bytes())
        manifest = json.loads(files["manifest.json"])
        self.assertEqual(manifest["files"][command], updater.digest(files[command]))
        for dependency in ("gir1.2-gtk-3.0", "gir1.2-gtklayershell-0.1"):
            self.assertIn(dependency, manifest["depends"].split(", "))
        data = subprocess.check_output(["ar", "p", self.archive, "data.tar.gz"])
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            self.assertEqual(archive.getmember("./" + builder.PREFIX + command).mode, 0o755)
        self.install()
        launcher = updater.LAUNCH / "omarchy-dock"
        self.assertTrue(launcher.is_symlink())
        self.assertEqual(launcher.readlink(), updater.PRIVATE / command)
        self.assertEqual(launcher.read_bytes(), files[command])

    def test_x11_recovery_package_and_launcher_activation(self):
        files = package_files(self.archive)
        command = "bin/omarchy-recover-x11"
        self.assertIn(command, files.keys())
        self.assertEqual(files[command], (REPO / "core" / command).read_bytes())
        self.install()
        launcher = updater.LAUNCH / "omarchy-recover-x11"
        self.assertTrue(launcher.is_symlink())
        self.assertEqual(launcher.readlink(), updater.PRIVATE / command)
        self.assertEqual(launcher.read_bytes(), files[command])

    def test_pinned_ci_candidate_uses_same_transaction_offline(self):
        directory = self.archive.parent
        sha = updater.digest((directory / "desktop-component.json").read_bytes())
        with self.assertRaisesRegex(ValueError, "catalog SHA-256 mismatch"):
            updater.candidate_catalog(directory, "0" * 64, None)
        cat = updater.candidate_catalog(directory, sha, None)
        with patch.object(
            updater, "fetch", side_effect=AssertionError("unexpected network")
        ):
            updater.install(cat, directory)
        self.assertEqual(updater.status()["installed_version"], "1.0.0")

    def test_incompatible_candidate_preserves_installed_component(self):
        self.install()
        candidate, path = self.build("1.1.0")
        directory = path.parent
        sha = updater.digest((directory / "desktop-component.json").read_bytes())
        argv = [
            "update",
            "install",
            "desktop",
            "--candidate-dir",
            str(directory),
            "--catalog-sha256",
            sha,
        ]
        with (
            patch("sys.argv", argv),
            patch.object(
                updater, "check_compat", side_effect=ValueError("runtime too old")
            ),
            patch("builtins.print") as printer,
        ):
            self.assertEqual(updater.main(), 1)
            self.assertEqual(
                json.loads(printer.call_args.args[0])["state"], "incompatible"
            )
        self.assertEqual(updater.status()["installed_version"], "1.0.0")
        self.assertEqual(self.config.read_bytes(), b"personal fixture")

    def test_legacy_migration_upgrade_and_offline_recovery(self):
        old = updater.LAUNCH / "wtype"
        old.write_bytes((REPO / "core/bin/wtype").read_bytes())
        self.install()
        self.assertTrue(old.is_symlink())
        self.assertEqual(updater.status()["installed_version"], "1.0.0")
        self.install(*self.build("1.1.0"))
        updater.recover()
        self.assertEqual(updater.status()["installed_version"], "1.0.0")
        self.assertTrue(old.is_symlink())
        self.assertEqual(self.config.read_bytes(), b"personal fixture")

    def test_single_file_bootstrap_uses_only_official_routes(self):
        # The published bootstrap is copied to /tmp without its sibling library.
        entry = self.root / "omarchy-component-update"
        shutil.copyfile(REPO / "core/bin" / entry.name, entry)
        standalone = load("standalone_bootstrap", entry)
        asset = standalone.API + "/assets/71"
        with patch.object(standalone, "release_assets", return_value={"a.deb": asset}), \
                patch.object(standalone, "fetch", return_value=b"deb") as fetch:
            standalone.download_asset("1.0.36", "a.deb", 3, expected_sha=standalone.digest(b"deb"))
            self.assertEqual(fetch.call_args.args[0], asset)
        self.assertTrue(standalone.allowed_origin(asset, asset, True))
        self.assertFalse(standalone.allowed_origin(asset, "https://other.example/a.deb", True))
        self.assertFalse(standalone.allowed_origin(asset, "http://github.com/a.deb", True))
        # An unrelated or obsolete copy in the download directory is not part of the release.
        (self.root / "omarchy-download.py").write_text("raise RuntimeError('stale helper')")
        load("standalone_bootstrap_with_old_neighbor", entry)

    def test_upgrade_rejects_changed_receipt_and_untracked_files_before_unpack(self):
        self.install()
        candidate = self.build("1.0.36")
        receipt = updater.PRIVATE / "manifest.json"
        original = receipt.read_bytes()
        receipt.write_bytes(original + b"\n")
        with self.assertRaisesRegex(ValueError, "manifest"):
            self.install(*candidate)
        self.assertEqual(receipt.read_bytes(), original + b"\n")
        receipt.write_bytes(original)
        extra = updater.PRIVATE / "defaults/sway/my-local-settings"
        extra.write_bytes(b"preserve")
        with self.assertRaisesRegex(ValueError, "my-local-settings"):
            self.install(*candidate)
        self.assertEqual(extra.read_bytes(), b"preserve")
        self.assertEqual(updater.status()["installed_version"], "1.0.0")
        self.assertFalse((updater.STATE / "pending.json").exists())

    def test_initial_regular_launcher_and_active_settings_round_trip(self):
        # APK64+ images ship these two launchers as regular files. Simulate
        # a new wrapper whose previous bytes are not in the legacy allowlist.
        self.install()
        launcher = updater.LAUNCH / "omarchy-chromium"
        original = launcher.read_bytes() + b"\n# simulated older package\n"
        read = Path.read_bytes

        def old_source(path):
            return original if path == REPO / "core/bin" / launcher.name else read(path)

        with patch.object(Path, "read_bytes", old_source):
            self.install(*self.build("1.0.35"))
        launcher.unlink()
        launcher.write_bytes(original)
        active = self.root / "root/.config/sway/config"
        active.parent.mkdir(parents=True)
        active.write_bytes(b"user keybindings")
        self.install(*self.build("1.0.36"))
        self.assertTrue(launcher.is_symlink())
        self.assertNotEqual(launcher.read_bytes(), original)
        self.assertEqual(active.read_bytes(), b"user keybindings")
        updater.recover()
        self.assertEqual(updater.status()["installed_version"], "1.0.35")
        self.assertFalse(launcher.is_symlink())
        self.assertEqual(launcher.read_bytes(), original)
        self.assertEqual(active.read_bytes(), b"user keybindings")

    def test_upgrade_interruption_keeps_edited_launcher_until_moved_aside(self):
        self.install()
        self.fail_configure = True
        with self.assertRaisesRegex(ValueError, "interruption"):
            self.install(*self.build("1.0.36"))
        launcher = updater.LAUNCH / "omarchy-menu-ui"
        launcher.unlink()
        launcher.write_bytes(b"user menu")
        self.fail_configure = False
        with self.assertRaisesRegex(ValueError, "Recovery launcher conflict"):
            updater.recover()
        launcher.rename(self.root / "saved-menu")
        updater.recover()
        self.assertEqual(updater.status()["installed_version"], "1.0.0")
        self.assertEqual(launcher.resolve(), updater.PRIVATE / "bin" / launcher.name)
        self.assertEqual((self.root / "saved-menu").read_bytes(), b"user menu")
        self.assertEqual(self.config.read_bytes(), b"personal fixture")

    def test_legacy_launcher_backup_verified_before_rollback(self):
        launcher = updater.LAUNCH / "wtype"
        launcher.write_bytes((REPO / "core/bin/wtype").read_bytes())
        self.install()
        receipt = json.loads((updater.STATE / "last.json").read_text())
        backup = updater.STATE / receipt["backup"] / launcher.name
        original = backup.read_bytes()
        backup.write_bytes(b"broken backup")
        with self.assertRaisesRegex(ValueError, "backup"):
            updater.recover()
        self.assertTrue(launcher.is_symlink())
        self.assertEqual(updater.status()["installed_version"], "1.0.0")
        self.assertFalse((updater.STATE / "pending.json").exists())
        backup.write_bytes(original)
        updater.recover()
        self.assertEqual(launcher.read_bytes(), original)
        self.assertFalse(launcher.is_symlink())

    def test_launcher_created_during_unpack_survives_activation(self):
        launcher = updater.LAUNCH / "wtype"

        def write_during_dpkg(*args):
            self.run_dpkg(*args)
            launcher.write_bytes(b"personal launcher")

        with patch.object(updater, "run", side_effect=write_during_dpkg), \
                self.assertRaisesRegex(ValueError, "launcher conflict"):
            self.install()
        self.assertEqual(launcher.read_bytes(), b"personal launcher")
        self.assertEqual(updater.status()["state"], "interrupted")
        with self.assertRaisesRegex(ValueError, "launcher conflict"):
            updater.recover()
        launcher.rename(self.root / "preserved")
        updater.recover()
        self.assertEqual((self.root / "preserved").read_bytes(), b"personal launcher")

    def test_launcher_replaced_during_rollback_survives_and_can_retry(self):
        self.install()
        launcher = updater.LAUNCH / "wtype"

        def write_during_dpkg(*args):
            self.run_dpkg(*args)
            launcher.unlink()
            launcher.write_bytes(b"personal launcher")

        with patch.object(updater, "run", side_effect=write_during_dpkg), \
                self.assertRaisesRegex(ValueError, "launcher conflict"):
            updater.recover()
        self.assertEqual(launcher.read_bytes(), b"personal launcher")
        self.assertEqual(updater.status()["state"], "interrupted")
        launcher.rename(self.root / "preserved")
        updater.recover()
        self.assertEqual((self.root / "preserved").read_bytes(), b"personal launcher")
        self.assertEqual(updater.status()["state"], "legacy")
        self.assertEqual(self.config.read_bytes(), b"personal fixture")

    def test_interrupted_first_install_restores_legacy_file(self):
        old = updater.LAUNCH / "omarchy-browser"
        old.write_bytes((REPO / "core/bin/omarchy-browser").read_bytes())
        self.fail_configure = True
        with self.assertRaisesRegex(ValueError, "interruption"):
            self.install()
        self.assertEqual(updater.status()["state"], "interrupted")
        updater.recover()
        self.assertFalse(old.is_symlink())
        self.assertEqual(
            old.read_bytes(), (REPO / "core/bin/omarchy-browser").read_bytes()
        )
        self.assertFalse(updater.PRIVATE.exists())
        self.assertEqual(self.config.read_bytes(), b"personal fixture")

    def test_pending_recovery_preserves_personal_component_edit(self):
        self.fail_configure = True
        with self.assertRaisesRegex(ValueError, "interruption"):
            self.install()
        edited = updater.PRIVATE / "bin/omarchy-menu-ui"
        edited.write_bytes(b"personal edit after interrupted installation")
        with self.assertRaisesRegex(ValueError, "Recovery component file conflict"):
            updater.recover()
        self.assertEqual(
            edited.read_bytes(), b"personal edit after interrupted installation"
        )
        self.assertEqual(updater.status()["state"], "interrupted")

    def test_user_conflicts_corrupt_download_and_recovery_conflict(self):
        old = updater.LAUNCH / "omarchy-menu-ui"
        old.write_bytes(b"personal override")
        with self.assertRaisesRegex(ValueError, "Launcher conflict"):
            self.install()
        self.assertFalse(updater.PRIVATE.exists())
        self.assertEqual(old.read_bytes(), b"personal override")
        old.unlink()
        with (
            patch.object(updater, "download_asset", return_value=b"bad"),
            self.assertRaisesRegex(ValueError, "SHA-256"),
        ):
            updater.install(self.cat)
        self.install()
        old.unlink()
        old.write_bytes(b"new override")
        with self.assertRaisesRegex(ValueError, "Recovery launcher conflict"):
            updater.recover()
        self.assertEqual(old.read_bytes(), b"new override")

    def test_incompatible_unknown_apk_and_chroot_exception(self):
        req = self.cat["compatibility"]
        with (
            patch.object(
                Path, "read_text", return_value="ID=ubuntu\nVERSION_CODENAME=noble\n"
            ),
            patch.object(updater, "run", return_value="arm64"),
        ):
            with (
                patch.dict(
                    os.environ,
                    {
                        "OMARCHY_RUNTIME_API": "1",
                        "OMARCHY_APK_VERSION_CODE": "0",
                        "OMARCHY_RUNTIME_KIND": "proot",
                    },
                ),
                self.assertRaisesRegex(ValueError, "APK_VERSION_CODE"),
            ):
                updater.check_compat(req)
            with patch.dict(
                os.environ,
                {"OMARCHY_RUNTIME_API": "1", "OMARCHY_RUNTIME_KIND": "chroot"},
            ):
                updater.check_compat(req)
            with (
                patch.dict(
                    os.environ,
                    {"OMARCHY_RUNTIME_API": "0", "OMARCHY_RUNTIME_KIND": "chroot"},
                ),
                self.assertRaisesRegex(ValueError, "RUNTIME_API"),
            ):
                updater.check_compat(req)

    @unittest.skipUnless(
        shutil.which("dpkg-deb") and shutil.which("dpkg"), "requires Debian tools"
    )
    def test_real_debian_install_upgrade_and_recover(self):
        original = load("native_updater", "core/bin/omarchy-component-update")
        system = self.root / "dpkg-root"
        (system / "var/lib/dpkg").mkdir(parents=True)
        (system / "var/lib/dpkg/status").touch()
        for name, val in [
            ("PRIVATE", system / "usr/lib/omarchy-android/desktop"),
            ("LAUNCH", system / "usr/local/bin"),
            ("STATE", system / "var/lib/updater"),
        ]:
            setattr(original, name, val)
        original.LAUNCH.mkdir(parents=True)
        native_run = original.run

        def run(*args):
            if args[0] == "dpkg":
                args = (
                    "dpkg",
                    "--force-not-root",
                    "--force-depends",
                    "--root=" + str(system),
                    *args[1:],
                )
            return native_run(*args)

        with (
            patch.object(original, "run", side_effect=run),
            patch.dict(
                os.environ,
                {"DPKG_ADMINDIR": str(system / "var/lib/dpkg"), "LC_ALL": "C"},
            ),
        ):
            with patch.object(
                original, "download_asset", return_value=self.archive.read_bytes()
            ):
                original.install(self.cat)
            cat2, path2 = self.build("1.1.0")
            with patch.object(
                original, "download_asset", return_value=path2.read_bytes()
            ):
                original.install(cat2)
            original.recover()
            self.assertEqual(original.package_state(), ("ii ", "1.0.0"))


if __name__ == "__main__":
    unittest.main()
