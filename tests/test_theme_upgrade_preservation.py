"""Exercise the old updater's restore entry point without a real compositor."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class ThemeUpgradePreservation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        spec = importlib.util.spec_from_file_location("upgrade_theme", ROOT / "core/bin/omarchy-theme-engine.py")
        self.engine = engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        self.config = root / ".config"
        self.state = root / "state"
        engine.CONFIG_DIR = str(self.config)
        engine.RUNTIME_SWAY = str(root / "omarchy-sway.conf")
        engine.OMARCHY_PATH = str(root)
        engine.STATE_DIR = str(self.state)
        engine.THEME_DIR = str(self.state / "theme")
        for theme, accent in [("tokyo-night", "#123456"), ("other", "#abcdef")]:
            target = root / "themes" / theme
            target.mkdir(parents=True)
            (target / "colors.toml").write_text(f'accent = "{accent}"\n')
        for name, value in [("wl_env", {}), ("prepare_wallpaper", "wallpaper"), ("show_wallpaper", None),
                            ("load_bar_inset", 30)]:
            self.mock(engine, name, value)
        for name, value in [("run", None), ("Popen", None), ("check_output", "")]:
            self.mock(engine.subprocess, name, value)

    def mock(self, obj, name, value):
        context = patch.object(obj, name, return_value=value)
        self.addCleanup(context.stop)
        return context.start()

    def test_restore_does_not_adopt_unknown_or_custom_files_on_upgrade(self):
        edited = ("sway/config", "waybar/config.jsonc", "waybar/style.css", "wofi/style.css",
                  "wofi/grid.css", "mako/config", "omarchy/current/theme/colors.toml")
        for item in edited:
            target = self.config / item
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"personal settings\n")
        # Pre-1.0.36 guests do not have a generation receipt.
        self.assertTrue(self.engine.restore_theme())
        self.assertTrue(self.engine.apply_theme("other"))
        self.assertTrue(self.engine.restore_theme())
        for item in edited:
            self.assertEqual((self.config / item).read_bytes(), b"personal settings\n")
        self.assertIn("#abcdef", (self.state / "theme/colors.toml").read_text())

    def test_fresh_image_seed_upgrades_then_only_unchanged_files_follow_theme(self):
        factory = (ROOT / "core/config/sway/config").read_bytes()
        self.assertEqual(self.engine.FACTORY_SWAY, hashlib.sha256(factory).hexdigest())
        sway = self.config / "sway/config"
        sway.parent.mkdir(parents=True)
        sway.write_bytes(factory)
        self.assertTrue(self.engine.restore_theme())
        self.assertIn("#123456", sway.read_text())
        # A theme made by the previous engine is still recognizable byte-for-byte.
        (self.state / "theme-files.json").unlink()
        self.assertTrue(self.engine.apply_theme("other"))
        self.assertIn("#abcdef", sway.read_text())
        sway.write_bytes(b"local shortcut")
        self.assertTrue(self.engine.apply_theme("tokyo-night"))
        self.assertTrue(self.engine.restore_theme())
        self.assertEqual(sway.read_bytes(), b"local shortcut")
        self.assertIn("#123456", (self.config / "waybar/style.css").read_text())

    def test_dotfile_links_are_not_followed_and_invalid_receipts_do_not_claim_edits(self):
        outside = self.config.parent / "other-checkout"
        outside.mkdir()
        (self.config / "sway").mkdir(parents=True)
        (self.config / "sway/config").symlink_to(outside / "missing")
        (self.config / "wofi").symlink_to(outside, target_is_directory=True)
        self.state.mkdir()
        (self.state / "theme-files.json").write_text("incomplete")
        self.assertTrue(self.engine.restore_theme())
        self.assertEqual(list(outside.iterdir()), [])
        self.assertTrue((self.config / "sway/config").is_symlink())
        self.assertTrue((self.config / "mako/config").is_file())

    def test_downloaded_background_does_not_reapply_configs_or_displace_a_new_selection(self):
        self.assertTrue(self.engine.restore_theme())
        self.engine.prepare_wallpaper.reset_mock()
        self.engine.show_wallpaper.reset_mock()
        meta = self.state / "background.meta"
        meta.write_text("my-photo.png:12:34")
        with patch.object(self.engine, "wallpapers", return_value=["image.webp"]), \
                patch.object(self.engine, "publish_configs") as publish:
            self.engine.refresh_downloaded_wallpaper("tokyo-night")
            meta.write_text("generated:v1:123")
            self.engine.refresh_downloaded_wallpaper("other")
            self.engine.prepare_wallpaper.assert_not_called()
            self.engine.refresh_downloaded_wallpaper("tokyo-night")
            self.assertEqual(self.engine.prepare_wallpaper.call_args.args[:2], ("tokyo-night", "image.webp"))
            self.engine.show_wallpaper.assert_called_once()
            publish.assert_not_called()
