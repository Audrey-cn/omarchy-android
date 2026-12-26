"""Exercise Android cold boot and recovery against an isolated guest file tree."""
import json
import os
from pathlib import Path
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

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

        start(patch.dict(os.environ, OMARCHY_APK_VERSION_NAME="1.0.7", SWAYSOCK=""))
        self.execl = start(patch("os.execl", side_effect=SystemExit(0)))
        self.spawn = start(patch("subprocess.Popen"))
        self.spawn.return_value.wait.side_effect = subprocess.TimeoutExpired("waybar", 0.8)
        self.launch = start(patch("subprocess.run"))

    def socket_path(self, number=1, active=True):
        path = self.runtime / f"sway-ipc.0.{number}.sock"
        listener = socket.socket(socket.AF_UNIX)
        self.addCleanup(listener.close)
        listener.bind(str(path))
        if active:
            listener.listen(32)
        else:
            listener.close()  # A crashed compositor leaves a real socket inode.
        return str(path)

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

    def test_partial_user_settings_get_a_private_bar_without_mpd_or_host_metrics(self):
        self.engine.write_text("old")
        target = self.socket_path()
        self.socket_path(2, active=False)
        for path in (self.sway, self.bar / "style.css", self.state / "theme.name",
                     self.home / ".config/wofi/grid.css", self.home / ".config/mako/config"):
            with self.subTest(path=path):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("personal")
                self.main("production", "theme")
                self.assertEqual(path.read_text(), "personal")
                self.assertFalse((self.bar / "config.jsonc").exists())
                args = self.spawn.call_args.args[0]
                self.assertEqual(args[:2], ["waybar", "-c"])
                fallback = Path(args[2])
                self.assertEqual(fallback.parent, self.runtime)
                self.assertEqual(fallback.stat().st_mode & 0o077, 0)
                config = json.loads(fallback.read_text())
                self.assertEqual(config["modules-left"], ["custom/omarchy", "sway/workspaces"])
                self.assertIn("clock", config["modules-center"])
                self.assertIn("custom/power", config["modules-right"])
                self.assertNotIn("mpd", config)
                self.assertNotIn("cpu", config)
                self.assertEqual(self.spawn.call_args.kwargs["env"]["SWAYSOCK"], target)
                self.assertEqual(args[3], "-s")
                style = Path(args[4])
                self.assertEqual(style.parent, self.runtime)
                self.assertEqual(style.stat().st_mode & 0o077, 0)
                css = style.read_text()
                self.assertIn("background-color: @background", css)
                self.assertIn("JetBrainsMono Nerd Font", css)
                if path.name == "style.css":
                    self.assertTrue(css.endswith(f'@import url("{path.as_uri()}");\n'))
                else:
                    self.assertNotIn("@import", css)
                self.execl.assert_not_called()
                path.unlink()
                shutil.copyfile(ROOT / "core/config/sway/config", self.sway)
        (self.bar / "style.css").symlink_to(self.runtime / "not-created")
        self.main("production", "initial")
        self.execl.assert_not_called()
        self.assertFalse((self.runtime / "not-created").exists())

    def test_partial_profile_matches_desktop_bar_and_keeps_personal_css(self):
        self.engine.write_text("raise RuntimeError('legacy engine must not run')")
        style = self.bar / "style.css"
        style.write_text("/* QA 05731198 */\n* { font-size: 13px; }\n")
        (self.bar / "qa-05731198.jsonc").write_text("unrelated sample")
        (self.state / "theme.name").write_text("saved")
        share = self.home / ".local/share/omarchy"
        palette = share / "themes/saved/colors.toml"
        palette.parent.mkdir(parents=True)
        palette.write_text("background = '#102030'\nforeground = '#f0e0d0'\n"
                           "accent = \"#abcdef\"\ncolor8 = \"#654321\"\n")
        inset = self.home / ".config/omarchy/bar-inset"
        inset.parent.mkdir()
        inset.write_text("41")
        def original_files():
            return {p: p.read_bytes() for p in self.home.rglob("*") if p.is_file()}
        before = original_files()
        target = self.socket_path()
        render = runpy.run_path(str(ROOT / "core/bin/omarchy-theme-engine.py"))["render_configs"]
        with patch.dict(render.__globals__, OMARCHY_PATH=str(share), load_bar_inset=lambda: 41), \
                patch("subprocess.check_output", return_value=""):
            expected = render("saved")[1]
        for mode, suffix in (("production", ""), ("acceptance", ".acceptance")):
            with patch.dict(os.environ, OMARCHY_APK_VERSION_NAME="1.0.7" + suffix):
                self.main(mode, "theme")
            args = self.spawn.call_args.args[0]
            self.assertEqual(self.spawn.call_args.kwargs["env"]["SWAYSOCK"], target)
            self.assertEqual(json.loads(Path(args[2]).read_text()),
                             json.loads(expected["/root/.config/waybar/config.jsonc"]))
            css = Path(args[4]).read_text()
            self.assertEqual(css.split(), (expected["/root/.config/waybar/style.css"] +
                                          f'@import url("{style.as_uri()}");\n').split())
            self.assertEqual(before, original_files())
        self.assertEqual(self.spawn.call_count, 2)
        self.execl.assert_not_called()

    def test_bad_palette_or_rejected_user_css_keeps_full_bar(self):
        self.engine.write_text("old")
        (self.state / "theme.name").write_text("../unknown")
        (self.state / "theme").mkdir()
        (self.state / "theme/colors.toml").write_text('background = "broken; @import bad"')
        style = self.bar / "style.css"
        style.write_text("invalid styling")
        self.spawn.return_value.wait.side_effect = [1]
        self.socket_path()
        self.main("production", "initial")
        first, retry = (call.args[0] for call in self.spawn.call_args_list)
        self.assertEqual(first[:4], retry[:4])
        self.assertIn("custom/audio", json.loads(Path(retry[2]).read_text())["modules-right"])
        self.assertIn("@import", Path(first[4]).read_text())
        css = Path(retry[4]).read_text()
        self.assertNotIn("@import", css)
        self.assertIn("@define-color background #1a1b26;", css)
        self.assertIn("margin-left: 30px", css)
        self.assertEqual(style.read_text(), "invalid styling")

    def test_user_config_with_or_without_a_style_never_falls_back_to_stock(self):
        self.engine.write_text("old")
        target = self.socket_path()
        for name in ("config", "config.jsonc"):
            config = self.bar / name
            config.write_text('{"modules-left":["custom/mine"]}')
            self.main("production", "theme")
            self.assertEqual(self.spawn.call_args.args[0], ["waybar", "-c", str(config)])
            self.assertEqual(self.spawn.call_args.kwargs["env"]["SWAYSOCK"], target)
            self.assertEqual(config.read_text(), '{"modules-left":["custom/mine"]}')
            if name == "config":
                style = self.bar / "style.css"
                style.write_text("/* personal */")
                self.main("production", "theme")
                self.assertEqual(self.spawn.call_args.args[0],
                                 ["waybar", "-c", str(config), "-s", str(style)])
                style.unlink()
            config.unlink()
        self.assertFalse(list(self.runtime.glob("omarchy-waybar-*.jsonc")))
        self.execl.assert_not_called()

    def test_existing_bar_and_single_sway_background_use_private_alias(self):
        self.engine.write_text("old")
        (self.bar / "config.jsonc").write_text("{}")
        (self.bar / "style.css").write_text("/* personal */")
        image = self.home / "选图 $(echo ok);,demo.png"
        image.write_bytes(b"image")
        (self.state / "background.path").write_text(str(image) + "\n")
        target = self.socket_path()
        stale = self.socket_path(2, active=False)
        with patch.dict(os.environ, SWAYSOCK=stale):
            for path in (image, self.state / "background.png"):
                path.write_bytes(b"image")
                self.launch.reset_mock()
                self.main("production", "theme")
                command = self.launch.call_args_list[0].args[0]
                self.assertEqual(command[:3], ["swaymsg", "-s", target])
                self.assertNotIn(image.name, command[-1])
                alias = Path(command[-1].split(" bg ")[1].removesuffix(" fill"))
                self.assertEqual(alias.resolve(), path)
                self.launch.assert_called_with([self.bin / "launch-waybar"],
                                               env=dict(os.environ, SWAYSOCK=target), check=True)
        self.spawn.assert_not_called()
        self.execl.assert_not_called()

    def test_recovered_bridge_can_already_be_showing_the_cached_image(self):
        self.engine.write_text("old")
        image = self.state / "background.png"
        image.write_bytes(b"cached")
        target = self.socket_path()
        proc = self.runtime / "proc/42"
        proc.mkdir(parents=True)
        self.module["PROC"] = proc.parent
        (self.bin / "omarchy_session.py").write_text(
            'def matching_processes(names, env):\n'
            '    assert names == {"swaybg"} and env["SWAYSOCK"] == ' + repr(target) + '\n'
            '    return [42]\n')
        args = ["swaybg", "-i", str(image), "-m", "fill", ""]
        (proc / "cmdline").write_bytes(b"\0".join(map(os.fsencode, args)))
        self.main("production", "theme")
        self.launch.assert_not_called()
        self.spawn.assert_called_once()
        # A blank process created by Sway itself still needs the output command.
        (proc / "cmdline").write_bytes(b"swaybg\0")
        self.main("production", "theme")
        self.assertEqual(self.launch.call_args.args[0][:3], ["swaymsg", "-s", target])

    def test_multiple_live_sessions_need_an_explicit_target_for_both_bar_and_wallpaper(self):
        self.engine.write_text("old")
        (self.state / "background.png").write_bytes(b"image")
        stale = self.socket_path(active=False)
        with self.assertRaises(SystemExit):
            self.main("production", "theme")
        self.socket_path(2)
        target = self.socket_path(3)
        for selected in ("", stale):
            with patch.dict(os.environ, SWAYSOCK=selected), self.assertRaises(SystemExit):
                self.main("production", "theme")
        self.launch.assert_not_called()
        self.spawn.assert_not_called()
        with patch.dict(os.environ, SWAYSOCK=target):
            self.main("production", "theme")
        self.assertEqual(self.launch.call_args.args[0][:3], ["swaymsg", "-s", target])
        self.assertEqual(self.spawn.call_args.kwargs["env"]["SWAYSOCK"], target)

    def test_empty_output_is_not_a_desktop_and_hidden_windows_block_exit(self):
        target = self.socket_path(142)
        active = [{"name": "X11-1", "active": True}]
        virtual = [{"name": "HEADLESS-1", "active": True}]
        def tree(children):
            return {"type": "root", "nodes": [
                {"type": "output", "name": "HEADLESS-1", "nodes": [
                    {"type": "workspace", "nodes": children, "floating_nodes": []}]}]}
        session = (target, "wayland-1")
        for hidden in (True, False):
            queries = []
            replies = [[], [], [{"success": True}], virtual, tree([{"type":"con"}] if hidden else [])]
            if not hidden:
                replies.extend([virtual, tree([])])
            def ipc(sock, query):
                self.assertEqual(sock, target)
                queries.append(query)
                return replies.pop(0)
            with patch.dict(self.module, ipc=ipc, no_clients=Mock(return_value=True)), patch("time.sleep"):
                if hidden:
                    with self.assertRaisesRegex(RuntimeError, "preserv"):
                        self.module["prepare_display"](lambda: session)
                    self.launch.assert_not_called()
                else:
                    self.module["prepare_display"](Mock(side_effect=[session, session, session, None]))
                    self.assertEqual(self.launch.call_args.args[0], ["swaymsg", "-s", target, "exit"])
            self.assertEqual(queries[:4], ["get_outputs","get_outputs","create_output","get_outputs"])
        self.assertTrue(self.module["visible_x11"](active))
        for bad in (virtual, [], [{"name":"X11-1","active":False}]):
            self.assertFalse(self.module["visible_x11"](bad))

    def test_retry_requires_our_own_temporary_output_and_an_empty_session(self):
        session = (self.socket_path(), "wayland-1")
        output = [{"name": "HEADLESS-1", "id": 7, "active": True}]
        workspace = {"type": "workspace", "nodes": [], "floating_nodes": [{"type": "floating_con"}]}
        tree = {"type": "root", "nodes": [{"type": "output", "name": "HEADLESS-1", "nodes": [workspace]}]}
        with patch.dict(self.module, ipc=Mock(side_effect=[[], [], [{"success": True}], output, tree])), patch("time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "preserv"):
                self.module["prepare_display"](lambda: session)
        workspace["floating_nodes"].clear()
        with patch.dict(self.module, ipc=Mock(return_value=[dict(output[0], id=9)])):
            with self.assertRaisesRegex(RuntimeError, "preserv"):
                self.module["prepare_display"](lambda: session)
        for empty in [False, True]:
            replies = Mock(side_effect=[output, output, tree, output, tree])
            with patch.dict(self.module, ipc=replies, no_clients=Mock(return_value=empty)), patch("time.sleep"):
                if not empty:
                    with self.assertRaises(RuntimeError):
                        self.module["prepare_display"](lambda: session)
                    self.launch.assert_not_called()
                else:
                    self.module["prepare_display"](Mock(side_effect=[session,session,session,None]))
                    self.assertEqual(self.launch.call_args.args[0], ["swaymsg", "-s", session[0], "exit"])
                self.assertNotIn("create_output", [call.args[1] for call in replies.call_args_list])

    def test_require_an_explicit_empty_criteria_reply(self):
        for code, data, expected in ((2, [{"success":False, "parse_error":False, "error":"No matching node."}], True),
                                     (0, [{"success":True}], False), (2, [{"error":"Unrecognized command"}], False)):
            self.launch.return_value = subprocess.CompletedProcess([], code, stdout=json.dumps(data))
            self.assertEqual(self.module["no_clients"]("example"), expected)

    def test_recovery_preserves_healthy_and_ambiguous_sessions(self):
        current = (self.socket_path(), "wayland-1")
        active = [{"name": "X11-1", "active": True}]
        with patch("time.sleep"):
            for replies in ([active], [[], active], [[], [], [{"success": True}], active]):
                with patch.dict(self.module, ipc=Mock(side_effect=replies)):
                    self.module["prepare_display"](lambda: current)
            with patch.dict(self.module, ipc=Mock(return_value=[])):
                with self.assertRaises(RuntimeError):
                    self.module["prepare_display"](Mock(side_effect=[current, ("other", "wayland-2")]))
            with patch.dict(self.module, ipc=Mock(return_value=[{"name":"HEADLESS-1", "active":True}])):
                with self.assertRaises(RuntimeError):
                    self.module["prepare_display"](lambda: current)
        self.launch.assert_not_called()

    def test_read_only_legacy_recovery_redirects_only_restore_and_keeps_timeout(self):
        self.engine.write_text("old")
        self.sway.write_text("edited")
        self.socket_path()
        target = self.socket_path(2)
        (self.state / "background.png").write_bytes(b"image")
        self.recovery.write_text('''import subprocess
def recover(env, deadline): pass
def main():
    subprocess.run(["swaymsg", "reload"], check=True)
    subprocess.run(["/usr/local/bin/omarchy-theme-engine.py", "restore"],
                   env={"SWAYSOCK": TARGET}, check=True, timeout=7)
    return 0
'''.replace("TARGET", repr(target)))
        before = self.recovery.read_bytes()
        self.module["LEGACY_RECOVERY"] = self.module["digest"](self.recovery)
        with patch.object(sys, "path", sys.path.copy()), self.assertRaises(SystemExit) as result:
            self.main("production", "recover")
        self.assertEqual(result.exception.code, 0)
        self.assertEqual(self.launch.call_args_list[0].args[0], ["swaymsg", "reload"])
        self.launch.assert_called_with([sys.executable, "-B", str(self.script), "production", "theme"],
                                       env={"SWAYSOCK": target}, check=True, timeout=7)
        with patch.dict(os.environ, self.launch.call_args.kwargs["env"]):
            self.main("production", "theme")
        self.assertEqual(self.launch.call_args.args[0][:3], ["swaymsg", "-s", target])
        self.assertEqual(self.spawn.call_args.kwargs["env"]["SWAYSOCK"], target)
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
        self.recovery.write_text("# Future native recovery")
        with self.assertRaises(SystemExit):
            self.main("production", "recover")
        self.execl.assert_called_once_with(self.recovery, str(self.recovery))
