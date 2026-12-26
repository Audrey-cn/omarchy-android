"""Dock settings, hot updates, and Sway workspace behavior without GTK."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


PATH = Path(__file__).resolve().parents[1] / "core/bin/omarchy-dock"
loader = importlib.machinery.SourceFileLoader("dock_preferences", str(PATH))
spec = importlib.util.spec_from_loader(loader.name, loader)
dock = importlib.util.module_from_spec(spec)
loader.exec_module(dock)


class DockPreferences(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for key, path in (("CONFIG", self.root / "config"), ("PIDFILE", str(self.root / "dock.pid"))):
            context = patch.object(dock, key, path)
            context.start()
            self.addCleanup(context.stop)
        dock.CONFIG.mkdir()
        self.local = dock.CONFIG / "desktop-dock.json"

    def test_inherited_and_local_preferences_are_independent(self):
        self.assertEqual(dock.settings(), dict(position="bottom", background="auto", visibility="first-app"))
        upstream = dock.CONFIG / "shell.json"
        source = '{"dock":{"position":"left","autohide":true,"backdrop":false},"other":"私人"}'
        upstream.write_text(source)
        self.assertEqual(dock.settings(), dict(position="left", visibility="hidden", background="none"))
        self.local.write_text('{"external":{"unchanged":true}}')
        for key, values in dock.CHOICES.items():
            for value in values:
                dock.save_setting(key, value)
                self.assertEqual(dock.settings()[key], value)
        self.assertEqual(upstream.read_text(), source)
        self.assertEqual(json.loads(self.local.read_text())["external"], {"unchanged": True})

    def test_refuses_invalid_or_redirected_personal_files(self):
        for raw in ("not JSON", "[]", '{"position":"custom"}', '{"background":"auto","background":"none"}'):
            self.local.write_text(raw)
            with self.assertRaises(ValueError):
                dock.save_setting("visibility", "always")
            self.assertEqual(self.local.read_text(), raw)
        self.local.unlink()
        target = self.root / "personal"
        target.write_text("{}")
        self.local.symlink_to(target)
        with self.assertRaises(ValueError):
            dock.save_setting("visibility", "always")
        self.assertTrue(self.local.is_symlink())
        self.assertEqual(target.read_text(), "{}")

    def test_current_workspace_controls_autohide_and_background(self):
        here = {"type": "workspace", "id": 13, "focused": True, "fullscreen_mode": 1, "nodes": []}
        away = {"type": "workspace", "id": 16, "nodes": [
            {"type": "con", "id": 2, "app_id": "alacritty", "fullscreen_mode": 1}]}
        tree = {"type": "root", "nodes": [away, here]}
        scene = dock.parse_tree(tree)
        self.assertEqual((scene.workspace, scene.occupied, scene.fullscreen), (13, False, False))
        self.assertFalse(dock.autohide("first-app", scene))
        self.assertFalse(dock.glassy("auto", scene))
        here["focused"] = False
        here["floating_nodes"] = [{"type": "floating_con", "id": 9, "focused": True,
                                    "window_properties": {"class": "Thunar"}}]
        scene = dock.parse_tree(tree)
        self.assertEqual((scene.workspace, scene.occupied, scene.fullscreen), (13, True, False))
        self.assertEqual([entry["id"] for entry in scene.windows], [2, 9])
        self.assertTrue(dock.autohide("first-app", scene))
        self.assertTrue(dock.autohide("hidden", scene))
        self.assertFalse(dock.autohide("always", scene))
        self.assertTrue(dock.glassy("auto", scene))
        self.assertFalse(dock.glassy("none", scene))
        self.assertTrue(dock.glassy("glassy", scene))
        here["floating_nodes"][0]["fullscreen_mode"] = 1
        self.assertTrue(dock.autohide("always", dock.parse_tree(tree)))

    def test_cli_hot_change_and_off_do_not_launch_duplicate_processes(self):
        with patch.object(dock, "run_dock") as ui:
            self.assertEqual(dock.main(["visibility", "off"]), 0)
            self.assertEqual(dock.main(["start"]), 0)
            self.assertEqual(dock.main(["toggle"]), 0)
            ui.assert_not_called()
            self.assertEqual(dock.main(["position", "right"]), 0)
            self.assertEqual(dock.main(["visibility", "always"]), 0)
            ui.assert_called_once()
            self.assertEqual(dock.settings()["position"], "right")

    def test_disabled_and_invalid_commands_do_not_touch_preferences(self):
        with self.assertRaises(ValueError):
            dock.main(["position", "unknown"])
        with self.assertRaises(ValueError):
            dock.main(["toggle", "unexpected"])
        self.assertFalse(self.local.exists())

    def test_manual_override_and_edge_reveal_follow_workspace_state(self):
        mode = dock.Visibility()
        empty = dock.Scene(2, False, False, [])
        mode.update("first-app", empty)
        self.assertTrue(mode.visible())
        mode.toggle()
        self.assertFalse(mode.visible())
        mode.toggle()
        self.assertTrue(mode.visible())
        occupied = dock.Scene(2, True, False, [])
        mode.update("first-app", occupied)
        self.assertFalse(mode.visible())
        with patch.object(dock.time, "monotonic", return_value=12):
            mode.reveal()
            self.assertTrue(mode.visible())
        with patch.object(dock.time, "monotonic", return_value=17):
            self.assertFalse(mode.visible())
        mode.update("off", empty)
        mode.reveal()
        self.assertFalse(mode.visible())

    def test_theme_queries_stay_live(self):
        choices = {"desktop_font": lambda: "Fira Mono", "desktop_language": lambda: "en",
                   "desktop_icons": lambda: "Papirus"}
        with patch.object(dock, "theme_engine", return_value=choices):
            self.assertEqual(dock.appearance()[1:], ("Fira Mono", "en", "Papirus"))
            choices.update(desktop_font=lambda: 'bad"}', desktop_language=lambda: "zh-CN")
            self.assertEqual(dock.appearance()[1:], ("JetBrainsMono Nerd Font", "zh-CN", "Papirus"))

    def test_launch_picks_current_defaults_without_mutating_the_original_pins(self):
        terminal = dock.PINNED_APPS[1][2]
        browser = dock.PINNED_APPS[2][2]
        defaults = {"terminal": "foot", "browser": "firefox"}
        with patch.object(Path, "is_file", return_value=True), \
             patch.object(dock.runpy, "run_path", return_value={"default_command": defaults.get}):
            self.assertEqual(dock.launch_command(terminal), ("foot",))
            self.assertEqual(dock.launch_command(browser), ("firefox",))
            defaults["browser"] = "chromium"
            self.assertEqual(dock.launch_command(browser), ("chromium",))
            self.assertEqual(dock.launch_command(["swaymsg", "[con_id=4] focus"]),
                             ["swaymsg", "[con_id=4] focus"])
        with patch.object(Path, "is_file", return_value=False):
            self.assertEqual(dock.launch_command(terminal), ("alacritty",))

    def test_proot_resolves_the_unix_path_before_sending(self):
        with patch.object(dock.socket, "socket") as create:
            client = create.return_value.__enter__.return_value
            client.sendto.side_effect = FileNotFoundError("PRoot cannot map this sendto address")
            client.send.return_value = 7
            self.assertTrue(dock.send_command(Path(dock.PIDFILE), "refresh"))
            client.connect.assert_called_once_with(dock.PIDFILE + ".events")
            client.send.assert_called_once_with(b"refresh")
            client.sendto.assert_not_called()

    def test_exactly_one_listener_queues_toggle_and_refresh(self):
        import subprocess
        import sys
        import time
        code = """
