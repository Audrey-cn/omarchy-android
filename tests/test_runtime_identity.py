"""Check the Android guest boot command and session-local runtime identity."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_android_qa_regressions import JAVA_ROOT, ROOT, kotlin_tools
from test_android_runtime_hardening import function


class RuntimeIdentityTests(unittest.TestCase):
    def setUp(self):
        source = (JAVA_ROOT / "ui/page/ContainerMainViewModel.kt").read_text()
        self.launch = function(source, "private suspend fun launchContainer()")
        self.exit = function(source, "fun exitContainer()")

    def test_identity_precedes_guest_boot_and_is_absent_from_exit(self):
        marker = "OmarchyRuntimeIdentity.environment("
        before_resolution, after_resolution = self.launch.split("val resolvedBootCmd =", 1)
        self.assertIn(marker, before_resolution)
        self.assertNotIn(marker, self.exit)
        self.assertNotIn("getPackageInfo(", self.exit)
        self.assertIn("merged.postEndHostCommands", self.exit)
        self.assertIn(r'.replace("\$EXTRA_ENV", merged.env.joinToString(" "))', after_resolution)
        template = (ROOT / "apps/android/container/omarchy.tiny.yaml").read_text()
        self.assertIn("$EXTRA_ENV /bin/bash -l", template.split("/usr/bin/env -i", 1)[1])

    def test_real_startup_merge_preserves_other_containers_and_overrides_stale_values(self):
        java, libraries = kotlin_tools()
        # Run the view model's option merge with a stand-in for Android's package manager.
        merge = self.launch.split("merged.args.addAll(", 1)[0]
        with tempfile.TemporaryDirectory() as directory:
            probe = Path(directory) / "IdentityProbe.kt"
            probe.write_text(PROBE.replace("/* startup */", merge))
            classes = Path(directory) / "classes"
            result = subprocess.run([
                java, "-cp", str(libraries / "*"), "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
                "-no-stdlib", "-no-reflect", "-classpath", str(next(libraries.glob("kotlin-stdlib-*.jar"))),
                "-d", str(classes), str(JAVA_ROOT / "OmarchyRuntimeIdentity.kt"), str(probe),
            ], text=True, capture_output=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([
                java, "-cp", os.pathsep.join((str(classes), str(libraries / "*"))), "com.fct.tc4.IdentityProbeKt",
            ], text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


PROBE = r'''package com.fct.tc4

object Application {
    val packageName = "com.omarchy.android.acceptance"
    val packageManager = this
    val versionCode = 105
    val versionName = "1.0.5.acceptance"
    fun getPackageInfo(name: String, flags: Int) = this.also { check(name == packageName) }
}

fun merge(code: String, options: List<String>): List<String> {
    fun <T> getApplication() = Application.also { check(code == "omarchy") }
    fun collectEnabledOptions() = object { val env = options.toMutableList() }
    /* startup */
    return merged.env
}

fun main() {
    val identity = OmarchyRuntimeIdentity.environment("omarchy", 105, "1.0.5.acceptance")
    val keep = listOf("LANG=zh_CN.UTF-8", "OMARCHY_RUNTIME_API_HINT=keep")
    val options = keep + identity.map { it.substringBefore('=') + "=old" } + "OMARCHY_RUNTIME_KIND=custom"
    check(merge("other", options) == options)
    check(merge("omarchy", options) == keep + identity)
    check(merge("omarchy", emptyList()) == identity)
}
'''
