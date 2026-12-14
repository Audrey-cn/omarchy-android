"""Exercise the backup CLI without any device or local account data."""
import os
from pathlib import Path
import stat
import subprocess
import tarfile
import tempfile
import time
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/backup-personal.sh"
FAKE_ADB = r'''#!/usr/bin/env python3
import os, pathlib, stat, subprocess, sys, time
root = pathlib.Path(os.environ["FIXTURE"])
(root / "args").write_text(repr(sys.argv))
if sys.argv[1:4] != ["-s", "fixture id", "exec-out"]:
    sys.exit(11)
assert stat.S_IMODE(os.fstat(1).st_mode) == 0o600
# Execute the real, static remote script with only the two root paths redirected.
command = sys.argv[4]
assert "/sdcard" not in command
command = command.replace("/data/omarchy-chroot/rootfs/root", str(root / "current"))
command = command.replace("/data/ubuntu/root", str(root / "legacy"))
mode = os.environ.get("MODE")
if mode == "hang":
    (root / "running").touch()
    time.sleep(15)
data = subprocess.run(["sh", "-c", command], stdout=subprocess.PIPE).stdout
if mode == "damage":
    data = data[:10] + b"bad" + data[13:]
if mode == "mismatch":
    data = data[:-1] + b" .hermes/config.yaml\n"
if mode == "crc":
    i = data.rfind(b"\nOMARCHY_BACKUP_OK") - 8
    data = data[:i] + bytes([data[i] ^ 1]) + data[i+1:]
if mode == "truncate":
    data = data[:30]
sys.stdout.buffer.write(data)
sys.exit(19 if mode == "failure" else 0)
'''


class BackupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "out"
        self.output.mkdir()
        self.env = dict(os.environ, COPYFILE_DISABLE="1", FIXTURE=str(self.root), PATH=f"{self.root}:{os.environ['PATH']}")
        for name, script in {
            "adb": FAKE_ADB,
            "su": '#!/bin/sh\nexec sh "$@"\n',
        }.items():
            target = self.root / name
            target.write_text(script)
            target.chmod(0o700)
        self.config = self.root / "current/.claude/settings.json"
        self.config.parent.mkdir(parents=True)
        self.config.write_text("fixture")
        self.cmd = ["bash", str(SCRIPT), "fixture id"]

    def run_backup(self, mode="ok"):
        return subprocess.run(self.cmd, cwd=self.output, env=dict(self.env, MODE=mode),
                              text=True, capture_output=True, timeout=6)

    def test_success_streams_private_archive_and_supports_legacy_root(self):
        for source in ("current", "legacy"):
            with self.subTest(source=source):
                if source == "legacy":
                    (self.root / "current").rename(self.root / "legacy")
                result = self.run_backup()
                self.assertEqual(result.returncode, 0, result.stderr)
                [archive] = self.output.iterdir()
                self.assertTrue(archive.name.endswith(".tar.gz"))
                self.assertEqual(stat.S_IMODE(archive.stat().st_mode), 0o600)
                with tarfile.open(archive, "r:gz") as tar:
                    self.assertEqual(tar.getnames(), [".claude/settings.json"])
                    self.assertEqual(tar.extractfile(tar.getmembers()[0]).read(), b"fixture")
                archive.unlink()

    def test_transport_corruption_and_incomplete_archive_do_not_publish(self):
        for mode in ("failure", "truncate", "damage", "crc", "mismatch"):
            with self.subTest(mode=mode):
                result = self.run_backup(mode)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(list(self.output.iterdir()), [])

    def test_collision_preserves_previous_archive(self):
        date = self.root / "date"
        date.write_text("#!/bin/sh\necho fixed\n")
        date.chmod(0o700)
        existing = self.output / "omarchy-personal-backup-fixed.tar.gz"
        existing.write_bytes(b"previous")
        self.assertNotEqual(self.run_backup().returncode, 0)
        self.assertEqual(list(self.output.iterdir()), [existing])
        self.assertEqual(existing.read_bytes(), b"previous")

    def test_no_matching_configs_is_not_success(self):
        self.config.unlink()
        self.assertNotEqual(self.run_backup().returncode, 0)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_remote_failure_with_successful_adb_does_not_publish(self):
        # adb exec-out can report success even when remote tar failed.
        tar = self.root / "tar"
        tar.write_text('#!/bin/sh\n/usr/bin/tar "$@"\nexit 7\n')
        tar.chmod(0o700)
        self.assertNotEqual(self.run_backup().returncode, 0)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_interrupt_removes_inflight_file(self):
        with subprocess.Popen(self.cmd, cwd=self.output, env=dict(self.env, MODE="hang"),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
            try:
                for _ in range(100):
                    if (self.root / "running").exists() or proc.poll() is not None:
                        break
                    time.sleep(0.02)
                self.assertTrue((self.root / "running").exists())
                proc.terminate()
                self.assertNotEqual(proc.wait(timeout=3), 0)
                self.assertEqual(list(self.output.iterdir()), [])
            finally:
                if proc.poll() is None:
                    proc.kill()
