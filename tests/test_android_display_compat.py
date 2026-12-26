"""Exercise Android cold boot and recovery against an isolated guest file tree."""
import os
from pathlib import Path
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_android_qa_regressions import ROOT, JAVA_ROOT
from test_android_runtime_hardening import function


class AndroidDisplayTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        self.home = root / "root"
        self.bin = root / "bin"
        self.runtime = root / "tmp"
        self.state = self.home / ".local/state/omarchy/current"
        self.bar = self.home / ".config/waybar"
        self.sway = self.home / ".config/sway/config"
        for path in (self.bin, self.state, self.bar, self.runtime, self.sway.parent):
            path.mkdir(parents=True)
        shutil.copyfile(ROOT / "core/config/sway/config", self.sway)
        for name in ("omarchy_session.py", "omarchy-theme-engine.py",
                     "omarchy-deck-bridge.py", "omarchy-recover-x11"):
            shutil.copyfile(ROOT / "core/bin" / name, self.bin / name)
        self.script = ROOT / "apps/android/app/src/main/assets/omarchy-display.py"
        self.main = runpy.run_path(str(self.script))["main"]
        self.module = self.main.__globals__
        self.module.update(BIN=self.bin, HOME=self.home, RUNTIME=self.runtime)
        self.engine = self.bin / "omarchy-theme-engine.py"
        self.bridge = self.bin / "omarchy-deck-bridge.py"
        self.recovery = self.bin / "omarchy-recover-x11"

        def start(mock):
            self.addCleanup(mock.stop)
            return mock.start()

        start(patch.dict(os.environ, OMARCHY_APK_VERSION_NAME="1.0.7"))
        self.execl = start(patch("os.execl", side_effect=SystemExit(0)))
        self.spawn = start(patch("subprocess.Popen"))
        self.launch = start(patch("subprocess.run"))

    def test_only_known_omarchy_startup_commands_change_and_production_keeps_its_bridge(self):
        source = (JAVA_ROOT / "ui/page/ContainerMainViewModel.kt").read_text()
        cold = function(source, "private suspend fun startGuestDisplay(")
        self.assertIn('val acceptance = app.packageName.endsWith(".acceptance")', cold)
        self.assertIn('if (code != "omarchy")', cold)
        self.assertIn('command.replace("$theme restore", "$helper theme")', cold)
        self.assertIn('.replace("$theme set tokyo-night", "$helper initial")', cold)
        self.assertIn('if (acceptance) startup.replace(bridge, "$helper bridge") else startup', cold)
        self.assertIn('"$helper recover >/tmp/x11-recovery.log', cold)
        self.assertIn('app.assets.open("omarchy-display.py")', source)
        yaml = (ROOT / "apps/android/container/omarchy.tiny.yaml").read_text()
        self.assertIn("/usr/local/bin/omarchy-theme-engine.py restore", yaml)
        self.assertIn("python3 /usr/local/bin/omarchy-deck-bridge.py", yaml)

    def test_new_legacy_guest_initializes_the_complete_desktop(self):
        self.engine.write_text("old")
        for action, args in (("initial", ("set", "tokyo-night")), ("theme", ("restore",))):
            with self.assertRaises(SystemExit):
                self.main("production", action)
            self.execl.assert_called_with(self.engine, str(self.engine), *args)
        self.spawn.assert_not_called()

    def test_partial_user_settings_keep_their_bytes_and_start_the_system_bar(self):
        self.engine.write_text("old")
        for path in (self.sway, self.bar / "style.css", self.state / "theme.name",
                     self.home / ".config/wofi/grid.css", self.home / ".config/mako/config"):
            with self.subTest(path=path):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("personal")
                self.main("production", "theme")
                self.assertEqual(path.read_text(), "personal")
                self.assertFalse((self.bar / "config.jsonc").exists())
                self.assertEqual(self.spawn.call_args.args[0], ["waybar"])
                self.execl.assert_not_called()
                path.unlink()
                shutil.copyfile(ROOT / "core/config/sway/config", self.sway)
        (self.bar / "style.css").symlink_to(self.runtime / "not-created")
        self.main("production", "initial")
        self.execl.assert_not_called()
        self.assertFalse((self.runtime / "not-created").exists())

    def test_existing_bar_and_single_sway_background_use_private_alias(self):
        self.engine.write_text("old")
        (self.bar / "config.jsonc").write_text("{}")
        (self.bar / "style.css").write_text("/* personal */")
        image = self.home / "选图 $(echo ok);,demo.png"
        image.write_bytes(b"image")
        (self.state / "background.path").write_text(str(image) + "\n")
        with socket.socket(socket.AF_UNIX) as ipc, socket.socket(socket.AF_UNIX) as second:
            ipc.bind(str(self.runtime / "sway-ipc.0.1.sock"))
            for path in (image, self.state / "background.png"):
                path.write_bytes(b"image")
                self.launch.reset_mock()
                self.main("production", "theme")
                command = self.launch.call_args_list[0].args[0]
                self.assertEqual(command[0], "swaymsg")
                self.assertNotIn(image.name, command[-1])
                alias = Path(command[-1].split(" bg ")[1].removesuffix(" fill"))
                self.assertEqual(alias.resolve(), path)
                self.launch.assert_called_with([self.bin / "launch-waybar"], check=True)
            second.bind(str(self.runtime / "sway-ipc.0.2.sock"))
            self.launch.reset_mock()
            self.main("production", "theme")
            self.launch.assert_called_once_with([self.bin / "launch-waybar"], check=True)
        self.spawn.assert_not_called()
        self.execl.assert_not_called()

    def test_read_only_legacy_recovery_redirects_only_restore_and_keeps_timeout(self):
        self.engine.write_text("old")
        self.sway.write_text("edited")
        self.recovery.write_text('''import subprocess
def main():
    subprocess.run(["swaymsg", "reload"], check=True)
    subprocess.run(["/usr/local/bin/omarchy-theme-engine.py", "restore"], check=True, timeout=7)
    return 0
''')
        before = self.recovery.read_bytes()
        self.module["LEGACY_RECOVERY"] = self.module["digest"](self.recovery)
        with patch.object(sys, "path", sys.path.copy()), self.assertRaises(SystemExit) as result:
            self.main("production", "recover")
        self.assertEqual(result.exception.code, 0)
        self.assertEqual(self.launch.call_args_list[0].args[0], ["swaymsg", "reload"])
        self.launch.assert_called_with([sys.executable, "-B", str(self.script), "production", "theme"],
                                       check=True, timeout=7)
        self.assertEqual(self.recovery.read_bytes(), before)
        self.assertEqual(self.sway.read_text(), "edited")
        self.assertIs(subprocess.run, self.launch)
        self.execl.assert_not_called()

    def test_current_engine_runs_natively_and_only_acceptance_checks_the_bridge(self):
        self.sway.write_text("edited")
        with self.assertRaises(SystemExit):
            self.main("production", "theme")
        self.execl.assert_called_with(self.engine, str(self.engine), "restore")
        with self.assertRaises(SystemExit):
            self.main("acceptance", "bridge")
        self.assertEqual(self.execl.call_count, 1)
        with patch.dict(os.environ, OMARCHY_APK_VERSION_NAME="1.0.7.acceptance"):
            with self.assertRaises(SystemExit):
                self.main("acceptance", "bridge")
            self.assertEqual(self.execl.call_args.args[-1], str(self.bridge))
            self.bridge.write_text("CMD_PORT = 18901")
            self.execl.reset_mock()
            for action in ("bridge", "recover"):
                with self.assertRaises(SystemExit):
                    self.main("acceptance", action)
            self.execl.assert_not_called()
        with self.assertRaises(SystemExit):
            self.main("production", "recover")
        self.execl.assert_called_once_with(self.recovery, str(self.recovery))
