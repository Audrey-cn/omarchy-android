"""Exercise desktop-only menu actions with a private home and fake host queue."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch


BIN = Path(__file__).resolve().parents[1] / "core/bin"


class ExtraActions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.config = self.home / ".config"
        self.config.mkdir()
        self.ind = self.home / "indicators"
        self.ind.mkdir()
        self.queue = self.home / "host"
        environment = patch.dict(os.environ, HOME=str(self.home), PATH=str(self.bin),
                                 XDG_CONFIG_HOME=str(self.config), OMARCHY_RUNTIME_KIND="proot-app")
        environment.start()
        self.addCleanup(environment.stop)
        self.actions = runpy.run_path(str(BIN / "omarchy-menu-actions.py"))["execute"].__globals__
        self.actions.update(QUEUE=self.queue, INDICATORS=self.ind)
        self.engine = runpy.run_path(str(BIN / "omarchy-theme-engine.py"))["desktop_css"].__globals__
        self.engine.update(CONFIG_DIR=str(self.config), __file__=str(self.bin / "engine.py"))
        self.menu = dict(wofi_pick=Mock(return_value=""), theme_engine=lambda: self.engine,
                         tr=lambda zh, en: en, wl_env=lambda: dict(os.environ))

    def execute(self, key):
        self.actions["execute"](key, self.menu)

    def program(self, name):
        path = self.bin / name
        path.write_text("#!/bin/sh\nexit 0\n")
        path.chmod(0o755)
        return path

    def test_real_commands_and_alternatives_only(self):
        key = "setup.default.editor.plain"
        for route in (key, "setup.default.browser.omarchy", "update.process.browser",
                      "appearance.workspace-layout.scrolling", "setup.default.dictation.hex"):
            self.assertNotIn(route, self.actions["routes"]())
        self.program("omarchy-plain")
        self.assertIn("GTK", self.actions["routes"](True)[key])
        self.execute(key)
        self.assertEqual(self.actions["default_command"]("editor"), "omarchy-plain")
        env = self.engine["desktop_env"](dict(os.environ))
        self.assertEqual((env["EDITOR"], env["VISUAL"]), ("omarchy-plain", "omarchy-plain"))
        with patch("subprocess.Popen") as start:
            self.execute("setup.config.hyprland")
            self.assertEqual(start.call_args.args[0], ["omarchy-plain", str(self.config / "sway/config")])
        self.program("subl")
        self.execute("setup.default.editor.sublime")
        self.assertEqual(self.actions["default_command"]("editor"), "subl")
        self.assertTrue(self.actions["state"]("setup.default.editor.sublime")[1])

    def test_only_generated_gtk_styles_change_and_reset_requires_confirmation(self):
        css = "button { border-radius: 8px; }"
        self.actions["save"]("icons", "Custom")
        self.execute("appearance.windows.corners.rounded")
        self.execute("appearance.animations-off")
        self.assertTrue(self.actions["state"]("appearance.windows.corners.rounded")[1])
        self.assertFalse(self.actions["state"]("appearance.animations-off")[0])
        styled = self.engine["menu_css"]({"foreground":"#123456", "accent":"#345678"}, css)
        self.assertIn("border-radius: 12px", styled)
        self.assertNotIn("border-radius: 0", styled)
        self.assertIn("background-color 0ms ease", styled)
        self.assertEqual(self.engine["desktop_css"](css, appearance=False), css)
        self.execute("appearance.windows.corners.sharp")
        self.execute("appearance.animations-on")
        self.assertIn("border-radius: 0;", self.engine["desktop_css"](css))
        self.execute("update.config.shell")
        self.assertIn("gtk-corners", self.actions["preferences"]())
        self.menu["wofi_pick"].side_effect = lambda title, choices, *_: choices[-1]
        self.execute("update.config.shell")
        self.assertEqual(self.actions["preferences"](), {"icons": "Custom"})
        self.assertEqual(self.engine["desktop_css"](css), css)
        path = self.actions["CONFIG"]
        path.write_text('{"gtk-animations":"personal"}')
        with self.assertRaises(ValueError):
            self.execute("update.config.shell")
        self.assertEqual(path.read_text(), '{"gtk-animations":"personal"}')

    def test_android_filter_uses_host_protocol_without_toggling_twice(self):
        marker = self.ind / "night"
        self.menu["wofi_pick"].side_effect = lambda title, choices, *_: choices[0]

        def toggle(command, **kwargs):
            self.assertEqual(command, ["/usr/local/bin/omarchy-indicator", "toggle", "night"])
            marker.unlink() if marker.exists() else marker.touch()

        with patch("subprocess.run", side_effect=toggle) as call:
            self.execute("setup.config.hyprsunset")
            self.execute("setup.config.hyprsunset")
            self.execute("update.process.hyprsunset")
            self.actions["restore"]()
            self.assertEqual(call.call_count, 1)
            self.assertTrue(marker.is_file())
            self.assertIn("update.config.hyprsunset", self.actions["routes"]())
            self.execute("update.config.hyprsunset")
            self.assertFalse(marker.exists())
        requests = [json.loads(p.read_text()) for p in sorted(self.queue.glob("*.json"))]
        self.assertEqual(requests[-1], {"action": "night_mode", "enabled": False})
        self.assertIn({"action": "night_mode", "enabled": True}, requests)
        with patch.dict(os.environ, OMARCHY_RUNTIME_KIND="proot"):
            self.assertFalse(any(k.endswith(".hyprsunset") for k in self.actions["routes"]()))
        marker.symlink_to(self.home / "personal")
        self.assertNotIn("setup.config.hyprsunset", self.actions["routes"]())

    def test_tmux_initializes_only_unconfigured_homes_without_touching_live_sessions(self):
        self.program("tmux")
        source = self.home / "stock"
        source.write_text('set -g extended-keys-format csi-u\n# omarchy-menu-tmux-keybindings\n'.ljust(4185))
        self.actions.update(TMUX_STOCK=source)
        route = "update.config.tmux"
        self.assertNotIn(route, self.actions["routes"]())
        self.actions.update(TMUX_HASH=hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertIn(route, self.actions["routes"]())
        target = self.config / "tmux/tmux.conf"
        self.execute(route)
        self.assertFalse(target.exists())
        self.menu["wofi_pick"].side_effect = lambda title, choices, *_: choices[-1]
        legacy = self.home / ".tmux.conf"
        legacy.write_text("mine")
        self.assertNotIn(route, self.actions["routes"]())
        legacy.unlink()
        with patch("subprocess.run") as run, patch("subprocess.Popen") as start:
            self.execute(route)
            self.assertEqual(target.read_text().strip(), "bind ? list-keys")
            target.write_text("personal")
            self.assertNotIn(route, self.actions["routes"]())
            with self.assertRaises(ValueError):
                self.execute(route)
            self.assertEqual(target.read_text(), "personal")
            run.assert_not_called()
            start.assert_not_called()

    def test_optional_waybar_adapter_isolated_from_failures(self):
        config = self.config / "config.jsonc"
        style = self.config / "style.css"
        style.write_text("button {}")
        stock = {str(config): '{"position":"top"}', str(style): style.read_text()}

        def render():
            return self.engine["runtime_waybar"](config, style, stock, False, self.home)[0]

        self.assertEqual(render(), config)
        sibling = self.bin / "omarchy-noble.py"
        change = 'def extend_waybar(data, vertical):\n    data["adapter"] = not vertical\n'
        sibling.write_text(change + '    raise RuntimeError("missing optional panel")\n')
        self.assertEqual(render(), config)
        sibling.write_text(change)
        self.assertEqual(json.loads(render().read_text()), {"position":"top", "adapter":True})
        self.assertFalse(config.exists())

    def test_plain_editor_keeps_external_changes_links_and_binary_data(self):
        editor = runpy.run_path(str(BIN / "omarchy-plain"))
        snapshot, save = editor["snapshot"], editor["save_text"]
        path = self.home / "a file"
        save(path, None, "原文\r\n")
        path.chmod(0o640)
        self.assertEqual(snapshot(path)[-1], "原文\r\n")
        save(path, snapshot(path), "我的修改")
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        old = snapshot(path)
        path.write_text("another program")
        for stale in (old, None):
            with self.assertRaises(ValueError):
                save(path, stale, "stale write")
        self.assertEqual(path.read_text(), "another program")
        link = self.home / "link"
        link.symlink_to(path)
        hard = self.home / "hard"
        hard.hardlink_to(path)
        for item in (link, hard, path):
            with self.assertRaises(ValueError):
                snapshot(item)
        hard.unlink()
        for data in (b"\xff", b"bad\0data", b"a" * (editor["MAX_BYTES"] + 1)):
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                snapshot(path)
            self.assertEqual(path.read_bytes(), data)
