"""Real route selection, fake APT and a disposable XDG directory. No network."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import tarfile
import zipfile
import tempfile
import unittest
from unittest.mock import Mock, patch

BIN = Path(__file__).resolve().parents[1] / "core/bin"


class SoftwareTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.apps = self.root / "applications"
        self.apps.mkdir()
        self.commands = self.root / "bin"
        self.commands.mkdir()
        self.cli_home = self.root / "cli"
        self.status = self.root / "status"
        self.base = self.root / "packages.tsv"
        self.base.write_text("apt\t1\nbash\t1\ndpkg\t1\npython3\t1\ngh\t1\n")
        self.lists = self.root / "lists"
        self.lists.mkdir()
        (self.lists / "noble_Packages.lz4").touch()
        self.status.write_text("")
        for pkg in ("apt", "bash", "dpkg", "gh", "python3"):
            self.install(pkg)
        self.m = runpy.run_path(str(BIN / "omarchy-software.py"))["run"].__globals__
        self.prompt = Mock(return_value="y")
        self.command = Mock()
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.stack.enter_context(patch("shutil.which", return_value=None))
        self.stack.enter_context(patch.dict(
            self.m, STATUS=self.status, BASE=self.base, APPS=self.apps, LISTS=self.lists,
            CLI_BIN=self.commands, CLI_HOME=self.cli_home, APT_RECOVERY=self.root / "removed",
            command=self.command, noble=lambda: True, has=lambda *names: names not in (
                ("claude",), ("codex",), ("ollama",), ("opencode",), ("hx",)),
            adapter=lambda name: True, input=self.prompt,
        ))

    def test_unreadable_launcher_directory_only_disables_shortcut_actions(self):
        real = Path.lstat
        def denied(path, *args, **kwargs):
            if path == self.apps:
                raise PermissionError
            return real(path, *args, **kwargs)
        with patch.object(Path, "lstat", denied):
            menu = self.m["available"]()
        self.assertIn("install.style.theme", menu)
        for route in ("install.webapp", "remove.webapp", "install.tui", "remove.tui"):
            self.assertNotIn(route, menu)
        self.command.assert_not_called()

    def install(self, name, extra="", status="install ok installed", version="1"):
        with self.status.open("a") as out:
            out.write(f"Package: {name}\nStatus: {status}\nArchitecture: arm64\nVersion: {version}\n{extra}\n")

    def web(self, name="Amp", url="https://ampcode.com"):
        path = self.apps / (name + ".desktop")
        path.write_text(f'[Desktop Entry]\nVersion=1.0\nName={name}\nComment={name} (Omarchy App)\n'
                        f'Exec=/usr/local/bin/omarchy-launch-webapp "{url}"\nIcon=web-browser\n'
                        'Terminal=false\nType=Application\nCategories=Network;Utility;\nStartupNotify=true\n')
        return path

    def test_all_previous_software_routes_have_an_explicit_state(self):
        catalog = self.m["catalog"]()
        self.assertEqual(sum(key.startswith("install.") for key in catalog), 122)
        self.assertEqual(sum(key.startswith("remove.") for key in catalog), 96)
        for key, item in catalog.items():
            self.assertTrue(item["label"] and item["label_en"])
            self.assertEqual(item["available"], not item["reason"], key)
        self.assertIn("install.package", self.m["available"]())
        self.assertIn("install.development.go", self.m["available"]())
        self.assertIn("installed", self.m["available"](english=True)["install.cli.github"])
        self.assertNotIn("remove.cli.github", self.m["available"]())
        self.assertNotIn("remove.package", self.m["available"]())
        self.assertIs(self.m["catalog"](), catalog)
        self.command.assert_not_called()

    def test_platform_and_exact_route_guards(self):
        for key in ("install.ai.desktop.opencode", "install.ai.desktop.openclaw", "install.ai.cli.cursor",
                    "install.ai.cli.grok", "install.aur", "install.development.docker-dbs",
                    "install.gaming.retro-launcher", "remove.factory-reset", "remove.ai.desktop.other",
                    "install.unknown", "remove.cli.github", "install.package; uname"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.m["run"](key)
        with patch.dict(self.m, noble=lambda: False):
            self.m["catalog"].cache_clear()
            self.assertEqual(self.m["available"](), {})
        self.command.assert_not_called()
        self.prompt.assert_not_called()

    def test_apt_plan_cancellation_and_confirmation(self):
        self.command.return_value = "Inst golang-go (2 Ubuntu:24.04/noble [arm64])\n"
        self.prompt.return_value = ""
        with self.assertRaises(self.m["Cancelled"]):
            self.m["run"]("install.development.go")
        self.assertEqual(self.command.call_count, 1)
        self.assertIn("-s", self.command.call_args.args)
        self.prompt.return_value = "y"
        self.m["run"]("install.development.go")
        self.command.assert_called_with("apt-get", "--no-remove", "--no-install-recommends", "install", "golang-go")

    def test_no_refresh_before_consent_when_image_has_no_indexes(self):
        (self.lists / "noble_Packages.lz4").unlink()
        self.prompt.return_value = "n"
        with self.assertRaises(self.m["Cancelled"]):
            self.m["run"]("install.package")
        self.command.assert_not_called()

    def test_package_search_only_offers_real_candidates_and_cannot_inject_arguments(self):
        self.command.side_effect = ["apt\n--purge\nvim\n#\nabc+\nfoo-\nvim\n", "Inst vim (1 ubuntu)\n", ""]
        self.m["run"]("install.package")
        self.command.assert_called_with("apt-get", "--no-remove", "--no-install-recommends", "install", "vim")
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout="unlisted\n")):
            with self.assertRaises(self.m["Cancelled"]):
                self.m["choose"]("pick", ["vim", "emacs-nox"])

    def test_install_fails_on_another_target_removal_or_implicit_upgrade(self):
        for plan in ("Inst something-else (1)\n", "Inst vim (1)\nRemv apt [1]\n",
                     "Inst vim (1)\nInst gh [1] (2)\n"):
            self.command.reset_mock()
            self.command.return_value = plan
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                self.m["run"]("install.editor.vim")
            self.assertEqual(self.command.call_count, 1)
        self.prompt.assert_not_called()

    def test_only_additions_are_removable_and_missing_image_baseline_fails_closed(self):
        self.install("golang-go")
        self.install("bad-one", "Protected: yes\n")
        self.install("bad-two", "Essential: yes\n")
        self.install("bad-three", status="hold ok installed")
        self.install("bad-four", "Priority: required\n")
        installed, blocked = self.m["packages"]()
        self.assertEqual(set(installed) - blocked, {"golang-go"})
        self.assertIn("remove.development.go", self.m["available"]())
        self.assertIn("remove.package", self.m["available"]())
        self.base.unlink()
        with self.assertRaises(ValueError):
            self.m["run"]("remove.development.go")
        self.command.assert_not_called()

    def test_only_exact_package_can_be_removed_without_collateral_changes(self):
        self.install("cc-switch")
        self.command.return_value = "Remv cc-switch [1]\nRemv another [2]\n"
        with self.assertRaises(ValueError):
            self.m["run"]("remove.ai.desktop.cc-switch")
        self.prompt.assert_not_called()
        self.command.return_value = "Remv cc-switch [1]\n"
        self.prompt.return_value = "n"
        with self.assertRaises(self.m["Cancelled"]):
            self.m["run"]("remove.ai.cc-switch")
        self.assertTrue(all("-s" in call.args for call in self.command.call_args_list))
        self.prompt.return_value = "yes"
        self.m["run"]("remove.ai.desktop.cc-switch")
        self.command.assert_called_with("dpkg", "--remove", "cc-switch")

    def test_package_change_between_preview_and_confirmation_stops_removal(self):
        self.install("clojure")
        self.command.return_value = "Remv clojure [1]\n"
        def change(_):
            self.status.write_text(self.status.read_text().replace("Version: 1", "Version: 2"))
            return "yes"
        self.prompt.side_effect = change
        with self.assertRaises(ValueError):
            self.m["run"]("remove.development.clojure")
        self.assertEqual(self.command.call_count, 1)

    def test_named_web_remove_only_matches_exact_url_and_generated_template(self):
        path = self.web(url="https://example.org")
        self.assertNotIn("remove.ai.desktop.amp", self.m["available"]())
        path = self.web()
        other = self.apps / "MyEditor.desktop"
        other.write_text("Exec=nvim")
        self.prompt.return_value = "n"
        with self.assertRaises(self.m["Cancelled"]):
            self.m["run"]("remove.ai.desktop.amp")
        self.assertTrue(path.is_file())
        self.prompt.return_value = "y"
        self.m["run"]("remove.ai.desktop.amp")
        self.assertFalse(path.exists())
        self.assertEqual(other.read_text(), "Exec=nvim")
        self.command.assert_not_called()

    def test_changed_or_linked_web_entry_is_preserved(self):
        path = self.web()
        def change(_):
            path.write_text("personal")
            return "yes"
        self.prompt.side_effect = change
        with self.assertRaises(ValueError):
            self.m["run"]("remove.ai.desktop.amp")
        self.assertEqual(path.read_text(), "personal")
        path.rename(self.root / "other")
        path.symlink_to(self.root / "other")
        with self.assertRaises(ValueError):
            self.m["run"]("remove.ai.desktop.amp")
        self.assertTrue(path.is_symlink())

    def test_web_form_validates_name_and_scheme_without_gum_or_apt(self):
        for name, url in (("../dir", "https://example.org"), ("ok", "file:///tmp"),
                          ("bad", "https://user@example.org/"), ("bad", "https://example.org/\nx")):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.m["validate_web"](name, url)
        self.prompt.side_effect = ["Fixture", "https://example.org/query?test=1&name=x", "yes"]
        self.m["run"]("install.webapp")
        self.command.assert_called_once_with(BIN / "omarchy-installer.sh", "--adapter", "install.webapp", "Fixture",
                                             "https://example.org/query?test=1&name=x", input="y\n")

    def test_known_shortcuts_do_not_install_a_desktop_or_cli_package(self):
        for slug, (name, url) in self.m["WEB"].items():
            self.command.reset_mock()
            self.m["run"]("install." + slug)
            self.command.assert_called_once_with(BIN / "omarchy-installer.sh", "--adapter", "install.webapp",
                                                 name, url, input="y\n")

    def test_release_metadata_absence_and_mismatched_checksum_fail_closed(self):
        target = self.root / "fixture.zip"
        target.write_bytes(b"download")
        release = {"tag_name": "v1", "assets": [{"name": "fixture.zip"}]}
        self.command.return_value = json.dumps(release)
        with self.assertRaises(ValueError):
            self.m["verified_asset"]("fixture/project", "fixture.zip", target)
        self.assertEqual(self.command.call_count, 1)
        release["assets"][0]["digest"] = "sha256:" + hashlib.sha256(b"other").hexdigest()
        self.command.return_value = json.dumps(release)
        with self.assertRaises(ValueError):
            self.m["verified_asset"]("fixture/project", "fixture.zip", target)
        release["assets"][0]["digest"] = "sha256:" + hashlib.sha256(b"download").hexdigest()
        self.command.return_value = json.dumps(release)
        self.assertEqual(self.m["verified_asset"]("fixture/project", "fixture.zip", target), "v1")

    def test_adapter_and_wallpaper_cancel_before_command(self):
        self.prompt.return_value = "n"
        bg = self.root / "themes.json"
        bg.write_text('{"themes":{"tokyo-night":[{}]}}')
        with patch.dict(self.m, BACKGROUNDS=bg):
            for key in ("install.style.background", "install.ai.desktop.cc-switch"):
                with self.subTest(key=key), self.assertRaises(self.m["Cancelled"]):
                    self.m["run"](key)
        self.command.assert_not_called()

    def test_actual_shell_cancellation_before_network_or_writes(self):
        result = subprocess.run(["bash", str(BIN / "omarchy-installer.sh"), "--adapter", "install.ai.desktop.cc-switch"],
                                text=True, input="n\n", capture_output=True)
        self.assertEqual(result.returncode, 130)

    def test_menu_model_shows_exactly_the_available_routes_after_user_installs(self):
        self.install("cc-switch")
        self.install("golang-go")
        self.web()
        ui = runpy.run_path(str(BIN / "omarchy-menu-ui"))["navigate_menu"].__globals__
        source = {}
        for key in self.m["catalog"]():
            parts = key.split(".")
            for depth in range(1, len(parts) + 1):
                source[".".join(parts[:depth])] = {"label": parts[depth - 1]}
        for english in (False, True):
            entries = self.m["available"](english)
            with patch.dict(ui, english=lambda: english, software_entries=lambda: entries):
                model = ui["MenuModel"](source, {})
                visible = {}

                def visit(branch):
                    for row, (key, _, label) in model.rows(branch).items():
                        if key in model.groups:
                            visit(key)
                        else:
                            self.assertIn(label, row)
                            visible[key] = label

                visit("install")
                visit("remove")
                self.assertEqual(entries, visible)
                self.assertIn("remove.ai.desktop.amp", visible)
                self.assertNotIn("install.ai.desktop.amp", visible)
                self.assertIn("remove.ai.desktop.cc-switch", visible)
                self.assertIn("remove.development.go", visible)
                self.assertNotIn("remove.factory-reset", visible)

    def test_actual_web_adapter_never_refreshes_apt_or_replaces_a_launcher(self):
        shell = (BIN / "omarchy-installer.sh").read_text()
        shell = shell.replace("/root/.local/share/applications", str(self.apps))
        shell = shell.replace("grep -qx VERSION_CODENAME=noble /etc/os-release", "true")
        stubs = "dpkg() { echo arm64; }\ncurl() { exit 93; }\napt-get() { exit 94; }\n"
        command = ["bash", "-c", stubs + shell, "fixture", "--adapter", "install.webapp",
                   "Amp", "https://ampcode.com"]
        result = subprocess.run(command, input="y\n", capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNotNone(self.m["owned_web"]("Amp", "https://ampcode.com"))
        path = self.apps / "Amp.desktop"
        path.write_text("user entry")
        result = subprocess.run(command, input="y\n", capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(path.read_text(), "user entry")

    # Only the ELF header is needed by the validator. Nothing in a fixture is run.
    ARM64 = b"\x7fELF\x02\x01" + bytes(12) + b"\xb7\x00" + b"fixture"

    def cli_fixture(self, slug, contents=None):
        title, tool, version, _, url, _ = self.m["CLI"][slug]
        buf = io.BytesIO()
        binary = self.ARM64 if contents is None else contents
        if tool == "claude":
            buf.write(binary)
        elif url.endswith(".zip"):
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("folder/" + tool, binary)
                z.writestr("../unwanted", b"ignored")
        else:
            entries = {"package/vendor/" + tool: binary, "../unwanted": b"ignored", "install.sh": b"ignored"}
            if tool == "zig":
                entries["zig-aarch64/lib/std/std.zig"] = b"fixture"
            if tool == "codex":
                entries["package/vendor/codex-resources/bwrap"] = b"companion"
            with tarfile.open(fileobj=buf, mode="w:gz") as archive:
                for path, data in entries.items():
                    member = tarfile.TarInfo(path)
                    member.size = len(data)
                    archive.addfile(member, io.BytesIO(data))
        archive = buf.getvalue()
        self.m["CLI"][slug] = (title, tool, version, len(archive), url, hashlib.sha256(archive).hexdigest())

        def fake_download(*args):
            self.assertEqual(args[0], "curl")
            self.assertEqual(args[-1], url)
            self.assertIn("--max-filesize", args)
            args[args.index("-o") + 1].write_bytes(archive)

        self.command.side_effect = fake_download
        return self.commands / tool

    def test_pinned_cli_metadata_and_reversible_round_trip(self):
        self.assertGreaterEqual(len(self.m["CLI"]), 12)
        for slug, (_, tool, version, size, url, checksum) in self.m["CLI"].items():
            with self.subTest(slug=slug):
                self.assertRegex(checksum, r"^[a-f0-9]{64}$")
                self.assertTrue(url.startswith("https://"))
                self.assertIn(version, url)
                self.assertGreater(size, 1_000_000)
                link = self.cli_fixture(slug)
                self.command.reset_mock()
                self.m["run"]("install." + slug)
                self.assertEqual(link.read_bytes(), self.ARM64)
                self.assertTrue(link.is_symlink())
                self.assertFalse((self.cli_home / tool / "install.sh").exists())
                self.assertFalse((self.cli_home / "unwanted").exists())
                self.assertIn("remove." + slug, self.m["available"]())
                self.m["run"]("remove." + slug)
                self.assertFalse(link.is_symlink())
                self.assertNotIn("remove." + slug, self.m["available"]())
                self.assertIn("restore offline", self.m["available"](True)["install." + slug])
                self.m["run"]("install." + slug)
                self.assertEqual(link.read_bytes(), self.ARM64)
                self.command.assert_called_once()

    def test_cli_decline_incorrect_architecture_and_sha_mismatch(self):
        slug = "ai.cli.claude"
        link = self.cli_fixture(slug, b"not a native executable")
        self.prompt.return_value = ""
        with self.assertRaises(self.m["Cancelled"]):
            self.m["run"]("install." + slug)
        self.command.assert_not_called()
        self.prompt.return_value = "y"
        with self.assertRaisesRegex(ValueError, "ARM64"):
            self.m["run"]("install." + slug)
        self.assertFalse(link.is_symlink())
        self.cli_fixture(slug)
        self.m["CLI"][slug] = (*self.m["CLI"][slug][:-1], "0" * 64)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.m["run"]("install." + slug)
        self.assertEqual(list(self.cli_home.iterdir()), [])

    def test_unowned_command_and_changed_command_are_never_removed(self):
        slug = "ai.cli.codex"
        link = self.cli_fixture(slug)
        link.write_text("user command")
        with self.assertRaises(ValueError):
            self.m["run"]("install." + slug)
        with self.assertRaises(ValueError):
            self.m["run"]("remove." + slug)
        self.assertEqual(link.read_text(), "user command")
        self.command.assert_not_called()
        link.unlink()
        self.m["run"]("install." + slug)
        link.write_bytes(b"x" * len(self.ARM64))
        with self.assertRaisesRegex(ValueError, "已变化"):
            self.m["run"]("remove." + slug)
        self.assertEqual(link.read_bytes(), b"x" * len(self.ARM64))

    def test_link_retargeted_during_confirmation_is_not_touched(self):
        slug = "cli.basecamp"
        link = self.cli_fixture(slug)
        self.m["run"]("install." + slug)
        def change(_prompt):
            link.unlink()
            link.symlink_to(self.status)
            return "y"
        self.prompt.side_effect = change
        with self.assertRaises(ValueError):
            self.m["run"]("remove." + slug)
        self.assertEqual(link.resolve(), self.status)
        self.assertTrue((self.cli_home / "basecamp").is_dir())

    def test_tui_shortcuts_require_matching_bytes_and_confirmation(self):
        with patch.dict(self.m, choose=lambda prompt, choices: "btop"):
            self.m["run"]("install.tui")
            path, data = self.m["tui_entry"]("btop")
            self.assertEqual(path.read_bytes(), data)
            self.assertIn(b"Terminal=true", data)
            self.prompt.return_value = "n"
            with self.assertRaises(self.m["Cancelled"]):
                self.m["run"]("remove.tui")
            self.assertTrue(path.is_file())
            path.write_text("personal")
            with self.assertRaises(ValueError):
                self.m["run"]("remove.tui")
            self.assertEqual(path.read_text(), "personal")
            self.assertNotIn("btop", self.m["tui_choices"](False))
        self.command.assert_not_called()

    def test_icon_theme_mangohud_lutris_are_real_apt_packages(self):
        for route, pkg in (("style.icons", "breeze-icon-theme"), ("gaming.lutris", "lutris"),
                           ("gaming.tools", "mangohud")):
            self.command.return_value = f"Inst {pkg} (1 ubuntu)\n"
            self.m["run"]("install." + route)
            self.assertEqual(self.command.call_args.args[-1], pkg)
            self.install(pkg)
            self.command.return_value = f"Remv {pkg} [1]\n"
            self.m["run"]("remove." + ("icons" if route == "style.icons" else route))
            self.command.assert_called_with("dpkg", "--remove", pkg)

    def test_prior_apt_version_requires_new_selection_and_exact_resolution(self):
        self.install("golang-go", version="2:1.22~ubuntu.1")
        self.command.return_value = "Remv golang-go [2:1.22~ubuntu.1]\n"
        self.m["run"]("remove.development.go")
        self.assertEqual(self.m["removal_records"](), {"golang-go": "2:1.22~ubuntu.1"})
        self.status.write_text(self.status.read_text().split("Package: golang-go")[0])
        def prior(_prompt, rows):
            self.assertIn("golang-go", rows)
            return next(s for s in rows if "2:1.22~ubuntu.1" in s)
        self.command.side_effect = ["golang-go\nvim\n", "Inst golang-go (2:1.22~ubuntu.1 ubuntu)\n", ""]
        with patch.dict(self.m, choose=prior):
            self.m["run"]("install.package")
        self.assertEqual(self.command.call_args.args[-1], "golang-go=2:1.22~ubuntu.1")

    def test_no_record_created_for_failed_removal(self):
        self.install("lutris")
        self.command.side_effect = ["Remv lutris [1]\n", subprocess.CalledProcessError(1, ["dpkg"])]
        with self.assertRaises(subprocess.CalledProcessError):
            self.m["run"]("remove.gaming.lutris")
        self.assertEqual(self.m["removal_records"](), {})

    def test_first_run_explains_refresh_and_brave_requirement(self):
        (self.lists / "noble_Packages.lz4").unlink()
        self.assertIn("刷新 APT", self.m["available"]()["install.package"])
        self.assertIn("refresh APT", self.m["available"](True)["install.style.icons"])
        self.assertIn("沙盒", self.m["catalog"]()["install.browser.brave"]["reason"])
        self.install("brave-browser")
        self.m["catalog"].cache_clear()
        self.assertEqual(self.m["catalog"]()["install.browser.brave"]["kind"], "versions")
        self.assertIn("remove.browser.brave", self.m["available"]())
