"""Read-only comparison of pinned Omarchy Android artifacts. Runs no guest code."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile

try:
    from compression import zstd
except ImportError:
    import zstandard as zstd

ROOT = 'usr/lib/omarchy-android/desktop/'
THEME = 'root/.local/share/omarchy/themes/tokyo-night/'
CACHED_BG = 'root/.local/state/omarchy/current/background.png'
PKG = 'omarchy-android-desktop'
LAUNCHER = 'omarchy-pocket-server'
SOURCE = '6c8d51b24f4c657328692d0fad7cb21090bf23a3'
IMAGE_SHA = '9702d76bfb57b78978be256015e8416c4ee4db63df543323c6074733cf77b29c'
DEB_SHA = 'a72af711681ed391b7aed6f29c56658fe8bd8b5c3288ecbf24336c0ddd87af94'
UPDATE_SOURCE = '9389d742b0d7e828b064c0b9ec90764cc282198b'
UPDATE_SHA = '904731d526f2e49e1746ddc09e6345f13eebab83c764d10e9a1630948f4c77ab'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_digest(path, expected):
    h = hashlib.sha256()
    with path.open('rb') as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b''):
            h.update(chunk)
    require(h.hexdigest() == expected, 'SHA-256 mismatch for ' + path.name)


def read_deb(path):
    # The pinned Debian archive has short ar member names.
    with path.open('rb') as f:
        require(f.read(8) == b'!<arch>\n', 'Bad ar signature')
        while header := f.read(60):
            require(len(header) == 60 and header[58:] == b'`\n', 'Bad ar header')
            size = int(header[48:58])
            if header[:16].strip().rstrip(b'/') == b'data.tar.gz':
                return io.BytesIO(f.read(size))
            f.seek(size + size % 2, 1)
    raise ValueError('Missing Debian payload')


def inspect(stream, mode, expected_version, source=SOURCE):
    hashes = {}
    wallpaper = {'preview': False, 'background_entries': 0, 'cached_png': False}
    manifest = status = target = None
    with tarfile.open(fileobj=stream, mode=mode) as archive:
        for entry in archive:
            path = entry.name.removeprefix('./')
            if path == THEME + 'preview.png' and entry.isfile():
                wallpaper['preview'] = True
            if path.startswith(THEME + 'backgrounds/') and not entry.isdir():
                wallpaper['background_entries'] += 1
            if path == CACHED_BG:
                wallpaper['cached_png'] = True
            if path == 'usr/local/bin/' + LAUNCHER and entry.issym():
                target = entry.linkname
            if not entry.isfile():
                continue
            if path == 'var/lib/dpkg/status':
                status = archive.extractfile(entry).read().decode()
            elif path.startswith(ROOT):
                name = path[len(ROOT):]
                raw = archive.extractfile(entry).read()
                if name == 'manifest.json':
                    manifest = json.loads(raw)
                else:
                    require(name not in hashes, 'Duplicate file ' + name)
                    hashes[name] = hashlib.sha256(raw).hexdigest()
    require(manifest and manifest['package'] == PKG, 'Wrong desktop package')
    require(manifest['version'] == expected_version, 'Unexpected desktop version')
    require(manifest['source_commit'] == source, 'Unexpected source commit')
    require(manifest['files'] == hashes, 'Desktop files differ from manifest')
    if status is not None:
        stanza = next(s for s in status.split('\n\n') if s.startswith('Package: ' + PKG + '\n'))
        require('Status: install ok installed' in stanza.splitlines(), 'Desktop unavailable')
        require('Version: ' + expected_version in stanza.splitlines(), 'dpkg version mismatch')
    return hashes, status is not None, target, wallpaper


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rootfs', type=Path)
    parser.add_argument('deb', type=Path)
    parser.add_argument('--update', type=Path, help='Optional 1.0.30 DEB to compare with 1.0.28')
    args = parser.parse_args()
    check_digest(args.rootfs, IMAGE_SHA)
    check_digest(args.deb, DEB_SHA)
    if args.update:
        check_digest(args.update, UPDATE_SHA)
    with zstd.open(args.rootfs, 'rb') as stream:
        image, dpkg, target, wallpaper = inspect(stream, 'r|', '1.0.0')
    require(dpkg, 'No dpkg status')
    require(target == '/' + ROOT + 'bin/' + LAUNCHER, 'Unexpected launcher link')
    separate, _, _, _ = inspect(read_deb(args.deb), 'r:gz', '1.0.28')
    require(image == separate, 'The two sets of desktop files differ')
    result = dict(image_package='1.0.0', release_package='1.0.28',
                  source_commit=SOURCE, matched_files=len(image),
                  launcher_link=target, launcher_sha256=image['bin/' + LAUNCHER])
    result['image_tokyo_night'] = wallpaper
    if args.update:
        update, _, _, _ = inspect(read_deb(args.update), 'r:gz', '1.0.30', UPDATE_SOURCE)
        result['update_comparison'] = {
            'package': '1.0.30',
            'source_commit': UPDATE_SOURCE,
            'matched_files': sum(update[k] == image[k] for k in image.keys() & update.keys()),
            'added': sorted(update.keys() - image.keys()),
            'removed': sorted(image.keys() - update.keys()),
            'changed': sorted(k for k in image.keys() & update.keys() if image[k] != update[k]),
        }
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
