"""Desktop preferences in an isolated home, without changing the host session."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_desktop_polish import load
from test_download_route_ui import Widget, load_panel

BIN = Path(__file__).resolve().parents[1] / "core/bin"


class DesktopPreferences(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.config = self.root / ".config"
        self.prefs = self.config / "omarchy"
        self.prefs.mkdir(parents=True)
        self.state = self.root / "state"
        self.state.mkdir()
        theme = self.root / "themes/tokyo-night"
        theme.mkdir(parents=True)
        (theme / "colors.toml").write_text('background="#101112"\nforeground="#d0d1d2"\n'
                                            'accent="#808182"\ncolor8="#4a4b4c"\n')
        spec = importlib.util.spec_from_file_location("desktop_preferences", BIN / "omarchy-theme-engine.py")
        self.engine = engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        engine.CONFIG_DIR = str(self.config)
        engine.STATE_DIR = str(self.state)
        engine.OMARCHY_PATH = str(self.root)
        engine.SESSION_BIN = self.bin
        engine.ZONEINFO = self.root / "zoneinfo"
        engine.ICON_DIRS = (self.root / "icons",)
        env = patch.dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"])
        env.start()
        self.addCleanup(env.stop)
        self.command("fc-list", r"""
            [ "$1" = "-f" ] || exit 1
            case "$3" in
                :spacing=90) printf '%s\n' '雙寬 Mono' 'DejaVu Sans Mono' ;;
                :spacing=100) printf '%s\n' 'DejaVu Sans Mono' 'Omarchy' 'Symbols Nerd Font Mono' \
                    'Noto Color Emoji' 'Mono"; @import' 'Font Awesome' 'JetBrainsMono Nerd Font' ;;
            esac
        """)
        self.command("locale", r"""
            case "$1" in
                -a) printf 'C\nC.utf8\nPOSIX\nzh_CN.utf8\nen_US.UTF-8\n' ;;
                charmap) printf 'UTF-8\n' ;;
            esac
        """)

    def command(self, name, script):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + script)
        path.chmod(0o755)
        return path

    def test_denied_preference_lookup_uses_available_locale_without_writing(self):
        language = self.prefs / "desktop-language"
        language.write_text("en")
        with patch.object(Path, "is_file", side_effect=PermissionError):
            self.assertEqual(self.engine.desktop_language(), "zh-CN")
            self.assertEqual(self.engine.desktop_font(), "")
        self.assertEqual(language.read_text(), "en")

    def stock_files(self):
        _, rendered = self.engine.render_styles("tokyo-night")
        # Identical output captured for this palette and 30px inset from
        # desktop-v1.0.35 and both 1.0.36 packages (before and after 92f8040).
        hashes = {
            "waybar/config.jsonc": "d3943e1d8869f0532be3994b5e401928ab9fb8e0e7a58e33c190af1f499770c7",
            "waybar/style.css": "9eadcf03af8d6194eca60ff3be01f0babf2c34547598a34003e18e2c64325343",
            "wofi/style.css": "6f163937c6fc1e48247eddc16a1131fc806fc8f100d620a13d0fda9bbd6cf5f0",
        }
        originals = {}
        for name, digest in hashes.items():
            path = self.config / name
            path.parent.mkdir(exist_ok=True)
            originals[path] = rendered[str(path)].encode("utf-8")
            self.assertEqual(hashlib.sha256(originals[path]).hexdigest(), digest)
            path.write_bytes(originals[path])
        return originals

    def test_fontconfig_filters_deduplicates_and_previews_before_saving(self):
        e = self.engine
        self.assertEqual(e.desktop_fonts(), ["DejaVu Sans Mono", "JetBrainsMono Nerd Font", "雙寬 Mono"])
        for name in ("unknown", "Noto Color Emoji", "Mono\"; @import", "../fonts"):
            with self.assertRaises(ValueError):
                e.save_desktop_font(name)
            with self.assertRaises(ValueError):
                e.font_preview(name, self.root)
        preview = e.font_preview("雙寬 Mono", self.root)
        self.assertIn("'雙寬 Mono', 'JetBrainsMono Nerd Font', 'Noto Sans CJK SC'", preview.read_text())
        self.assertEqual(preview.stat().st_mode & 0o077, 0)
        self.assertFalse((self.prefs / "desktop-font").exists())
        e.save_desktop_font("雙寬 Mono")
        self.assertNotIn("雙寬 Mono", e.font_preview("", self.root).read_text())
        self.assertEqual(e.desktop_font(), "雙寬 Mono")
        e.save_desktop_font("")
        self.assertEqual(e.desktop_font(), "")

    def test_legacy_templates_follow_font_in_memory_only_and_custom_styles_win(self):
        e = self.engine
        originals = self.stock_files()
        e.save_desktop_font("DejaVu Sans Mono")
        e.save_bar_setting("position", "left")
        for tool in ("waybar", "wofi"):
            config, runtime, _ = e.panel_files(tool, self.root)
            css = runtime.read_text()
            self.assertIn("'DejaVu Sans Mono', 'JetBrainsMono Nerd Font'", css)
            if tool == "waybar":
                self.assertEqual(json.loads(config.read_text())["position"], "left")
            else:
                self.assertIn("alpha(#d0d1d2, 0.08)", css)
                self.assertIn("#entry:selected #text { color: #808182;", css)
            path = self.config / tool / "style.css"
            self.assertEqual(path.read_bytes(), originals[path])
            path.write_text("/* personal */\n* { font-size: 13px; }\n")
            css = e.panel_files(tool, self.root)[1].read_text()
            self.assertIn("DejaVu Sans Mono", css)
            self.assertIn(path.as_uri(), css)
            path.write_text('@import "mine.css";')
            self.assertEqual(e.panel_files(tool, self.root)[1], path)
            self.assertEqual(path.read_text(), '@import "mine.css";')

    def test_language_formats_timezone_and_icons_are_validated_independently(self):
        e = self.engine
        self.assertEqual(e.desktop_languages(), {"zh-CN": "zh_CN.UTF-8", "en": "en_US.UTF-8"})
        self.assertEqual(e.desktop_language(), "zh-CN")
        with self.assertRaises(ValueError):
            e.save_desktop_language("not-installed")
        e.save_desktop_language("en")
        original = {"LC_ALL": "C", "OMARCHY_ANDROID_UPDATES": "/tmp/system-test", "SWAYSOCK": "/tmp/sway"}
        env = e.desktop_env(original)
        self.assertEqual(env["LC_ALL"], "en_US.UTF-8")
        self.assertEqual(original["LC_ALL"], "C")
        region = self.prefs / "desktop-region.json"
        zone = e.ZONEINFO / "Asia/Shanghai"
        zone.parent.mkdir(parents=True)
        zone.write_bytes(b"TZif2")
        icons = self.root / "icons/Papirus"
        icons.mkdir(parents=True)
        (icons / "index.theme").write_text("[Icon Theme]\n")
        region.write_text(json.dumps({"formats": "zh_CN.UTF-8", "timezone": "Asia/Shanghai", "icons": "Papirus"}))
        env = e.desktop_env(original)
        self.assertEqual(env["LANGUAGE"], "en_US:en")
        self.assertEqual(env["LC_MESSAGES"], "en_US.UTF-8")
        self.assertEqual(env["LC_TIME"], "zh_CN.UTF-8")
        self.assertEqual(env["LC_NUMERIC"], "zh_CN.UTF-8")
        self.assertNotIn("LC_ALL", env)
        self.assertEqual(env["TZ"], "Asia/Shanghai")
        self.assertEqual(e.desktop_icons(), "Papirus")
        self.assertEqual(env["OMARCHY_ANDROID_UPDATES"], "/tmp/system-test")
        self.assertEqual(env["SWAYSOCK"], "/tmp/sway")
        region.write_text(json.dumps({"formats": "ar_EG.UTF-8", "timezone": "../etc/passwd", "icons": "../Papirus"}))
        self.assertEqual(e.desktop_env(original)["LC_ALL"], "en_US.UTF-8")
        self.assertNotIn("TZ", e.desktop_env(original))
        self.assertEqual(e.desktop_icons(), "")
        region.write_text(json.dumps({"timezone": "Asia/Shanghai", "formats": {"invalid": True}}))
        self.assertEqual(e.desktop_env(original)["TZ"], "Asia/Shanghai")
        region.write_text("not json")
        self.assertEqual(e.desktop_icons(), "")

    def test_damaged_locale_or_missing_font_has_a_safe_fallback(self):
        self.command("locale", r"""
            case "$1" in
                -a) printf 'C.utf8\nzh_CN.utf8\nen_US.utf8\n' ;;
                charmap) [ "$LC_ALL" = C.UTF-8 ] && echo UTF-8 || echo ANSI_X3.4-1968 ;;
            esac
        """)
        self.command("fc-list", "exit 1")
        e = self.engine
        self.assertEqual(e.desktop_languages(), {"en": "C.UTF-8"})
        self.assertEqual(e.desktop_env({})["LANG"], "C.UTF-8")
        with self.assertRaises(ValueError):
            e.save_desktop_language("zh-CN")
        (self.prefs / "desktop-font").write_text("Removed Font")
        self.assertEqual(e.desktop_font(), "")
        self.assertEqual(e.desktop_fonts(), [])

    def test_editor_needs_an_installed_command_and_grid_selects_the_requested_terminal(self):
        for editor in ("nvim", "hx", "cursor", "sublime_text"):
            self.command(editor, "exit 0")
        env = {"PATH": str(self.bin), "EDITOR": "before", "VISUAL": "before"}
        region = self.prefs / "desktop-region.json"
        for editor, expected in (("nvim", "nvim"), ("helix", "hx"), ("cursor", "cursor"),
                                 ("sublime_text", "sublime_text"), ("missing", "before"),
                                 ("code", "before"), ("vim --cmd invalid", "before"), (None, "before")):
            region.write_text(json.dumps({"editor": editor}))
            saved = self.engine.desktop_env(env)
            self.assertEqual((saved["EDITOR"], saved["VISUAL"]), (expected, expected))
        region.write_text('{"editor":"cursor","editor":"nvim"}')
        self.assertEqual(self.engine.desktop_env(env)["EDITOR"], "before")
        grid = load("preference_grid_terminal", "core/bin/omarchy-app-grid")
        grid.__file__ = str(self.bin / "omarchy-app-grid")
        self.assertEqual(grid.terminal_command(), "alacritty")
        actions = self.bin / "omarchy-menu-actions.py"
        actions.write_text('def default_command(key):\n    assert key == "terminal"\n    return "foot"\n')
        self.assertEqual(grid.terminal_command(), "foot")
        actions.write_text('def default_command(key): return "bad options"\n')
        self.assertEqual(grid.terminal_command(), "alacritty")

    def test_linked_preferences_and_malformed_personal_files_are_left_alone(self):
        external = self.root / "personal"
        external.write_text("DejaVu Sans Mono")
        pref = self.prefs / "desktop-font"
        pref.symlink_to(external)
        for choice in ("", "雙寬 Mono"):
            with self.assertRaises(ValueError):
                self.engine.save_desktop_font(choice)
        self.assertTrue(pref.is_symlink())
        self.assertEqual(external.read_text(), "DejaVu Sans Mono")
        pref.unlink()
        pref.hardlink_to(external)
        with self.assertRaises(ValueError):
            self.engine.save_desktop_font("")
        self.assertTrue(pref.samefile(external))
        pref = self.prefs / "desktop-language"
        pref.write_text("custom locale\n# notes")
        with self.assertRaises(ValueError):
            self.engine.save_desktop_language("en")
        self.assertEqual(pref.read_text(), "custom locale\n# notes")

    def test_terminal_wrapper_preserves_command_driver_and_explicit_user_options(self):
        e = self.engine
        e.save_desktop_font("DejaVu Sans Mono")
        e.save_desktop_language("en")
        fake = self.command("terminal", 'printf "%s\\n" "$GALLIUM_DRIVER" "$LANG" "$@"\nexit 17\n')
        source = (BIN / "omarchy-theme-engine.py").read_text().replace("/root/.config", str(self.config))
        script = self.bin / "omarchy-theme-engine.py"
        script.write_text(source.replace("/usr/bin/alacritty", str(fake)))
        script.chmod(0o755)
        wrapper = (BIN / "alacritty").read_text().replace("/root/.config", str(self.config))
        wrapper = wrapper.replace("/usr/local/bin/omarchy-theme-engine.py", str(script))
        command = ["-e", "bash", "-c", 'echo "$2"; printf ok', "--option"]
        env = dict(os.environ, OMARCHY_RUNTIME_KIND="proot-app")
        for key in ("GALLIUM_DRIVER", "MESA_LOADER_DRIVER_OVERRIDE"):
            env.pop(key, None)
        for explicit in ([], ["--config-file", "my custom.toml"], ["-o", 'font.normal.family="mine"']):
            result = subprocess.run(["/bin/sh", "-c", wrapper, "alacritty", *explicit, *command],
                                    env=env, text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 17, result.stderr)
            options = explicit or ["-o", 'font.normal.family="DejaVu Sans Mono"']
            self.assertEqual(result.stdout.splitlines(), ["softpipe", "en_US.UTF-8", *options, *command])

    def test_grid_uses_localized_application_names_and_passes_language_to_new_apps(self):
        e = self.engine
        grid = load("preference_grid", "core/bin/omarchy-app-grid")
        grid.DESKTOP_DIRS = [str(self.root)]
        grid.desktop_theme = lambda: vars(e)
        (self.root / "demo.desktop").write_text("[Desktop Entry]\nName=Demo\nName[zh_CN]=示例\nExec=demo\n")
        self.assertEqual(grid.load_desktop_apps()[0]["name"], "示例")
        e.save_desktop_language("en")
        app = grid.load_desktop_apps()[0]
        self.assertEqual(app["name"], "Demo")
        session = Mock()
        session.select_sway_socket.return_value = "active"
        self.command("foot", "exit 0")
        (self.prefs / "desktop-region.json").write_text('{"terminal":"foot"}')
        with patch.dict(sys.modules, omarchy_session=session), patch.dict(os.environ, HOME=str(self.root.resolve())), \
                patch.object(grid, "open", side_effect=OSError, create=True), \
                patch("subprocess.check_output", return_value="{}"), patch("subprocess.Popen") as launch:
            grid.launch_app(app)
            self.assertEqual(launch.call_args.args[0], ["demo"])
            grid.launch_app(dict(app, terminal=True))
            self.assertEqual(launch.call_args.args[0], ["foot", "-e", "demo"])
        self.assertEqual(launch.call_args.kwargs["env"]["LANG"], "en_US.UTF-8")

    def test_grid_localizes_tooltips_and_combines_search_with_multi_category_filters(self):
        grid = load("preference_grid_categories", "core/bin/omarchy-app-grid")
        grid.DESKTOP_DIRS = [str(self.root)]
        grid.desktop_theme = lambda: vars(self.engine)
        (self.root / "studio.desktop").write_text(
            "[Desktop Entry]\nName=Studio\nName[zh_CN]=工作室\nName[en]=My Studio\n"
            "Comment=Mix audio\nComment[zh]=编辑音频\nKeywords[zh_CN]=声音;录音;\n"
            "Categories=Video;AudioVideo;Development;X-Test;\nExec=studio --open %f\n"
        )
        chinese = grid.load_desktop_apps()[0]
        self.assertEqual(chinese["tooltip"], "工作室\n编辑音频\n开发工具 · 影音")
        self.assertIn("studio", chinese["search"])
        self.engine.save_desktop_language("en")
        app = grid.load_desktop_apps()[0]
        self.assertEqual(app["tooltip"], "My Studio\nMix audio\nDevelopment · Audio and video")
        self.assertEqual(app["exec"], "studio --open %f")
        self.assertEqual(app["categories"], ["Development", "AudioVideo"])
        self.assertEqual(grid.entry_metadata({"Name": "Hi"}, "id", "en")["categories"], ["Other"])
        window = grid.OmarchyAppGrid.__new__(grid.OmarchyAppGrid)
        window.category, window.search, window.flow, window.empty = Mock(), Mock(), Mock(), Mock()
        child = SimpleNamespace(app_data=app)
        window.flow.get_children.return_value = window.flow.get_selected_children.return_value = [child]
        for key, query in (("all", "工作室"), ("Development", "录音"), ("AudioVideo", " MIX AUDIO ")):
            window.category.get_active_id.return_value = key
            window.search.get_text.return_value = query
            self.assertTrue(window.filter_func(child))
        window.category.get_active_id.return_value = "Office"
        window.on_search_changed(None)
        window.flow.unselect_all.assert_called_once()
        window.empty.set_visible.assert_called_with(True)
        window._launch_and_quit = Mock()
        window.on_activate_selected(None)
        window._launch_and_quit.assert_not_called()

    def test_english_update_panel_keeps_android_confirmation_and_mirror_keys(self):
        panel = load_panel()
        panel.UI_LANGUAGE = "en"
        panel.DOWNLOAD_MIRROR_CFG = str(self.prefs / "download-mirror.json")
        window = panel.OmarchyPanel.__new__(panel.OmarchyPanel)
        window.box = Widget()
        window._load_update_rows = lambda: {
            "desktop": {"state": "available", "installed_version": "1.0.36", "available_version": "1.0.37"},
            "apt": {"state": "available", "detail": "one"},
        }
        request = Mock(return_value=True)
        with patch.dict(os.environ, OMARCHY_RUNTIME_KIND="proot-app"), \
                patch.object(panel, "detect_ubuntu_mirror", return_value="official"), \
                patch.object(panel, "launch_bg") as launch, \
                patch.object(panel.runpy, "run_path", return_value={"request_android_maintenance": request}):
            window.build_update()
            self.assertEqual(window.upd_desk_title.label, "Omarchy Desktop  v1.0.36")
            self.assertEqual(window.upd_desk_status.label, "Update to v1.0.37")
            self.assertEqual(window.upd_apt_status.label, "1 update")
            self.assertEqual(window.upd_apt_btn.label, "Back up and upgrade")
            self.assertFalse(window.upd_all_btn.visible)
            self.assertIn("full backup", window.upd_apt_hint.label)
            window.upd_apt_btn.signals["clicked"](window.upd_apt_btn)
            request.assert_called_once_with()
            self.assertIn("System backup and rollback", window.upd_apt_hint.label)
            launch.assert_not_called()
            self.assertEqual(window._ubuntu_mirror_buttons["tuna"].label, "Tsinghua")
            button = window._download_route_buttons["accel"]
            self.assertEqual(button.label, "China mirror")
            button.signals["clicked"](button)
            self.assertEqual(panel.load_download_mirror()["mode"], "accel")
            window._render_update_state({"desktop": {"state": "failed", "detail": "原始信息"}})
            self.assertEqual(window.upd_desk_status.label, "Check failed")
            self.assertEqual(window.upd_desk_failure.label, "原始信息")

    def test_panel_translates_controls_without_changing_device_data_or_actions(self):
        panel = load_panel()
        window = panel.OmarchyPanel.__new__(panel.OmarchyPanel)
        for language, title in (("zh-CN", "网络状态 (Network)"), ("en", "Network")):
            panel.UI_LANGUAGE = language
            window.box = Widget()
            with patch.object(panel, "load_host_status", return_value={"wifi_ssid": "已连接"}), \
                    patch.object(panel, "get_iface_ip", return_value="10.0.0.20"), \
                    patch.object(panel.os, "listdir", return_value=[]), patch.object(panel, "sh", return_value="OK"), \
                    patch.object(panel.Gtk, "main_quit", create=True), patch.object(panel, "send_host_action") as send:
                window.build_network()
                labels = [w.label for w in window.box.children]
                self.assertEqual(labels[0], "󰖩  " + title)
                self.assertIn("Wi-Fi: 已连接", labels)
                self.assertTrue(any("127.0.0.1:18888" in text for text in labels))
                button = window.box.children[-2]
                button.signals["clicked"](button)
                send.assert_called_once_with("wifi_settings")

    def test_restore_hooks_require_successful_sway_and_installed_executables(self):
        e = self.engine
        env = {"SWAYSOCK": "active", "OMARCHY_ANDROID_UPDATES": "/tmp/system-test"}
        with patch("subprocess.Popen") as start:
            e.restore_session_apps(env)
            dock = self.command("omarchy-dock", "exit 0")
            actions = self.command("omarchy-menu-actions.py", "exit 0")
            tools = self.command("omarchy-tools.py", "exit 0")
            e.restore_session_apps({})
            start.assert_not_called()
            e.restore_session_apps(env)
            self.assertEqual([c.args[0] for c in start.call_args_list],
                             [[str(actions), "restore"], [str(dock), "start"], [str(tools), "resume"]])
            for c in start.call_args_list:
                self.assertEqual(c.kwargs["env"], env)
                self.assertTrue(c.kwargs["start_new_session"])
        with patch.object(e, "render_configs", return_value=({}, {})), patch.object(e, "publish_configs"), \
                patch.object(e, "prepare_wallpaper"), patch.object(e, "wl_env", return_value=env), \
                patch.object(e, "restore_session_apps") as hooks, \
                patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, ["swaymsg"])):
            with self.assertRaises(subprocess.CalledProcessError):
                e.restore_theme()
            hooks.assert_not_called()
