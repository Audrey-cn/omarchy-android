"""Exercise the old updater's restore entry point without a real compositor."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


class ThemeUpgradePreservation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.runtime = root / "tmp"
        self.runtime.mkdir()
        spec = importlib.util.spec_from_file_location("upgrade_theme", ROOT / "core/bin/omarchy-theme-engine.py")
        self.engine = engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        self.config = root / ".config"
        self.state = root / "state"
        engine.CONFIG_DIR = str(self.config)
        engine.RUNTIME_SWAY = str(root / "omarchy-sway.conf")
        engine.OMARCHY_PATH = str(root)
        engine.STATE_DIR = str(self.state)
        engine.THEME_DIR = str(self.state / "theme")
        for theme, accent in [("tokyo-night", "#123456"), ("other", "#abcdef")]:
            target = root / "themes" / theme
            target.mkdir(parents=True)
            (target / "colors.toml").write_text(f'accent = "{accent}"\n')
        for name, value in [("wl_env", {}), ("prepare_wallpaper", "wallpaper"), ("show_wallpaper", None)]:
            self.mock(engine, name, value)
        for name, value in [("run", None), ("Popen", None), ("check_output", "")]:
            self.mock(engine.subprocess, name, value)

    def mock(self, obj, name, value):
        context = patch.object(obj, name, return_value=value)
        self.addCleanup(context.stop)
        return context.start()

    def put(self, relative, text):
        target = self.config / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        return target

    def menu_action(self):
        action = runpy.run_path(str(ROOT / "core/bin/omarchy-menu-ui"))["execute_item_action"]
        self.notice = Mock()
        action.__globals__.update(theme_engine=lambda: vars(self.engine), wofi_pick=self.notice,
                                  wl_env=lambda: {"SWAYSOCK": "test"})
        return lambda route: action("appearance.top-bar." + route, {}, route)

    def bar(self):
        config, style, _ = self.engine.panel_files("waybar", self.runtime)
        return json.loads(config.read_text()), style.read_text()

    def test_menu_position_and_background_survive_restore_without_editing_originals(self):
        style = self.put("waybar/style.css", "/* personal */\n* { font-size: 13px; }\n")
        self.engine.restore_theme()
        config = self.config / "waybar/config.jsonc"
        before = config.read_bytes(), style.read_bytes()
        choose = self.menu_action()
        for position in ("left", "right", "bottom", "top"):
            choose("position." + position)
            for mode, expected in (("clear", "transparent"), ("glassy", "alpha(@background, 0.72)"),
                                   ("opaque", "@background")):
                choose("background." + mode)
                modules, css = self.bar()
                self.assertEqual(modules["position"], position)
                self.assertIn("custom/power", modules["modules-right"])
                self.assertIn("window#waybar { background-color: " + expected, css)
                self.assertIn("window#waybar * { background-color: transparent;", css)
                self.assertIn(style.as_uri(), css)
                if position in ("left", "right"):
                    self.assertNotIn("height", modules)
                    self.assertIn("\n", modules["clock"]["format"])
                    self.assertIn("margin-top: 30px", css)
                else:
                    self.assertEqual(modules["height"], 28)
                    self.assertNotIn("\n", modules["clock"]["format"])
        self.notice.assert_not_called()
        choose("position.right")
        self.engine.apply_theme("other")
        self.engine.restore_theme()
        modules, css = self.bar()
        self.assertEqual(modules["position"], "right")
        self.assertIn("#abcdef", css)
        self.assertIn(style.as_uri(), css)
        self.assertEqual((config.read_bytes(), style.read_bytes()), before)

    def test_menu_clock_formats_are_per_orientation_and_battery_toggle_is_reversible(self):
        self.engine.restore_theme()
        choose = self.menu_action()
        keys = ("sunday-24h", "sunday-12h", "sunday-seconds-24h", "sunday-seconds-12h",
                "time-24h", "time-12h", "date-24h", "date-12h", "week", "iso",
                "stacked-24h", "stacked-12h", "stacked-date", "stacked-time")
        for key in keys:
            if key == "stacked-24h":
                choose("position.left")
            choose("indicators.clock." + key)
            clock = self.bar()[0]["clock"]
            self.assertEqual(clock["format"], "{:" + self.engine.CLOCK_FORMATS[key] + "}")
            self.assertEqual(clock.get("interval") == 1, "seconds" in key)
            self.assertEqual("\n" in clock["format"], key.startswith("stacked-"))
        self.notice.assert_not_called()
        choose("indicators.clock.time-24h")
        self.assertIn("上方", self.notice.call_args.args[1][0])
        self.assertIn("\n", self.bar()[0]["clock"]["format"])
        choose("position.top")
        self.assertEqual(self.bar()[0]["clock"]["format"], "{:%H:%M}")
        original = self.bar()[0]["custom/power"]
        choose("indicators.battery-percentage-off")
        self.engine.restore_theme()
        power = self.bar()[0]["custom/power"]
        self.assertIn("cut -d", power["exec"])
        self.assertEqual(power["on-click"], original["on-click"])
        choose("indicators.battery-percentage-on")
        self.assertEqual(self.bar()[0]["custom/power"], original)

    def test_hide_show_are_idempotent_and_scoped_to_the_active_session(self):
        action = runpy.run_path(str(ROOT / "core/bin/omarchy-menu-ui"))["execute_item_action"]
        session, visible = Mock(), Mock(side_effect=[True, False, False, True])
        env = {"SWAYSOCK": "active"}
        with patch.dict(sys.modules, omarchy_session=session), patch("subprocess.Popen") as start, \
                patch.dict(action.__globals__, session_running=visible, wl_env=lambda: env):
            for verb in ("hide", "hide", "show", "show"):
                action("appearance.top-bar." + verb, {}, "")
        session.stop_session_processes.assert_called_once_with({"waybar"}, env)
        start.assert_called_once_with(["/usr/local/bin/launch-waybar"], env=env)

    def test_inset_is_applied_at_launch_and_custom_settings_are_explained(self):
        from test_download_route_ui import load_panel
        panel = load_panel()
        window = Mock()
        self.engine.restore_theme()
        style = self.config / "waybar/style.css"
        original = style.read_bytes()
        with patch.object(runpy, "run_path", return_value=vars(self.engine)):
            panel.OmarchyPanel.apply_bar_inset(window, 92)
            self.assertEqual(style.read_bytes(), original)
            self.assertEqual(self.engine.load_bar_inset(), 64)
            self.assertIn("margin-left: 64px", self.bar()[1])
            self.engine.save_bar_setting("position", "left")
            self.assertIn("margin-bottom: 64px", self.bar()[1])
            style.write_text("window { background-color: black; color: green; }")
            panel.OmarchyPanel.apply_bar_inset(window, 10)
            self.assertIn("用户管理", window.inset_title.set_text.call_args.args[0])
            self.assertEqual(self.engine.load_bar_inset(), 64)
            self.assertEqual(self.bar()[0]["position"], "top")

    def test_comments_links_and_unrecognized_preferences_are_never_overwritten(self):
        self.engine.restore_theme()
        config = self.config / "waybar/config.jsonc"
        original = config.read_bytes()
        choose = self.menu_action()
        config.write_bytes(b"// keep my layout\n" + original)
        self.engine.subprocess.Popen.reset_mock()
        for key in ("background.glassy", "position.left", "indicators.clock.time-24h"):
            choose(key)
            self.assertIn("用户管理", self.notice.call_args.args[1][0])
        self.assertEqual(config.read_bytes(), b"// keep my layout\n" + original)
        config.write_bytes(original)
        unknown = self.put("omarchy/bar-position", "my custom settings")
        choose("position.right")
        self.assertEqual(unknown.read_text(), "my custom settings")
        self.assertIn("未覆盖", self.notice.call_args.args[1][0])
        external = self.runtime / "user"
        external.write_text("opaque")
        link = self.config / "omarchy/bar-background"
        link.symlink_to(external)
        choose("background.clear")
        self.assertTrue(link.is_symlink())
        self.assertEqual(external.read_text(), "opaque")
        config.unlink()
        config.symlink_to(self.put("elsewhere/config", original.decode()))
        choose("indicators.battery-percentage-off")
        self.assertIn("用户管理", self.notice.call_args.args[1][0])
        self.engine.subprocess.Popen.assert_not_called()

    def test_mixed_upgrade_uses_full_themed_panels_without_adopting_personal_css(self):
        originals = {
            "waybar": "/* personal */\n* { font-size: 13px; }\n",
            "wofi": "/* personal */\nwindow { background-color: #1a1b26; }\n",
        }
        for tool, css in originals.items():
            self.put(f"{tool}/style.css", css)
        self.assertTrue(self.engine.restore_theme())
        for theme, color in (("tokyo-night", "#123456"), ("other", "#abcdef")):
            self.assertTrue(self.engine.apply_theme(theme))
            self.assertTrue(self.engine.restore_theme())
            hashes = json.loads((self.state / "theme-files.json").read_text())
            self.engine.subprocess.check_output.reset_mock()
            for tool, css in originals.items():
                original = self.config / tool / "style.css"
                config, style, base = self.engine.panel_files(tool, self.runtime)
                self.assertEqual(style.parent, self.runtime)
                self.assertEqual(style.stat().st_mode & 0o077, 0)
                self.assertEqual(style.read_text(), base + f'@import url("{original.as_uri()}");\n')
                self.assertIn("JetBrainsMono Nerd Font", base)
                self.assertIn(color, base)
                self.assertNotIn(str(original), hashes)
                self.assertEqual(original.read_text(), css)
                if tool == "waybar":
                    self.assertIn("custom/omarchy", json.loads(config.read_text())["modules-left"])
                    self.assertIn(".modules-right", base)
                else:
                    self.assertIn("#entry:selected #text", base)
            self.engine.subprocess.check_output.assert_not_called()

    def test_existing_user_config_or_complete_sheet_has_priority(self):
        bare = self.put("waybar/config", '{"modules-left":["custom/personal"]}')
        style = self.put("waybar/style.css", "* { font-size: 14px; }")
        self.put("wofi/config", "style=/custom/style.css")
        self.assertTrue(self.engine.restore_theme())
        jsonc = bare.with_suffix(".jsonc")
        self.assertFalse(jsonc.exists())
        self.assertFalse((self.config / "wofi/style.css").exists())
        self.assertEqual(self.engine.panel_files("wofi", self.runtime), (None, None, None))
        self.assertEqual(self.engine.panel_files("waybar", self.runtime), (bare, style, None))
        # A pre-fix restore could already have placed a stock file beside config.
        defaults = self.engine.render_styles("tokyo-night")[1]
        jsonc.write_text(defaults[str(jsonc)])
        self.assertEqual(self.engine.panel_files("waybar", self.runtime), (bare, style, None))
        jsonc.write_text('{"modules-right":["custom/personal"]}')
        bare.unlink()
        self.assertTrue(self.engine.restore_theme())
        self.assertEqual(self.engine.panel_files("waybar", self.runtime), (jsonc, style, None))
        self.assertEqual(jsonc.read_text(), '{"modules-right":["custom/personal"]}')
        jsonc.write_text(defaults[str(jsonc)])
        for css in ('@import "custom.css";', "window { background-color: black; color: white; }",
                    "#workspaces button { color: red; }", "* { padding: 0; }", "invalid"):
            style.write_text(css)
            self.assertEqual(self.engine.panel_files("waybar", self.runtime), (jsonc, style, None))
            self.assertEqual(style.read_text(), css)
        self.assertEqual(list(self.runtime.iterdir()), [])

    def test_linked_styles_and_config_stay_under_user_control(self):
        self.assertTrue(self.engine.restore_theme())
        external = self.runtime / "local.css"
        external.write_text("* { font-size: 13px; }")
        for tool in ("waybar", "wofi"):
            style = self.config / tool / "style.css"
            style.unlink()
            style.symlink_to(external)
            self.assertEqual(self.engine.panel_files(tool, self.runtime)[1:], (style, None))
        self.assertTrue(self.engine.apply_theme("other"))
        self.assertEqual(external.read_text(), "* { font-size: 13px; }")
        style = self.config / "waybar/style.css"
        style.unlink()
        style.write_text(external.read_text())
        config = self.config / "waybar/config.jsonc"
        config.rename(self.runtime / "config")
        config.symlink_to(self.runtime / "config")
        self.assertEqual(self.engine.panel_files("waybar", self.runtime), (config, style, None))

    def test_waybar_retries_rejected_fragment_with_same_modules_and_session(self):
        self.put("waybar/style.css", "* { font-size: wrong; }")
        self.assertTrue(self.engine.restore_theme())
        self.engine.subprocess.Popen.reset_mock()
        main = runpy.run_path(str(ROOT / "core/bin/launch-waybar"))["main"]
        self.engine.subprocess.Popen.assert_not_called()
        session = Mock()
        session.select_sway_socket.return_value = "/tmp/sway-test"
        with patch.dict(sys.modules, omarchy_session=session), patch("time.sleep"), \
                patch("runpy.run_path", return_value=vars(self.engine)), \
                patch("subprocess.Popen") as spawn, \
                patch.dict(os.environ, OMARCHY_ANDROID_UPDATES="/tmp/system-test"):
            spawn.return_value.wait.return_value = 1
            main(self.runtime)
        first, retry = (call.args[0] for call in spawn.call_args_list)
        self.assertEqual(first[:-1], retry[:-1])
        self.assertIn("@import", Path(first[-1]).read_text())
        self.assertNotIn("@import", Path(retry[-1]).read_text())
        env = spawn.call_args.kwargs["env"]
        self.assertEqual(env["OMARCHY_ANDROID_UPDATES"], "/tmp/system-test")
        self.assertEqual(env["SWAYSOCK"], "/tmp/sway-test")
        session.stop_session_processes.assert_called_once_with({"waybar", "polybar"}, env)

    def test_wofi_temporary_style_lifetime_and_maintenance_environment(self):
        self.put("wofi/style.css", "window { background-color: #1a1b26; }")
        self.assertTrue(self.engine.restore_theme())
        menu = runpy.run_path(str(ROOT / "core/bin/omarchy-menu-ui"))
        styles = []
        def choose(cmd, **kwargs):
            style = Path(cmd[cmd.index("--style") + 1])
            self.assertIn("#entry:selected", style.read_text())
            self.assertEqual(kwargs["env"]["OMARCHY_ANDROID_UPDATES"], "/tmp/system-test")
            styles.append(style)
            return subprocess.CompletedProcess(cmd, 0, stdout="Update\n")
        def files(tool):
            return self.engine.panel_files(tool, self.runtime)
        with patch.dict(menu["wofi_pick"].__globals__, get_swaysock=lambda: "socket",
                        kill_wofi=Mock(), theme_engine=lambda: {"panel_files": files}), \
                patch.dict(os.environ, OMARCHY_ANDROID_UPDATES="/tmp/system-test"), \
                patch("subprocess.run", side_effect=choose), patch("subprocess.Popen") as spawn:
            self.assertEqual(menu["wofi_pick"]("test", ["Update"]), "Update")
            self.assertFalse(styles[0].exists())
            self.assertTrue(menu["handle_special_route"]("update"))
            self.assertEqual(spawn.call_args.kwargs["env"]["OMARCHY_ANDROID_UPDATES"], "/tmp/system-test")

    def test_restore_does_not_adopt_unknown_or_custom_files_on_upgrade(self):
        edited = ("sway/config", "waybar/config.jsonc", "waybar/style.css", "wofi/style.css",
                  "wofi/grid.css", "mako/config", "omarchy/current/theme/colors.toml")
        for item in edited:
            target = self.config / item
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"personal settings\n")
        # Pre-1.0.36 guests do not have a generation receipt.
        self.assertTrue(self.engine.restore_theme())
        self.assertTrue(self.engine.apply_theme("other"))
        self.assertTrue(self.engine.restore_theme())
        for item in edited:
            self.assertEqual((self.config / item).read_bytes(), b"personal settings\n")
        self.assertIn("#abcdef", (self.state / "theme/colors.toml").read_text())

    def test_fresh_image_seed_upgrades_then_only_unchanged_files_follow_theme(self):
        factory = (ROOT / "core/config/sway/config").read_bytes()
        self.assertEqual(self.engine.FACTORY_SWAY, hashlib.sha256(factory).hexdigest())
        sway = self.config / "sway/config"
        sway.parent.mkdir(parents=True)
        sway.write_bytes(factory)
        self.assertTrue(self.engine.restore_theme())
        self.assertIn("#123456", sway.read_text())
        # A theme made by the previous engine is still recognizable byte-for-byte.
        (self.state / "theme-files.json").unlink()
        self.assertTrue(self.engine.apply_theme("other"))
        self.assertIn("#abcdef", sway.read_text())
        sway.write_bytes(b"local shortcut")
        self.assertTrue(self.engine.apply_theme("tokyo-night"))
        self.assertTrue(self.engine.restore_theme())
        self.assertEqual(sway.read_bytes(), b"local shortcut")
        self.assertIn("#123456", (self.config / "waybar/style.css").read_text())

    def test_dotfile_links_are_not_followed_and_invalid_receipts_do_not_claim_edits(self):
        outside = self.config.parent / "other-checkout"
        outside.mkdir()
        (self.config / "sway").mkdir(parents=True)
        (self.config / "sway/config").symlink_to(outside / "missing")
        (self.config / "wofi").symlink_to(outside, target_is_directory=True)
        self.state.mkdir()
        (self.state / "theme-files.json").write_text("incomplete")
        self.assertTrue(self.engine.restore_theme())
        self.assertEqual(list(outside.iterdir()), [])
        self.assertTrue((self.config / "sway/config").is_symlink())
        self.assertTrue((self.config / "mako/config").is_file())

    def test_downloaded_background_does_not_reapply_configs_or_displace_a_new_selection(self):
        self.assertTrue(self.engine.restore_theme())
        self.engine.prepare_wallpaper.reset_mock()
        self.engine.show_wallpaper.reset_mock()
        meta = self.state / "background.meta"
        meta.write_text("my-photo.png:12:34")
        with patch.object(self.engine, "wallpapers", return_value=["image.webp"]), \
                patch.object(self.engine, "publish_configs") as publish:
            self.engine.refresh_downloaded_wallpaper("tokyo-night")
            meta.write_text("generated:v1:123")
            self.engine.refresh_downloaded_wallpaper("other")
            self.engine.prepare_wallpaper.assert_not_called()
            self.engine.refresh_downloaded_wallpaper("tokyo-night")
            self.assertEqual(self.engine.prepare_wallpaper.call_args.args[:2], ("tokyo-night", "image.webp"))
            self.engine.show_wallpaper.assert_called_once()
            publish.assert_not_called()
