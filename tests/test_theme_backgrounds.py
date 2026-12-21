"""On-demand theme wallpaper download: manifest integrity, verified routes and engine hooks."""
import hashlib
import importlib.machinery
import importlib.util
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "core/config/theme-backgrounds.json"


def load_fetcher():
    path = ROOT / "core/bin/omarchy-theme-backgrounds"
    loader = importlib.machinery.SourceFileLoader("theme_backgrounds_tool", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class ManifestTests(unittest.TestCase):
    def test_manifest_pins_every_wallpaper_with_safe_names(self):
        manifest = json.loads(MANIFEST.read_text())
        self.assertEqual(manifest["source"]["license"], "MIT")
        self.assertIn("tokyo-night", manifest["themes"])
        for theme, rows in manifest["themes"].items():
            for row in rows:
                self.assertEqual(row["asset"], f"{theme}__{row['name']}")
                self.assertRegex(row["sha256"], "^[0-9a-f]{64}$")
                self.assertGreater(row["size"], 0)
                self.assertNotIn("/", row["name"])

    def test_bundled_default_matches_the_manifest(self):
        bundled = (ROOT / "core/config/backgrounds/tokyo-night/0-liftoff.webp").read_bytes()
        row = json.loads(MANIFEST.read_text())["themes"]["tokyo-night"][0]
        self.assertEqual(row["name"], "0-liftoff.webp")
        self.assertEqual(hashlib.sha256(bundled).hexdigest(), row["sha256"])
        self.assertEqual(len(bundled), row["size"])

    def test_fetcher_is_owned_by_the_desktop_component(self):
        owned = json.loads((ROOT / "core/config/component-ownership.json").read_text())["commands"]
        self.assertIn("core/bin/omarchy-theme-backgrounds", owned)
        self.assertTrue((ROOT / "core/bin/omarchy-theme-backgrounds").read_bytes().startswith(b"#!"))


class FetcherTests(unittest.TestCase):
    def setUp(self):
        self.tool = load_fetcher()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Path(self.temp.name) / "store"
        self.data = b"wallpaper-bytes"
        self.row = dict(name="0-a.webp", asset="t__0-a.webp", size=len(self.data),
                        sha256=hashlib.sha256(self.data).hexdigest())

    def test_only_verified_cache_hits_skip_download(self):
        target = self.store / "t" / self.row["name"]
        target.parent.mkdir(parents=True)
        for cached, calls in [(self.data, 0), (b"x" * len(self.data), 1), (b"short", 1)]:
            with self.subTest(cached=cached):
                target.write_bytes(cached)
                with patch.object(self.tool, "download", return_value=self.data) as download:
                    self.assertEqual(self.tool.install("t", self.row, self.store), target)
                self.assertEqual(download.call_count, calls)
                self.assertEqual(target.read_bytes(), self.data)
                self.assertEqual(list(target.parent.iterdir()), [target])

    def test_failed_replace_preserves_cached_file_and_removes_temporary_file(self):
        target = self.store / "t" / self.row["name"]
        target.parent.mkdir(parents=True)
        target.write_bytes(b"short")
        with patch.object(self.tool, "download", return_value=self.data), \
                patch.object(self.tool.os, "replace", side_effect=OSError("replace failed")):
            with self.assertRaisesRegex(OSError, "replace failed"):
                self.tool.install("t", self.row, self.store)
        self.assertEqual(target.read_bytes(), b"short")
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_mirror_mismatch_falls_back_to_official_and_installs_atomically(self):
        calls = []

        def fetch(url, cap):
            calls.append(url)
            return b"x" * len(self.data) if "mirror" in url else self.data

        with patch.object(self.tool, "mirror_prefixes", return_value=("https://mirror.example/",)), \
                patch.object(self.tool, "fetch", fetch):
            target = self.tool.install("t", self.row, self.store)
        self.assertEqual(target.read_bytes(), self.data)
        self.assertTrue(calls[0].startswith("https://mirror.example/https://github.com/"))
        self.assertTrue(calls[-1].startswith(self.tool.DOWNLOAD))
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_all_routes_failing_keeps_the_store_empty(self):
        with patch.object(self.tool, "mirror_prefixes", return_value=()), \
                patch.object(self.tool, "fetch", lambda url, cap: b"bad"):
            with self.assertRaises(ValueError):
                self.tool.install("t", self.row, self.store)
        self.assertFalse((self.store / "t").exists() and any((self.store / "t").iterdir()))

    def test_failed_first_download_backs_off_without_reapplying(self):
        manifest = dict(schema=1, themes={"t": [self.row]})
        state = Path(self.temp.name) / "state"
        with patch.object(self.tool, "STATE", state), patch.object(self.tool, "STORE", self.store), \
                patch.object(self.tool, "load_manifest", return_value=manifest), \
                patch.object(self.tool, "ensure_dns"), patch.object(self.tool, "apply_local_proxy"), \
                patch.object(self.tool, "install", side_effect=OSError("offline")), \
                patch.object(self.tool.subprocess, "run") as run:
            self.assertEqual(self.tool.ensure("t", reapply=True), 1)
            self.assertTrue(self.tool.backed_off("t"))
            self.assertEqual(self.tool.ensure("t", reapply=True), 1)
            run.assert_not_called()
            self.assertFalse(self.tool.backed_off("t", now=time.time() + self.tool.RETRY_AFTER + 1))

    def test_first_still_triggers_one_reapply_for_the_current_theme(self):
        rows = [self.row, dict(self.row, name="1-b.webp", asset="t__1-b.webp")]
        manifest = dict(schema=1, themes={"t": rows})
        with patch.object(self.tool, "STATE", Path(self.temp.name) / "state"), \
                patch.object(self.tool, "load_manifest", return_value=manifest), \
                patch.object(self.tool, "ensure_dns"), patch.object(self.tool, "apply_local_proxy"), \
                patch.object(self.tool, "install") as install, \
                patch.object(self.tool, "current_theme", return_value="t"), \
                patch.object(self.tool.subprocess, "run") as run:
            self.assertEqual(self.tool.ensure("t", reapply=True), 0)
        self.assertEqual(install.call_count, 2)
        run.assert_called_once()
        self.assertEqual(run.call_args[0][0][-2:], ["set", "t"])


class EngineHookTests(unittest.TestCase):
    def test_engine_searches_the_download_store_and_starts_the_fetcher_only_without_wallpapers(self):
        source = (ROOT / "core/bin/omarchy-theme-engine.py").read_text()
        wallpapers = source[source.index("def wallpapers("):source.index("def default_wallpaper(")]
        self.assertLess(wallpapers.index("WALLPAPER_STORE"), wallpapers.index("DESKTOP_DEFAULTS"))
        prepare = source[source.index("def prepare_wallpaper("):source.index("def render_keybindings(")]
        self.assertLess(prepare.index("chosen = next(iter(wallpapers(theme_name)), None)"),
                        prepare.index("fetch_theme_wallpapers(theme_name)"))
        self.assertLess(prepare.index("fetch_theme_wallpapers(theme_name)"),
                        prepare.index("if keep_existing:"))
        self.assertLess(prepare.index("if keep_existing:"),
                        prepare.index("default_wallpaper(colors)"))
        self.assertIn('"--reapply"', source)
        self.assertIn("start_new_session=True", source[source.index("def fetch_theme_wallpapers("):])


if __name__ == "__main__":
    unittest.main()