import runpy, sys
module = runpy.run_path(sys.argv[1])
scope = module['main'].__globals__
scope['CONFIG'] = module['Path'](sys.argv[2])
scope['PIDFILE'] = sys.argv[3]
def capture(queue, automatic):
    assert automatic
    queue.settimeout(5)
    for i in range(5):
        print(queue.recv(64).decode(), flush=True)
scope['show_dock'] = capture
module['main'](['start'])
"""
        process = subprocess.Popen([sys.executable, "-B", "-c", code, str(PATH),
                                    str(dock.CONFIG), dock.PIDFILE],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 4
            while (not Path(dock.PIDFILE + ".events").is_socket() and process.poll() is None
                   and time.monotonic() < deadline):
                time.sleep(0.02)
            self.assertEqual(Path(dock.PIDFILE).read_text(), str(process.pid))
            for args in (["start"], ["toggle"], ["toggle"], ["position", "left"], ["refresh"]):
                self.assertEqual(dock.main(args), 0)
            result, error = process.communicate(timeout=5)
            self.assertEqual(process.returncode, 0, error)
            self.assertEqual(result.splitlines(), ["refresh", "toggle", "toggle", "refresh", "refresh"])
            self.assertEqual(dock.settings()["position"], "left")
            self.assertFalse(Path(dock.PIDFILE + ".events").exists())
        finally:
            if process.poll() is None:
                process.terminate()
                process.communicate(timeout=5)
