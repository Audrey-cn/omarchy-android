"""Check the files produced by the PRoot recipe and actually packaged by Gradle."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "scripts/check-native-alignment.py"


def elf(bits=64, align=16384, address=0):
    # Minimal little-endian PIE with one PT_LOAD.
    machine, width, ph = (183, 'Q', 'II6Q') if bits == 64 else (40, 'I', '8I')
    header = '<16sHHI' + width * 3 + 'I6H'
    size, entry = struct.calcsize(header), struct.calcsize('<' + ph)
    ident = b'\x7fELF' + bytes([2 if bits == 64 else 1, 1, 1])
    data = struct.pack(header, ident, 3, machine, 1, 0, size, 0, 0, size, entry, 1, 0, 0, 0)
    load = (1, 5, 0, address, 0, 1, 1, align) if bits == 64 else (1, 0, address, 0, 1, 1, 5, align)
    return data + struct.pack('<' + ph, *load)


class AndroidNativeAlignment(unittest.TestCase):
    def test_experiment_can_rebuild_pinned_runtime_without_publishing(self):
        yml = (ROOT / '.github/workflows/experimental-proot-readonly.yml').read_text()
        self.assertIn('  workflow_dispatch:', yml)
        self.assertIn('contents: read', yml)
        self.assertIn('scripts/check-native-alignment.py', yml)
        self.assertNotIn('gh release', yml)

    def test_inspect_apk_with_both_arm_classes_and_surface_all_faults(self):
        with tempfile.TemporaryDirectory() as work:
            apk = Path(work) / 'sample.apk'
            for bad, expected in [({}, 0), ({'bad-page': elf(64, 4096), 'bad-offset': elf(32, address=4096),
                                            'empty': b'', 'truncated': elf()[:-1]}, 1)]:
                with zipfile.ZipFile(apk, 'w') as archive:
                    for name, data in dict({'native': elf(), 'loader': elf(32)}, **bad).items():
                        archive.writestr('lib/arm64-v8a/lib' + name + '.so', data)
                result = subprocess.run([sys.executable, str(CHECK), str(apk)], capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stderr)
                for name in bad:
                    self.assertIn('lib' + name + '.so', result.stdout + result.stderr)

    def test_empty_apk_fails(self):
        with tempfile.TemporaryDirectory() as work:
            apk = Path(work) / 'empty.apk'
            with zipfile.ZipFile(apk, 'w'):
                pass
            self.assertEqual(subprocess.run([sys.executable, str(CHECK), str(apk)], capture_output=True).returncode, 1)

    def test_shipping_omarchy_runtime_is_aligned(self):
        paths = sorted((ROOT / 'apps/android/app/src/main/jniLibs/arm64-v8a').glob('libproot-omarchy-*.so'))
        self.assertEqual(len(paths), 3)
        result = subprocess.run([sys.executable, str(CHECK), *map(str, paths)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ci_audits_both_apks_and_pins_the_only_legacy_exception(self):
        workflow = (ROOT / '.github/workflows/build-android.yml').read_text()
        self.assertIn('scripts/check-native-alignment.py --allow-legacy-tiny', workflow)
        with tempfile.TemporaryDirectory() as work:
            apk = Path(work) / 'test.apk'
            legacy = ROOT / 'apps/android/app/src/main/jniLibs/arm64-v8a/libproot-loader32-aarch64-5.1.107-68.so'
            original = legacy.read_bytes()
            for data, name, allow, expected in [
                (original, legacy.name, False, 1),
                (original, legacy.name, True, 0),
                (original + b'!', legacy.name, True, 1),
                (original, 'another.so', True, 1),
            ]:
                with zipfile.ZipFile(apk, 'w') as archive:
                    archive.writestr('lib/arm64-v8a/' + name, data)
                args = [sys.executable, str(CHECK), str(apk)]
                if allow:
                    args.append('--allow-legacy-tiny')
                result = subprocess.run(args, capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stderr)
                if not expected:
                    self.assertIn('legacy', result.stderr.lower())
