from pathlib import Path
import json
import os
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

BIN = Path(__file__).resolve().parents[1] / "core/bin"


class MenuProviders(unittest.TestCase):
    def setUp(self):
        self.menu = runpy.run_path(str(BIN / "omarchy-menu-ui"))["dispatch"].__globals__
        self.actions = self.menu["actions"]()["save"].__globals__
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name).resolve()
        self.file = self.root / "desktop-region.json"
        self.actions.update(CONFIG=self.file, INDICATORS=self.root)
        self.engine = dict(desktop_languages=lambda: {"zh-CN":"zh_CN.UTF-8", "en":"en_US.UTF-8"},
                           desktop_language=lambda: "zh-CN", desktop_font=lambda: "",
                           desktop_fonts=lambda: ["Font B", "Font A"], save_desktop_language=Mock(),
                           save_desktop_font=Mock(), bar_setting=lambda _:None)
        self.menu.update(theme_engine=lambda:self.engine, session_running=lambda _:True,
                         software_entries=lambda:{}, refresh_chrome=Mock(), wl_env=lambda:{},
                         wofi_pick=Mock(), tools=lambda:{"routes":lambda en:{}})
        self.call = lambda key: self.menu["dispatch"](key, {}, "Test")

    def test_font_preview_cancel_apply_and_cleanup(self):
        path = self.root / "preview.css"
        self.engine["font_preview"] = Mock(return_value=path)
        for answer in ("", "取消", "应用字体  Font A"):
            path.touch()
            self.menu["wofi_pick"].side_effect=["Font A", answer]
            self.call("appearance.font")
            self.assertFalse(path.exists())
            self.engine["font_preview"].assert_called_with("Font A")
        self.engine["save_desktop_font"].assert_called_once_with("Font A")
        self.menu["refresh_chrome"].assert_called_once()

    def test_language_picks_only_a_reported_utf8_locale(self):
        for answer in ("", "en", "简体中文  ✓", "English"):
            self.menu["wofi_pick"].return_value=answer
            self.call("setup.region.language")
        self.engine["save_desktop_language"].assert_called_once_with("en")
        self.menu["refresh_chrome"].assert_called_once()

    def test_hide_unavailable_subtrees_without_sorting_or_running_jsonc(self):
        data = {"learn":{"label":"Learn"}, "learn.keybindings":{"label":"Keys"},
                "install":{"label":"Install"}, "install.foo":{"label":"Unknown", "action":"any"},
                "apps":{"label":"Apps"}, "appearance":{"label":"Appearance"}, "appearance.font":{"label":"Font"}}
        zh = {"apps":{"label":"应用"}}
        for lang, label in (("zh-CN","应用"), ("en","Apps")):
            self.engine["desktop_language"] = lambda:lang
            rows = self.menu["MenuModel"](data,zh).rows("root")
            self.assertEqual([r[0] for r in rows.values()],["learn","apps","appearance"])
            self.assertEqual(list(rows.values())[1][2], label)

    def test_dock_conflict_and_upstream_background_mapping(self):
        with patch("subprocess.Popen") as popen:
            popen.return_value.wait.return_value = 0
            with self.assertRaises(ValueError):
                self.call("appearance.dock.position.top")
            popen.assert_not_called()
            self.call("appearance.dock.background.clear")
            popen.assert_called_once_with(["/usr/local/bin/omarchy-dock","background","none"],env={})
            self.menu["session_running"] = lambda _:False
            self.call("appearance.dock.position.top")
            self.assertEqual(popen.call_args.args[0][-2:],["position","top"])

    def test_exact_toggle_and_clock_states(self):
        for label, shown in (("notifications-on", False), ("idle-lock-on",True), ("nightlight-on",True)):
            self.assertEqual(self.actions["state"]("trigger.toggle."+label),(shown, False))
        (self.root / "dnd").touch()
        self.assertTrue(self.actions["state"]("trigger.toggle.notifications-on")[0])
        bar = self.menu["bar_state"]
        self.assertEqual(bar("appearance.top-bar.indicators.clock.sunday-24h"), (True,True))
        self.assertFalse(bar("appearance.top-bar.indicators.clock.stacked-time")[0])
        self.engine["bar_setting"] = {"position":"left"}.get
        self.assertEqual(bar("appearance.top-bar.indicators.clock.stacked-time"), (True,True))

    def test_preserve_unrelated_or_unreadable_prefs(self):
        self.file.write_text('{"other":123}')
        self.actions["save"]("timezone","UTC")
        self.assertEqual(self.actions["preferences"](), {"other":123,"timezone":"UTC"})
        for bad in ('{"a":1,"a":2}', '[]', '{'):
            self.file.write_text(bad)
            with self.assertRaises(ValueError):
                self.actions["save"]("icons","Adwaita")
            self.assertEqual(self.file.read_text(), bad)
        self.file.rename(self.root / "personal")
        self.file.symlink_to(self.root / "personal")
        with self.assertRaises(ValueError):
            self.actions["save"]("icons","Papirus")
        self.assertEqual(self.file.read_text(), "{")

    def test_sway_policies_only_target_windows_and_active_workspace(self):
        leaf = dict(nodes=[],floating_nodes=[],type="con", app_id="alacritty",id=444,focused=True)
        ws = dict(nodes=[leaf], floating_nodes=[], type="workspace", name="1",focused=False,rect=dict(width=1600,height=720))
        calls = []
        self.actions.update(tree=lambda:ws, sway=calls.append)
        self.actions["apply_windows"]({"one-window-ratio":True, "opacity":"glassy", "gaps":False})
        self.assertIn("[con_id=444] opacity set 0.78", calls)
        self.assertIn("gaps horizontal current set 440", calls)
        self.assertFalse(any("floating" in row for row in calls))
        self.actions["apply_windows"]({"layout":"floating"},dict(change="new",container=leaf))
        self.assertIn("[con_id=444] floating enable",calls)

    def test_reload_uses_serialized_wallpaper_and_policy_restore(self):
        with patch("subprocess.run") as run:
            self.call("update.config.hyprland")
            run.assert_called_once_with(["/usr/local/bin/omarchy-theme-engine.py", "restore"],env={},check=True)

    def test_unreadable_device_does_not_take_down_main_menu(self):
        self.menu["tools"] = lambda:{"routes": Mock(side_effect=PermissionError("device"))}
        rows = self.menu["MenuModel"]({"apps":{"label":"Apps"},"appearance":{},
                                       "appearance.font":{"label":"Font"}}, {}).rows("root")
        self.assertEqual([r[0] for r in rows.values()], ["apps","appearance"])

    def test_proot_never_falls_back_to_shell_or_host_system_commands(self):
        with patch.dict(os.environ, OMARCHY_RUNTIME_KIND="proot-app"), patch("subprocess.Popen") as start:
            for key in ("system.shutdown","setup.security.sshd","setup.security.passwordless-sudo",
                        "system.unlisted","update.kernel"):
                self.menu["dispatch"](key, {"action":"untrusted"}, "x")
            start.assert_not_called()
            self.assertEqual(self.menu["wofi_pick"].call_count,5)
