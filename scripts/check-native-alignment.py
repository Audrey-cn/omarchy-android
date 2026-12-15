#!/usr/bin/env python3
"""Check Android ARM ELF load segments in APKs or directly in build outputs."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import zipfile

PAGE = 16 * 1024
TINY_PATH = 'lib/arm64-v8a/libproot-loader32-aarch64-5.1.107-68.so'
TINY_SHA = '25f6bd90bc5a3d3088026289a0d3eaf3e502bd2b00e5cb74fadd9791132efa34'


def verify(data):
    if len(data) < 16 or data[:4] != b'\x7fELF' or data[5:7] != b'\x01\x01':
        raise ValueError("expected a little-endian ELF file")
    if data[4] == 2:
        machine, header, segment = 183, '<16sHHI3QI6H', '<II6Q'
    elif data[4] == 1:
        machine, header, segment = 40, '<16sHHI3II6H', '<8I'
    else:
        raise ValueError("invalid ELF class")
    fields = struct.unpack_from(header, data)
    offset, stride, count = fields[5], fields[9], fields[10]
    if fields[2] != machine:
        raise ValueError("unexpected ARM machine type")
    if (offset < struct.calcsize(header) or stride != struct.calcsize(segment)
            or offset + stride * count > len(data)):
        raise ValueError("invalid program header table")
    loads = 0
    for index in range(count):
        ph = struct.unpack_from(segment, data, offset + stride * index)
        if ph[0] != 1:  # PT_LOAD
            continue
        loads += 1
        position, address = ph[2:4] if machine == 183 else ph[1:3]
        alignment = ph[-1]
        if alignment < PAGE or alignment & (alignment - 1) or (address - position) % PAGE:
            raise ValueError(f"PT_LOAD[{index}] align={alignment} offset={position} vaddr={address}")
    if not loads:
        raise ValueError("no PT_LOAD segments")


def inputs(path):
    if path.suffix.lower() != '.apk':
        yield path.name, path.read_bytes()
        return
    with zipfile.ZipFile(path) as apk:
        for entry in apk.infolist():
            if entry.filename.startswith('lib/arm64-v8a/') and entry.filename.endswith('.so'):
                yield entry.filename, apk.read(entry)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument('--allow-legacy-tiny', action='store_true',
                        help='warn on the exact legacy Tiny ARM32 loader in the APK')
    args = parser.parse_args()
    failures = 0
    for path in args.files:
        count = 0
        try:
            for name, binary in inputs(path):
                count += 1
                try:
                    verify(binary)
                except (ValueError, struct.error) as error:
                    if (args.allow_legacy_tiny and name == TINY_PATH
                            and hashlib.sha256(binary).hexdigest() == TINY_SHA):
                        print(f"Warning: {path.name} legacy Tiny ARM32 loader remains 4 KiB aligned",
                              file=sys.stderr)
                        continue
                    failures += 1
                    print(f"{path.name}: {name}: {error}", file=sys.stderr)
            if not count:
                raise ValueError("no native ARM libraries in APK")
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            failures += 1
            print(f"{path.name}: {error}", file=sys.stderr)
        print(f"{path.name}: checked {count} ELF files for 16 KiB PT_LOAD alignment")
    return int(failures != 0)


if __name__ == "__main__":
    sys.exit(main())
