"""Check setup UI wiring around real cache/retry tests in the Android JVM suite."""

import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

MAIN = Path(__file__).resolve().parents[1] / "apps/android/app/src/main"
JAVA = MAIN / "java/com/fct/tc4"


class InitialDownloadUiTests(unittest.TestCase):
    def test_explicit_confirmation_precedes_cache_removal_and_idle_message_is_visible(self):
        activity = (JAVA / "ui/page/DesktopSetupActivity.kt").read_text()
        cancel = activity.split("cancel = styledButton", 1)[1].split("// Card 2", 1)[0]
        self.assertLess(cancel.index("setPositiveButton"), cancel.index("DesktopInstallService.CANCEL"))
        self.assertIn("setNegativeButton", cancel)
        render = activity.split("status.text = when", 1)[1]
        self.assertLess(render.index("state.message.isNotBlank() -> state.message"),
                        render.index("R.string.omarchy_setup_select_hint"))
        for locale in ("values", "values-zh-rCN", "values-zh-rTW"):
            resources = ET.parse(MAIN / "res" / locale / "strings.xml")
            for name in ("omarchy_setup_confirm_cancel", "omarchy_setup_remove_download", "omarchy_setup_restart"):
                self.assertTrue(resources.findtext(f"string[@name='{name}']"), (locale, name))

    def test_restored_paused_and_failed_states_recheck_the_download_cache(self):
        source = (JAVA / "install/InitialDesktopState.kt").read_text()
        for function in ("fun load(", "fun update(", "fun refreshCheckpoint("):
            body = source.split(function, 1)[1].split("@Synchronized", 1)[0]
            self.assertIn("recheckDownload", body)
        self.assertIn("recheckDownload(context, restored = true)", source)
        activity = (JAVA / "ui/page/DesktopSetupActivity.kt").read_text()
        self.assertIn("stopped && state.needsDownloadRestart -> R.string.omarchy_setup_restart", activity)
        for locale in ("values", "values-zh-rCN", "values-zh-rTW"):
            resources = ET.parse(MAIN / "res" / locale / "strings.xml")
            restart = resources.findtext("string[@name='omarchy_setup_paused_restart']")
            self.assertTrue(restart, locale)
            self.assertNotEqual(restart, resources.findtext("string[@name='omarchy_setup_paused']"))

    def test_import_uses_the_requested_image_across_activity_recreation(self):
        activity = (JAVA / "ui/page/DesktopSetupActivity.kt").read_text()
        picker = activity.split("private val pickLocal =", 1)[1].split("override fun onCreate", 1)[0]
        self.assertNotIn("selected()", picker)
        self.assertIn("pendingId", picker)
        self.assertIn("pendingId = savedInstanceState?.getString", activity)
        self.assertIn("outState.putString(DesktopInstallService.IMAGE_ID, pendingId)", activity)
        start = activity.split("local = styledButton", 1)[1].split("refresh = styledButton", 1)[0]
        self.assertLess(start.index("pendingId ="), start.index("pickLocal.launch"))

    def test_bundled_catalog_includes_current_image_before_the_root_installer_fallback(self):
        images = json.loads((MAIN / "assets/initial-images.json").read_text())["images"]
        current = images[0]
        self.assertEqual(current["id"], "desktop-ubuntu24-0af829eedf10")
        self.assertEqual(current["bytes"], 937166334)
        self.assertEqual(current["unpackedBytes"], 2974191614)
        self.assertEqual(current["sha256"], "9004a79b2fb613c943d633767e8866cb53f8ae7f08c87c94d9fd4037d9a25877")
        self.assertEqual(current["sourceSha"], "0af829eedf10d323536fcb86e9882c30414eac2e")
        self.assertEqual(current["componentSourceSha"], current["sourceSha"])
        self.assertIn("/" + current["id"] + "/rootfs.tar.zst", current["urls"][0])
        self.assertEqual(len({item["id"] for item in images}), len(images))
        previous = images[1]
        self.assertEqual(previous["id"], "desktop-ubuntu24-6c8d51b24f4c")
        self.assertEqual(previous["bytes"], 933708481)
        self.assertEqual(previous["sha256"], "9702d76bfb57b78978be256015e8416c4ee4db63df543323c6074733cf77b29c")
        self.assertIn("desktop-ubuntu24-e55030353df6", [image["id"] for image in images[2:]])

    def test_cached_and_online_catalogs_both_keep_offline_entries(self):
        source = (JAVA / "install/InitialImageRepository.kt").read_text()
        self.assertIn("withBundled(cached,", source)
        self.assertIn("withBundled(catalog,", source)
