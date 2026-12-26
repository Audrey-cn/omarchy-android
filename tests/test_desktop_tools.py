"""Exercise desktop tools with local fixtures, never a live display, network, or clipboard."""

import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch


path = Path(__file__).resolve().parents[1] / "core/bin/omarchy-tools.py"
spec = importlib.util.spec_from_file_location("desktop_tools", path)
tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tools)


class ToolsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.launch = Mock()
        self.run = Mock()
        for context in (patch.object(tools, "HOME", self.home),
                        patch.object(tools.subprocess, "Popen", self.launch),
                        patch.object(tools.subprocess, "run", self.run)):
            context.start()
            self.addCleanup(context.stop)
        self.menu = dict(tr=lambda zh, en: en, wofi_pick=Mock(return_value=""),
                         wl_env=lambda: {"DISPLAY": ":0"}, execute_item_action=Mock())
        self.ui = tools.Tools(self.menu)

    def test_emoji_search_has_stable_defaults_and_no_unknown_results(self):
        first = tools.emoji_choices("")[:32]
        self.assertEqual(len({c for c, _ in first}), 32)
        self.assertEqual(tools.emoji_choices("赞")[0][0], "👍")
        self.assertEqual(tools.emoji_choices("🚀")[0][0], "🚀")
        self.assertEqual(tools.emoji_choices("not-a-real-emoji-name"), [])

    def test_routes_follow_dependencies_and_recording(self):
        with patch.object(tools.shutil, "which", return_value=None), \
             patch.object(Path, "is_char_device", return_value=False):
            choices = tools.routes(True)
            self.assertFalse(any(key.startswith("trigger.share.") for key in choices))
            self.assertNotIn(tools.RECORD + "webcam", choices)
            self.assertNotIn(tools.RECORD + "stop", choices)
            self.assertIn("OCR", choices["trigger.capture.text"])
            with patch.object(tools, "recording", return_value=True):
                self.assertEqual([k for k in tools.routes() if k.startswith(tools.RECORD)], [tools.RECORD + "stop"])
        self.assertFalse(tools.execute("trigger.unknown", self.menu))

    def test_android_never_probes_camera_and_a_blocked_lock_does_not_hide_the_menu(self):
        with patch.dict(os.environ, OMARCHY_RUNTIME_KIND="proot-app"), \
             patch.object(Path, "is_char_device", side_effect=PermissionError()) as camera, \
             patch.object(Path, "is_file", side_effect=PermissionError()):
            entries = tools.routes()
            self.assertIn("trigger.emoji", entries)
            self.assertNotIn(tools.RECORD + "webcam", entries)
            self.ui.record("webcam")
            camera.assert_not_called()
        self.run.assert_not_called()
        self.launch.assert_not_called()

    def test_denied_device_access_on_other_hosts_hides_only_webcam(self):
        with patch.dict(os.environ, OMARCHY_RUNTIME_KIND="chroot"), \
             patch.object(Path, "is_char_device", side_effect=PermissionError()) as camera:
            entries = tools.routes(english=True)
            camera.assert_called_once()
            self.assertNotIn(tools.RECORD + "webcam", entries)
            self.assertIn(tools.RECORD + "no-audio", entries)

    def test_cancel_has_no_capture_clipboard_network_or_external_effects(self):
        with patch.object(tools.shutil, "which", return_value="/usr/bin/localsend"):
            for key in ("trigger.capture.screenshot", "trigger.clipboard-history", "trigger.share.receive",
                        "trigger.share.clipboard", tools.RECORD + "no-audio", "trigger.tests.network-speedtest",
                        "trigger.tests.disk-speedtest"):
                self.assertTrue(tools.execute(key, self.menu))
        self.run.assert_not_called()
        self.launch.assert_not_called()
        self.assertEqual([p for p in self.home.rglob("*") if p.is_file()], [])

    def test_ocr_search_requires_confirmation(self):
        with patch.object(tools.shutil, "which", return_value=None):
            tools.execute("trigger.capture.text", self.menu)
            self.menu["execute_item_action"].assert_not_called()
            self.menu["wofi_pick"].return_value = "Search Ubuntu packages"
            tools.execute("trigger.capture.text", self.menu)
            self.menu["execute_item_action"].assert_called_once_with("install.package", {}, "Ubuntu")
        self.run.assert_not_called()

    def test_screenshot_unique_private_file_and_rejected_links(self):
        magic = b"\x89PNG\r\n\x1a\nfixture"
        self.menu["wofi_pick"].return_value = "Full screen · Save to Pictures"
        with patch.object(tools.time, "sleep"), patch.object(self.ui, "run", return_value=magic):
            self.ui.capture("screenshot")
            self.ui.capture("screenshot")
        shots = list((self.home / "Pictures/Omarchy").glob("*.png"))
        self.assertEqual(len(shots), 2)
        for shot in shots:
            self.assertEqual(shot.read_bytes(), magic)
            self.assertEqual(shot.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                tools.save_new(shot, b"replacement")
        (self.home / "Music").symlink_to(self.home / "Pictures")
        with self.assertRaises(ValueError):
            tools.output_file("Music", ".mp3")

    def test_pick_color_and_qr_never_copy_or_open_before_confirmation(self):
        png = b"\x89PNG\r\n\x1a\nfixture"
        with patch.object(tools.time, "sleep"), patch.object(self.ui, "run", side_effect=[
                b"0,0 1x1", png, b"\x12\xab\x30", b"1,2 20x10", png, b"pgm"]), \
             patch.object(tools.shutil, "which", return_value=None), \
             patch.object(tools, "decode_qr", return_value=b"private-value"):
            self.ui.capture("color")
            self.ui.capture("qr")
        self.assertEqual(self.menu["wofi_pick"].call_args_list[0].args[0], "#12AB30")
        self.assertNotIn("private-value", str(self.menu["wofi_pick"].call_args_list))
        self.run.assert_not_called()
        self.launch.assert_not_called()
        with self.assertRaises(ValueError):
            tools.decode_qr(b"P5\n2 3\n255\nabc")

    def test_clock_rollover_and_manual_reminders(self):
        now = dt.datetime(2026, 12, 27, 23, 55)
        self.assertEqual(tools.delay_seconds("0:03", now), 8 * 60)
        self.assertEqual(tools.delay_seconds("20m", now), 1200)
        for bad in ("", "0m", "32d", "24:00", "-1"):
            with self.assertRaises(ValueError):
                tools.delay_seconds(bad, now)
        with patch.object(tools, "prompt_text", side_effect=["5m", "提醒 $HOME; <private>"]):
            self.ui.reminder("set")
        record, data = tools.reminders()[0]
        self.assertEqual(data["text"], "提醒 $HOME; <private>")
        self.assertNotIn(data["text"], str(self.launch.call_args))
        self.ui.reminder("clear")
        self.assertTrue(record.exists())
        self.menu["wofi_pick"].return_value = "Clear"
        self.ui.reminder("clear")
        self.assertFalse(record.exists())

    def test_delivered_reminders_removed_only_on_success(self):
        name = "reminder-" + "a" * 24 + ".json"
        file = tools.private_dir(tools.STATE) / name
        tools.save_new(file, b'{"version": 1, "when": 1, "text": "check"}')
        with patch.object(tools, "notify", side_effect=OSError("session gone")):
            with self.assertRaises(OSError):
                tools.run_reminder(name)
        self.assertTrue(file.exists())
        with patch.object(tools, "notify") as notify:
            tools.run_reminder(name)
            notify.assert_called_once()
        self.assertFalse(file.exists())

    def test_history_requires_manual_action_and_retains_multiline_text(self):
        self.menu["wofi_pick"].side_effect = ["Save current text on this device", "Cancel"]
        self.ui.clipboard_history()
        self.run.assert_not_called()
        self.menu["wofi_pick"].side_effect = ["Save current text on this device", "Save text"]
        self.run.return_value.stdout = "中文\n测试\n".encode()
        self.ui.clipboard_history()
        history = self.home / tools.STATE / "clipboard.json"
        self.assertEqual(json.loads(history.read_text())["manual-v1"], ["中文\n测试\n"])
        self.assertEqual(history.stat().st_mode & 0o777, 0o600)
        history.write_text("unexpected")
        with self.assertRaises(ValueError):
            self.ui.clipboard_history()
        self.assertEqual(history.read_text(), "unexpected")

    def test_recording_scope_exact_inputs_and_no_overwrite(self):
        with patch.object(self.ui, "confirm", return_value=True), \
             patch.object(self.ui, "run", return_value=b"1 omarchy_out.monitor\n2 omarchy_mic\n"), \
             patch.object(self.ui, "record_until_stopped") as start:
            self.ui.record("no-audio")
            command = start.call_args.args[0]
            self.assertNotIn("pulse", command)
            self.assertIn(":0", command)
            self.assertIn("-n", command)
            self.ui.record("desktop-audio")
            self.assertNotIn("omarchy_mic", start.call_args.args[0])
            self.ui.record("microphone")
            self.assertIn("omarchy_mic", start.call_args.args[0])
            self.assertIn("-fs", start.call_args.args[0])
            self.ui.env["DISPLAY"] = "remote:1"
            self.ui.record("no-audio")
            self.assertEqual(start.call_count, 3)

    def test_recording_stop_only_requests_current_job(self):
        lockfile = tools.private_dir(tools.STATE) / "capture.lock"
        token = "f" * 24
        lockfile.write_text(token)
        self.ui.stop_recording()
        stop = lockfile.with_name("stop-" + token)
        self.assertFalse(stop.exists())
        with lockfile.open("rb") as owner:
            tools.fcntl.flock(owner, tools.fcntl.LOCK_EX)
            self.assertTrue(tools.recording())
            self.ui.stop_recording()
            self.assertTrue(stop.is_file())
        self.assertFalse(tools.recording())
        self.run.assert_not_called()
        self.launch.assert_not_called()

    def test_local_transcode_keeps_original_and_spaces_as_one_argument(self):
        source = self.home / "测试 file ; echo hello.mp4"
        source.write_bytes(b"original")

        def convert(*cmd, **kwargs):
            self.assertIn(str(source), cmd)
            self.assertIn("-n", cmd)
            self.assertIn("file,pipe", cmd)
            Path(cmd[-1]).write_bytes(b"converted")

        self.menu["wofi_pick"].return_value = "FLAC"
        with patch.object(tools, "select_file", return_value=source), \
             patch.object(tools, "notify"), patch.object(self.ui, "run", side_effect=convert):
            self.ui.transcode()
        self.assertEqual(source.read_bytes(), b"original")
        self.assertEqual(next(self.home.glob("Music/Omarchy/*.flac")).read_bytes(), b"converted")

    def test_speed_tests_only_run_after_explicit_selection(self):
        with patch.object(self.ui, "confirm", return_value=True), \
             patch.object(self.ui, "run", return_value=b"5000000 2.0") as command:
            self.ui.speed_test("network-speedtest")
            self.assertIn("--max-filesize", command.call_args.args)
            self.assertIn("20.00 Mbps", str(self.menu["wofi_pick"].call_args))
            self.ui.speed_test("disk-speedtest")
        self.assertFalse(any(p.is_file() for p in self.home.rglob("*")))
