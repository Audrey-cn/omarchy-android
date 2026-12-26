"""Real route selection, fake APT and a disposable XDG directory. No network."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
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
        self.stack.enter_context(patch.dict(
            self.m, STATUS=self.status, BASE=self.base, APPS=self.apps, LISTS=self.lists,
            command=self.command, noble=lambda: True, has=lambda *names: names not in (
                ("claude",), ("codex",), ("ollama",), ("opencode",), ("hx",)),
            adapter=lambda name: True, input=self.prompt,
        ))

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
        for key in ("install.ai.desktop.opencode", "install.ai.desktop.openclaw", "install.ai.cli.claude",
                    "install.ai.cli.codex", "install.aur", "install.development.docker-dbs",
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
