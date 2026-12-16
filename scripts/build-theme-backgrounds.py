#!/usr/bin/env python3
"""Build core/config/theme-backgrounds.json from a flattened download directory.

Input files are named `<theme>__<file>` and come from omacom/omarchy-themes-backgrounds
at a pinned commit. The same names are uploaded as assets of the
`theme-backgrounds-v1` Release; the manifest pins size and SHA-256 for each.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "omacom/omarchy-themes-backgrounds"
NAME = re.compile(r"[a-z0-9-]+__[A-Za-z0-9._-]+\.(?:webp|png|jpg|jpeg)")


def build(directory, commit, expected=None):
    themes = {}
    for path in sorted(directory.iterdir()):
        if not NAME.fullmatch(path.name):
            raise ValueError("Unexpected file: " + path.name)
        theme, name = path.name.split("__", 1)
        data = path.read_bytes()
        if expected is not None and expected.get(theme + "/" + name) != len(data):
            raise ValueError("Size differs from upstream: " + path.name)
        themes.setdefault(theme, []).append(
            dict(name=name, asset=path.name, size=len(data), sha256=hashlib.sha256(data).hexdigest())
        )
    return dict(schema=1, source=dict(repo=UPSTREAM, commit=commit, license="MIT"), themes=themes)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--files", type=Path, help="JSON list of {path,size} from the upstream tree")
    parser.add_argument("--output", type=Path, default=ROOT / "core/config/theme-backgrounds.json")
    args = parser.parse_args()
    expected = None
    if args.files:
        expected = {row["path"]: row["size"] for row in json.loads(args.files.read_text())}
    manifest = build(args.directory, args.commit, expected)
    args.output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(sum(len(rows) for rows in manifest["themes"].values()), "files in", len(manifest["themes"]), "themes")


if __name__ == "__main__":
    main()
