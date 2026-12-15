"""Production and side-by-side Android command bridges must not cross sessions."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "core/bin"


class BridgeIsolationTest(unittest.TestCase):
    def test_listener_and_recovery_agree_without_falling_back(self):
        for version, expected in [("", 18901), ("1.0.5", 18901),
                                  ("1.0.6.temporary.acceptance", 18902)]:
            with self.subTest(version=version), patch.dict(os.environ, OMARCHY_APK_VERSION_NAME=version), \
                    patch.object(sys, "path", [str(BIN), *sys.path]):
                bridge = runpy.run_path(str(BIN / "omarchy-deck-bridge.py"))
                recover = runpy.run_path(str(BIN / "omarchy-recover-x11"))
                with patch("threading.Thread"), patch("socket.socket") as server:
                    server.return_value.listen.side_effect = OSError("stop before accept")
                    with self.assertRaises(OSError):
                        bridge["cmd_server"]()
                    server.return_value.bind.assert_called_once_with(("127.0.0.1", expected))
                with patch("socket.create_connection", side_effect=OSError()) as connect:
                    self.assertFalse(recover["deck_listening"]())
                    connect.assert_called_once_with(("127.0.0.1", expected), timeout=0.2)

    def test_android_overlay_routes_all_writes_by_application_id(self):
        android = ROOT / "apps/android/app"
        gradle = (android / "build.gradle.kts").read_text()
        self.assertIn('applicationIdSuffix = ".acceptance"', gradle)
        self.assertIn('versionNameSuffix = ".acceptance"', gradle)
        overlay = (android / "src/main/java/com/fct/tc4/ui/misc/OmarchyX11Overlay.kt").read_text()
        writes = overlay.split("private fun writeBridgeLine", 1)[1].split("private fun sendJson", 1)[0]
        self.assertIn('if (activity.packageName.endsWith(".acceptance")) 18902 else 18901', writes)
        self.assertIn('InetSocketAddress("127.0.0.1", port)', writes)

    def test_fresh_bridge_process_keeps_component_tree_immutable(self):
        # A cached module in the test process can otherwise mask an unexpected .pyc.
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("omarchy-deck-bridge.py", "omarchy_session.py"):
                shutil.copyfile(BIN / name, Path(tmp) / name)
            probe = """
import runpy, sys
from unittest.mock import patch
sys.path.insert(0, '.')
bridge = runpy.run_path("omarchy-deck-bridge.py")
with patch("threading.Thread"), patch("socket.socket") as server:
    server.return_value.listen.side_effect = OSError()
    try:
        bridge["cmd_server"]()
    except OSError:
        pass
    server.return_value.bind.assert_called_once()
"""
            subprocess.run([sys.executable, "-I", "-c", probe], cwd=tmp, check=True, timeout=10)
            self.assertFalse((Path(tmp) / "__pycache__").exists())
