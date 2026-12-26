"""Exercise the installed picker's card and command logic without a GTK display."""
import importlib.machinery
import importlib.util
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


def load_picker():
    loader = importlib.machinery.SourceFileLoader("picker", str(ROOT / "core/bin/omarchy-image-picker"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    repository = SimpleNamespace(Gtk=SimpleNamespace(Window=object, main_quit=Mock()),
                                 Gdk=None, GdkPixbuf=None, GLib=None, GtkLayerShell=None)
    with patch.dict(sys.modules, {"gi": SimpleNamespace(require_version=lambda *_: None),
                                 "gi.repository": repository}):
        loader.exec_module(module)
    return module


class WallpaperPickerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.picker = load_picker()
        self.engine = self.picker.engine
        self.engine.OMARCHY_PATH = str(root / "omarchy")
        self.engine.USER_BACKGROUNDS = str(root / "personal")
        self.engine.WALLPAPER_STORE = str(root / "download")
        self.engine.DESKTOP_DEFAULTS = str(root / "component")
        self.engine.STATE_DIR = str(root / "state")
        self.state = root / "state"
        self.state.mkdir()
        self.theme = root / "omarchy/themes/tokyo-night"
        self.theme.mkdir(parents=True)
        self.personal = root / "personal/tokyo-night"
        self.legacy = self.theme / "backgrounds"
        self.download = root / "download/tokyo-night"
        self.bundled = root / "component/backgrounds/tokyo-night"
        self.view = SimpleNamespace(cur_theme="tokyo-night")

    @staticmethod
    def image(path, data=b"image"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return str(path)

    def cards(self, mode="background"):
        self.view.mode = mode
        self.view.add_card = Mock()
        self.picker.OmarchyImagePicker.populate(self.view)
        return [call.args for call in self.view.add_card.call_args_list]

    def test_fresh_offline_install_lists_the_real_bundled_image_without_old_directory(self):
        self.engine.DESKTOP_DEFAULTS = str(ROOT / "core/config")
        default = str(ROOT / "core/config/backgrounds/tokyo-night/0-liftoff.webp")
        self.assertFalse(self.legacy.exists())
        with patch.object(self.engine.subprocess, "Popen") as spawn:
            self.assertEqual(self.cards()[0][1:3], (default, ("bg", default)))
            self.assertEqual(self.cards("theme")[0][1], default)
            spawn.assert_not_called()

    def test_priority_and_deduplication_agree_with_engine_and_ignore_non_images(self):
        own = self.image(self.personal / "own.PNG")
        old = self.image(self.legacy / "one.jpg")
        cached = self.image(self.download / "a.webp")
        default = self.image(self.bundled / "b.jpeg")
        self.image(self.legacy / "own.PNG")
        self.image(self.download / "one.jpg")
        self.image(self.bundled / "a.webp")
        self.image(self.personal / "b.jpeg", b"")
        self.image(self.personal / "note.txt")
        (self.personal / "folder.png").mkdir()
        expected = [own, old, cached, default]
        self.assertEqual(self.engine.wallpapers("tokyo-night"), expected)
        self.assertEqual([card[1] for card in self.cards()], expected)
        self.assertEqual(self.cards("theme")[0][1], own)

    def test_saved_personal_choice_survives_reselecting_theme_and_offline_restore(self):
        self.image(self.personal / "first.png")
        choice = self.image(self.personal / "my chosen picture.png")
        (self.state / "theme.name").write_text("tokyo-night")
        (self.state / "background.path").write_text(choice)
        (self.state / "background.meta").write_text(f"{choice}:42:128")
        cached = self.image(self.state / "background.png", b"offline selection")
        self.assertEqual(self.cards("theme")[0][1], choice)
        Path(choice).unlink()
        self.assertEqual(self.cards("theme")[0][1], cached)
        with patch.object(self.picker.subprocess, "Popen") as launch:
            self.picker.OmarchyImagePicker.apply_payload(self.view, ("theme", "tokyo-night"))
            self.assertEqual(launch.call_args.args[0][1:], ["restore"])
        self.assertEqual(self.engine.prepare_wallpaper("tokyo-night", choice, {}), cached)
        self.assertEqual((self.state / "background.path").read_text(), choice)
        self.assertEqual(Path(cached).read_bytes(), b"offline selection")

    def test_rotation_skips_downloaded_copy_of_active_bundled_wallpaper(self):
        self.assertIsNone(self.engine.next_wallpaper("tokyo-night", None))
        old = self.image(self.bundled / "0-liftoff.webp")
        cached = self.image(self.download / "0-liftoff.webp")
        other = self.image(self.download / "1-road.webp")
        self.assertEqual(self.engine.next_wallpaper("tokyo-night", old), other)
        self.assertEqual(self.engine.next_wallpaper("tokyo-night", other), cached)
        self.assertEqual(self.engine.next_wallpaper("tokyo-night", None), cached)

    def test_theme_screenshot_is_preview_only_and_another_theme_does_not_inherit_choice(self):
        preview = self.image(self.theme / "preview.png")
        self.image(self.theme.parent / "white/preview.png")
        self.assertEqual(self.cards(), [])
        self.assertEqual(self.cards("theme")[0][1], preview)
        with patch.object(self.picker.subprocess, "Popen") as launch:
            self.picker.OmarchyImagePicker.apply_payload(self.view, ("theme", "white"))
            self.assertEqual(launch.call_args.args[0][1:], ["set", "white"])

    def test_select_cached_image_by_path_and_invalidate_thumbnail_on_replacement(self):
        path = self.image(self.download / "night sky.webp")
        with patch.object(self.picker.subprocess, "Popen") as launch:
            self.picker.OmarchyImagePicker.apply_payload(self.view, self.cards()[0][2])
            self.assertEqual(launch.call_args.args[0][1:], ["set", "tokyo-night", path])
        self.picker.THUMB_CACHE = str(self.state / "thumbs")
        with patch.object(self.picker.subprocess, "run") as decode:
            self.picker.get_thumb_pixbuf(path)
            first = decode.call_args.args[0][-1]
            Path(path).write_bytes(b"new contents")
            self.picker.get_thumb_pixbuf(path)
            self.assertNotEqual(first, decode.call_args.args[0][-1])


if __name__ == "__main__":
    unittest.main()
