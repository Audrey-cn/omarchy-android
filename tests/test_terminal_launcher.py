"""Exercise the guest launcher without requiring Mesa or a display on the host."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "core/bin/alacritty"


class TerminalLauncherTest(unittest.TestCase):
    def test_shipped_in_both_image_and_desktop_updates(self):
        manifest = json.loads((ROOT / "core/config/component-ownership.json").read_text())
        self.assertIn("core/bin/alacritty", manifest["commands"])
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["bash", str(ROOT / "scripts/stage-core.sh"), tmp], check=True)
            staged = Path(tmp) / "usr/local/bin/alacritty"
            self.assertTrue(os.access(staged, os.X_OK))
            self.assertEqual(staged.read_bytes(), LAUNCHER.read_bytes())

    def test_fallback_is_local_to_proot_and_preserves_arguments_and_exit_code(self):
        source = LAUNCHER.read_text()
        # Stand in for the distro binary. The real launch must bypass PATH to avoid recursion.
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "real"
            binary.write_text('#!/bin/sh\nprintf "%s\\n" "${GALLIUM_DRIVER-unset}" "$@"\nexit 17\n')
            binary.chmod(0o755)
            script = source.replace("/usr/bin/alacritty", str(binary))
            args = ["--title", "My terminal", "-e", "bash", "-c", "echo $HOME", ""]
            for env, driver in [
                ({}, "softpipe"),  # v1.0.5 boot command has no runtime marker
                ({"OMARCHY_RUNTIME_KIND": "proot"}, "softpipe"),
                ({"OMARCHY_RUNTIME_KIND": "proot-app"}, "softpipe"),
                ({"OMARCHY_RUNTIME_KIND": "chroot"}, "unset"),
                ({"GALLIUM_DRIVER": "llvmpipe"}, "llvmpipe"),
                ({"MESA_LOADER_DRIVER_OVERRIDE": "zink"}, "unset"),
            ]:
                with self.subTest(env=env):
                    result = subprocess.run(["/bin/sh", "-c", script, "alacritty", *args],
                                            env=env, text=True, capture_output=True, timeout=5)
                    self.assertEqual(result.returncode, 17, result.stderr)
                    self.assertEqual(result.stdout.splitlines(), [driver, *args])
