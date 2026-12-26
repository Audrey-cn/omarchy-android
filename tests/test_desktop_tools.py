"""Exercise desktop tools with local fixtures, never a live display, network, or clipboard."""

import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import socket
import struct
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
import zipfile


path = Path(__file__).resolve().parents[1] / "core/bin/omarchy-tools.py"
spec = importlib.util.spec_from_file_location("desktop_tools", path)
tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tools)


class ToolsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.launch = Mock()
        self.run = Mock()
        for context in (patch.object(tools, "HOME", self.home),
                        patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.home), WAYLAND_DISPLAY="wayland-1"),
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

    def test_android_staging_and_feedback_are_conditional(self):
        with patch.dict(os.environ, OMARCHY_RUNTIME_KIND="proot-app"), \
             patch.object(tools, "HOME", Path("/root")), patch.object(tools, "recording", return_value=False), \
             patch.object(tools.shutil, "which", side_effect=lambda name: name if name == "thunar" else None), \
             patch.object(tools, "qr_available", return_value=True) as qr, \
             patch.object(tools, "wayland_socket", return_value=Mock()), \
             patch.object(tools, "idle_supported", return_value=True) as idle, \
             patch.object(tools, "request", return_value=None) as req:
            entries = tools.routes()
            self.assertEqual(sum(key.startswith("trigger.share.") for key in entries), 4)
            self.assertIn("手动粘贴", entries["trigger.share.clipboard"])
            self.assertIn("中转", entries["trigger.share.file"])
            self.assertIn("trigger.toggle.screensaver-on", entries)
            self.assertIn("trigger.toggle.crash-capture-on", entries)
            self.assertFalse(any(k.startswith("trigger.hardware.") for k in entries))
            self.assertNotIn("trigger.toggle.screensaver-off", entries)
            idle.return_value = qr.return_value = False
            entries = tools.routes(True)
            self.assertNotIn("trigger.toggle.screensaver-on", entries)
            self.assertNotIn("trigger.share.clipboard", entries)
            req.return_value = b"1 2 3"
            entries = tools.routes(True)
            self.assertIn("trigger.toggle.screensaver-off", entries)
            self.assertIn("trigger.toggle.crash-capture-off", entries)
            self.assertNotIn("trigger.toggle.crash-capture-on", entries)
        self.run.assert_not_called()
        self.launch.assert_not_called()

    def test_cancel_manual_sharing_and_counters_never_reads_clipboard_or_stages(self):
        with patch.object(tools, "select_file", return_value=self.home / "sample"), \
             patch.object(tools, "prompt_text", return_value=""), \
             patch.object(tools, "qr_matrix") as matrix, patch.object(tools, "stage_item") as stage:
            for choice in ("file", "folder", "clipboard", "receive"):
                tools.transfer(self.ui, choice)
            tools.monitor_toggle(self.ui, "crash-capture", "on")
            matrix.assert_not_called()
            stage.assert_not_called()
        self.assertEqual(list(self.home.iterdir()), [])
        self.run.assert_not_called()
        self.launch.assert_not_called()

    def test_stage_private_visible_files_only_and_preserve_originals(self):
        folder = self.home / "临时"
        folder.mkdir()
        source = folder / "测试.md"
        source.write_text("内容")
        hidden = folder / ".hidden"
        hidden.write_text("skip me")
        linked = folder / "link"
        linked.symlink_to(hidden)
        (folder / "cycle").symlink_to(folder)
        first = tools.stage_item(source, False)
        second = tools.stage_item(source, False)
        self.assertNotEqual(first, second)
        self.assertEqual(first.parent, self.home / "Public/Omarchy")
        for item in (first, second, source):
            self.assertEqual(item.read_text(), "内容")
        self.assertEqual(first.stat().st_mode & 0o777, 0o600)
        with zipfile.ZipFile(tools.stage_item(folder, True)) as archive:
            self.assertEqual(archive.namelist(), ["测试.md"])
            self.assertEqual(archive.read("测试.md").decode(), "内容")
        for forbidden in (hidden, linked, self.home, first, first.parent, first.parent.parent):
            with self.assertRaises(ValueError):
                tools.stage_item(forbidden, forbidden.is_dir())
        empty = self.home / "empty"
        empty.mkdir()
        with self.assertRaises(ValueError):
            tools.stage_item(empty, True)
        self.assertFalse((first.parent / "empty.zip").exists())

    def test_staging_rejects_linked_destinations_and_source_aliases(self):
        item = self.home / "visible.txt"
        item.write_text("source")
        other = self.home / "other"
        other.mkdir()
        target = self.home / "Public"
        target.symlink_to(other)
        with self.assertRaises(ValueError):
            tools.stage_item(item, False)
        self.assertEqual(list(other.iterdir()), [])
        target.unlink()
        os.link(item, other / "alias")
        with self.assertRaises(ValueError):
            tools.stage_item(item, False)
        self.assertEqual(list((target / "Omarchy").iterdir()), [])

    def test_qr_renderer_uses_supplied_utf8_adds_quiet_zone_and_frees_image(self):
        samples = (tools.ct.c_ubyte * 4)(1, 0, 0, 129)
        lib = Mock()
        def encode(*args):
            code = lib.QRcode_encodeData.restype._type_
            return tools.ct.pointer(code(1, 2, samples))
        lib.QRcode_encodeData.side_effect = encode
        data = "演示".encode()
        with patch.object(tools.ct, "CDLL", return_value=lib):
            width, pixels = tools.qr_matrix(data)
        lib.QRcode_encodeData.assert_called_once_with(len(data), data, 0, 1)
        lib.QRcode_free.assert_called_once()
        self.assertEqual(width, 10)
        self.assertEqual(pixels[:width*4*3], b"\xff" * (width*4*3))
        self.assertEqual(pixels[(width*4+4)*3:(width*4+6)*3], b"\0\0\0\xff\xff\xff")
        self.assertEqual(pixels[(width*5+5)*3:(width*5+6)*3], b"\0\0\0")
        self.run.assert_not_called()

    def test_counter_forgets_session_and_never_sends_messages(self):
        with patch.object(tools, "request") as req:
            tools.note_error(ValueError("a secret"))
            req.assert_called_once_with("crash-capture", b"V")
        with tempfile.TemporaryDirectory(dir="/tmp") as runtime, \
             patch.dict(os.environ, XDG_RUNTIME_DIR=runtime), \
             socket.socket(socket.AF_UNIX) as display:
            display.bind(str(Path(runtime) / "wayland-1"))
            display.listen(1)
            display.settimeout(2)
            for restart in (False, True):
                monitor = threading.Thread(target=tools.monitor, args=("crash-capture",), daemon=True)
                monitor.start()
                peer, _ = display.accept()
                with peer:
                    for _ in range(100):
                        if tools.request("crash-capture", b"?") is not None:
                            break
                        time.sleep(.01)
                    self.assertEqual(tools.request("crash-capture", b"?"), b"0 0 0")
                    tools.note_error(tools.subprocess.SubprocessError("omit"))
                    tools.note_error(OSError("omit"))
                    tools.note_error(ValueError("omit"))
                    self.assertEqual(tools.request("crash-capture", b"?"), b"1 1 1")
                    if restart:
                        self.assertEqual(tools.request("crash-capture", b"-"), b"1 1 1")
                monitor.join(2)
                self.assertFalse(monitor.is_alive())
                self.assertIsNone(tools.request("crash-capture", b"?"))
            self.assertTrue(all(not p.stat().st_size for p in Path(runtime).iterdir() if p.is_file()))
        self.assertFalse((self.home / tools.STATE).exists())

    def test_wayland_idle_subscribes_only_to_seat_idle_and_uses_five_minutes(self):
        def advertised(ident, name):
            payload = struct.pack("=II", ident, len(name) + 1) + name.ljust((len(name) + 4) & ~3, b"\0")
            return tools.wire(2, 0, payload + struct.pack("=I", 1))

        a, b = socket.socketpair()
        with a, b:
            a.settimeout(1)
            b.settimeout(1)
            sync = tools.wire(3, 0, bytes(4))
            b.sendall(advertised(21, b"wl_seat") + advertised(22, b"ext_idle_notifier_v1")
                      + sync + tools.wire(7, 0, bytes(4)))
            tools.subscribe_idle(a)
            cmds = []
            for _ in range(6):
                obj, opcode, size = struct.unpack("=IHH", b.recv(8, socket.MSG_WAITALL))
                cmds.append((obj, opcode, b.recv(size - 8, socket.MSG_WAITALL)))
            self.assertEqual([i[:2] for i in cmds], [(1, 1), (1, 0), (2, 0), (2, 0), (5, 1), (1, 0)])
            self.assertEqual(cmds[4][2], struct.pack("=III", 6, 300000, 4))
            b.sendall(sync)
            with self.assertRaises(OSError):
                tools.subscribe_idle(a)

    def test_automatic_saver_persists_only_after_start_and_resumes(self):
        with patch.object(tools, "start_monitor", return_value=False) as start, \
             patch.object(tools, "request") as req:
            with self.assertRaises(RuntimeError):
                tools.monitor_toggle(self.ui, "screensaver", "on")
            self.assertFalse(tools.auto_saver_enabled())
            start.return_value = True
            tools.monitor_toggle(self.ui, "screensaver", "on")
            self.assertTrue(tools.auto_saver_enabled())
            start.reset_mock()
            tools.resume(self.ui.env)
            start.assert_called_once_with("screensaver", self.ui.env)
            tools.monitor_toggle(self.ui, "screensaver", "off")
            self.assertFalse(tools.auto_saver_enabled())
            req.assert_called_once_with("screensaver", b"-")

    def test_idle_event_starts_only_own_saver_and_resume_stops_it(self):
        started, stopped = threading.Event(), threading.Event()
        child = Mock()
        child.poll.side_effect = lambda: 0 if stopped.is_set() else None
        child.terminate.side_effect = stopped.set
        self.launch.side_effect = lambda *args: started.set() or child
        with tempfile.TemporaryDirectory(dir="/tmp") as runtime, \
             patch.dict(os.environ, XDG_RUNTIME_DIR=runtime), \
             patch.object(tools, "subscribe_idle"), socket.socket(socket.AF_UNIX) as display:
            display.bind(str(Path(runtime) / "wayland-1"))
            display.listen(1)
            display.settimeout(2)
            monitor = threading.Thread(target=tools.monitor, args=("screensaver",), daemon=True)
            monitor.start()
            peer, _ = display.accept()
            with peer:
                peer.sendall(tools.wire(6, 0, b""))
                self.assertTrue(started.wait(2))
                self.assertEqual(self.launch.call_args.args[0][-1], "saver")
                peer.sendall(tools.wire(6, 1, b""))
                self.assertTrue(stopped.wait(2))
                self.assertEqual(tools.request("screensaver", b"-"), b"0 0 0")
            monitor.join(2)
            self.assertFalse(monitor.is_alive())
            child.terminate.assert_called_once()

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

    def test_reminder_uses_desktop_zone_and_preserves_the_requested_minute(self):
        self.ui.env["TZ"] = "Asia/Shanghai"
        now = dt.datetime(2026, 12, 27, 5, 20, 30, 650000, tzinfo=dt.timezone.utc)
        expected = dt.datetime(2026, 12, 27, 10, 30, tzinfo=dt.timezone.utc)
        with patch.object(tools.time, "time", return_value=now.timestamp()), \
                patch.object(tools, "prompt_text", side_effect=["18:30", "check"]):
            self.ui.reminder("set")
        self.assertEqual(tools.reminders()[0][1]["when"], int(expected.timestamp()))
        self.assertIn("12-27 18:30", self.menu["wofi_pick"].call_args.args[1][0])
        self.ui.env["TZ"] = "UTC"
        self.ui.reminder("show")
        self.assertEqual(self.menu["wofi_pick"].call_args.args[1], ["12-27 10:30  check"])
        self.assertEqual(tools.reminders()[0][1]["when"], int(expected.timestamp()))

    def test_reminder_rollover_fractional_second_and_elapsed_duration(self):
        zone = tools.reminder_zone({"TZ": "Asia/Shanghai"})
        now = dt.datetime(2026, 12, 27, 23, 59, 59, 999999, tzinfo=zone)
        self.assertEqual(tools.delay_seconds("0:00", now), 1)
        self.assertEqual(tools.delay_seconds("5m", now), 300)
        self.assertIsNone(tools.reminder_zone({}))
        self.assertIsNone(tools.reminder_zone({"TZ": "/unrecognized"}))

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
