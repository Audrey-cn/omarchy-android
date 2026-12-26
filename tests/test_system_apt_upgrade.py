"""Run the APK's transaction with isolated package tools and its launcher on a JVM."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_android_qa_regressions import JAVA_ROOT, ROOT, kotlin_tools

ASSET = ROOT / "apps/android/app/src/main/assets/omarchy-system-upgrade.sh"
NOBLE = 'ID=ubuntu\nVERSION_ID="24.04"\nVERSION_CODENAME=noble\n'


class GuestTransaction(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        self.tools = root / "bin"
        self.policy = root / "usr/sbin/policy-rc.d"
        self.release = root / "etc/os-release"
        self.guard = root / "tmp/omarchy-policy-rc.d"
        self.state = root / "var/lib/omarchy-android"
        self.trace = root / "trace"
        for directory in (self.tools, self.policy.parent, self.release.parent, self.guard.parent):
            directory.mkdir(parents=True)
        self.release.write_text(NOBLE)
        self.guard.write_text("#!/bin/sh\nexit 101\n")
        self.trace.touch()
        (root / "Packages").write_text("index")
        # Only the filesystem roots are redirected. PATH cannot reach a host package manager.
        script = ASSET.read_text()
        for path in (self.policy, self.release, self.guard, self.state):
            absolute = "/" + str(path.relative_to(root))
            self.assertIn(absolute, script)
            script = script.replace(absolute, '"${GUEST}' + absolute + '"')
        self.script = root / ASSET.name
        self.script.write_text(script)
        for tool in ["cat", "chmod", "cmp", "grep", "rm"]:
            (self.tools / tool).symlink_to(shutil.which(tool))
        self.stub("id", "echo 0")
        self.stub("dpkg", r"""
case "$1" in
  --print-architecture) echo "${ARCH:-arm64}";;
  --audit)
    step=pre
    if test -e "$GUEST/upgraded"; then step=post; fi
    echo "$step-audit" >> "$GUEST/trace"
    if test "$FAIL" = "$step-dirty"; then echo 'incomplete packages'; fi
    if test "$FAIL" = "$step-audit"; then exit 11; fi;;
  *) exit 90;;
esac
""")
        self.stub("apt-get", r"""
test "$DEBIAN_FRONTEND" = noninteractive
echo "$*" >> "$GUEST/trace"
case " $* " in
  *' check '*)
    step=pre
    if test -e "$GUEST/upgraded"; then step=post; fi
    if test "$FAIL" = "$step-check"; then exit 12; fi;;
  *' update '*)
    if test "$FAIL" = update; then exit 13; fi;;
  *' indextargets '*)
    echo "${SUITE:-noble} arm64 $GUEST/Packages"
    if test "$FAIL" = mixed; then echo "resolute arm64 $GUEST/Packages"; fi;;
  *' upgrade '*)
    policy="$GUEST/usr/sbin/policy-rc.d"
    test -x "$policy" && cmp -s "$GUEST/tmp/omarchy-policy-rc.d" "$policy" || exit 91
    if test "$FAIL" = replaced; then echo local > "$policy"; fi
    if test "$FAIL" = upgrade; then exit 14; fi
    : > "$GUEST/upgraded";;
  *) exit 92;;
esac
""")

    def stub(self, name, body):
        path = self.tools / name
        path.write_text("#!/bin/sh\nset -eu\n" + body)
        path.chmod(0o755)

    def invoke(self, fail="", args=(), **extra):
        self.trace.write_text("")
        (self.root / "upgraded").unlink(missing_ok=True)
        env = dict(PATH=str(self.tools), GUEST=str(self.root), OMARCHY_RUNTIME_KIND="proot-app", FAIL=fail)
        result = subprocess.run(["/bin/bash", str(self.script), *args], env={**env, **extra},
                                capture_output=True, text=True, timeout=10)
        return result, self.trace.read_text().splitlines()

    def test_read_only_preflight_before_rotating_a_backup(self):
        result, trace = self.invoke(args=("--check-only",))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["OMARCHY_APT_STAGE=preflight", "OMARCHY_APT_STAGE=ready"])
        self.assertEqual(len(trace), 2)
        self.assertIn("--simulate check", trace[-1])
        self.assertFalse(self.policy.exists())
        for error in ("pre-audit", "pre-check", "pre-dirty"):
            result, trace = self.invoke(error, args=("--check-only",))
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("STAGE=ready", result.stdout)
            self.assertNotIn("upgrade", " ".join(trace))

    def test_existing_sources_and_noninteractive_upgrade_with_checks(self):
        result, trace = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["OMARCHY_APT_STAGE=" + s for s in
                                                     ("preflight", "update", "upgrade", "verify", "complete")])
        self.assertEqual(len(trace), 7)
        self.assertEqual(trace[:2], ["pre-audit", "check"])
        self.assertIn("--error-on=any update", trace[2])
        self.assertIn("indextargets", trace[3])
        for option in ("--assume-yes", "--no-remove", "--no-install-recommends",
                       "Dpkg::Options::=--force-confold", "upgrade"):
            self.assertIn(option, trace[4].split())
        self.assertEqual(trace[-2:], ["post-audit", "check"])
        self.assertNotRegex(ASSET.read_text(), r"APT_CONFIG|sources\.list|allow-unauthenticated|dist-upgrade")
        self.assertFalse(self.policy.exists())

    def test_incomplete_or_foreign_guests_stop_before_refresh(self):
        for field in ("ubuntu", "24.04", "noble"):
            self.release.write_text(NOBLE.replace(field, "wrong"))
            result, trace = self.invoke()
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(trace)
        self.release.write_text(NOBLE)
        for options in (dict(ARCH="amd64"), dict(OMARCHY_RUNTIME_KIND="other")):
            result, trace = self.invoke(**options)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(trace)
        for location in ("desktop-updater", "runtimes/graphics"):
            pending = self.state / location / "pending.json"
            pending.parent.mkdir(parents=True)
            pending.touch()
            result, trace = self.invoke()
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(trace)
            pending.unlink()

    def test_refresh_and_preflight_errors_never_install(self):
        for fail in ("pre-audit", "pre-dirty", "pre-check", "update", "mixed", "missing"):
            with self.subTest(fail=fail):
                if fail == "missing":
                    (self.root / "Packages").unlink()
                result, trace = self.invoke(fail)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(" upgrade", " ".join(trace))
                self.assertFalse(self.policy.exists())

    def test_upgrade_and_verification_errors_leave_no_owned_policy(self):
        for fail in ("upgrade", "post-audit", "post-dirty", "post-check"):
            with self.subTest(fail=fail):
                result, trace = self.invoke(fail)
                self.assertIn(" upgrade", " ".join(trace))
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("STAGE=complete", result.stdout)
                self.assertFalse(self.policy.exists())

    def test_preserve_preexisting_dangling_and_changed_policies(self):
        self.policy.symlink_to("missing")
        result, trace = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(trace)
        self.assertTrue(self.policy.is_symlink())
        self.policy.unlink()
        result, _ = self.invoke("replaced")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.policy.read_text(), "local\n")
        result, trace = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(trace)
        self.assertEqual(self.policy.read_text(), "local\n")


class AndroidLauncher(unittest.TestCase):
    def test_actual_launcher_with_stand_in_context_and_process(self):
        java, libraries = kotlin_tools()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Context.kt").write_text(CONTEXT)
            (root / "Probe.kt").write_text(PROBE)
            native = root / "native"
            native.mkdir()
            for name in ["readonly", "loader-aarch64", "loader-arm"]:
                lib = native / f"libproot-omarchy-{name}.so"
                lib.write_text(PROCESS)
                lib.chmod(0o755)
            shutil.copyfile(ASSET, root / ASSET.name)
            classes = root / "classes"
            build = subprocess.run([
                java, "-cp", str(libraries / "*"), "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
                "-no-stdlib", "-no-reflect", "-classpath", str(next(libraries.glob("kotlin-stdlib-*.jar"))),
                "-d", str(classes), str(JAVA_ROOT / "SystemAptUpgrade.kt"),
                str(JAVA_ROOT / "ProotRuntimePolicy.kt"), str(JAVA_ROOT / "OmarchyRuntimeIdentity.kt"),
                str(root / "Context.kt"), str(root / "Probe.kt")
            ], capture_output=True, text=True, timeout=90)
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            run = subprocess.run([
                java, "-cp", os.pathsep.join([str(classes), str(libraries / "*")]),
                "com.fct.tc4.ProbeKt", str(root)
            ], env={**os.environ, "APT_CONFIG": "must-not-leak"}, capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


CONTEXT = r'''package android.content

import java.io.File

class Context(val dataDir: File) {
    val filesDir = File(dataDir, "files").apply { mkdir() }
    val nativeLibraryDir = File(dataDir, "native").absolutePath
    val applicationInfo = this
    val packageManager = this
    val assets = this
    val packageName = "test.guest"
    val longVersionCode = 700L
    val versionName = "7.acceptance"
    fun open(name: String) = File(dataDir, name).inputStream()
    fun getPackageInfo(name: String, flags: Int) = this.also { check(name == packageName) }
}
'''

PROBE = r'''package com.fct.tc4

import android.content.Context
import java.io.File
import java.nio.file.Files

fun main(args: Array<String>) {
    val root = File(args.single()).canonicalFile
    val context = Context(root)
    val guest = File(root, "omarchy")
    val policy = File(guest, "usr/sbin/policy-rc.d")
    policy.parentFile.mkdirs()
    File(guest, ".tiny.yaml").writeText("code: omarchy")
    val outside = File(root, "other").apply { mkdir() }
    val marker = File(outside, "keep").apply { writeText("safe") }
    val launcher = SystemAptUpgrade(context)
    fun launch(mode: String, success: Boolean = false) {
        val progress = mutableListOf<String>()
        File(root, "mode").writeText(mode)
        val result = runCatching { launcher.run { progress += it } }
        check(result.isSuccess == success) { "$mode $result" }
        if (success) check(progress == listOf("preflight", "update", "upgrade", "verify"))
        check(progress.none { "secret" in it })
        check(context.filesDir.list()!!.isEmpty())
        check(marker.readText() == "safe")
    }
    launcher.preflight()
    launch("ok", true)
    launch("incomplete")
    launch("failed")
    launch("crash")
    check(!policy.exists())
    launch("changed")
    check(policy.readText() == "personal")
    launch("ok")
    check(policy.readText() == "personal")
    policy.delete()
    check(guest.renameTo(File(root, "original")))
    Files.createSymbolicLink(guest.toPath(), File(root, "original").toPath())
    launch("ok")
}
'''

PROCESS = r'''#!/bin/sh
set -eu
test -z "${APT_CONFIG:-}"
test "$PROOT_LOADER" = "$PWD/native/libproot-omarchy-loader-aarch64.so"
test "$PROOT_LOADER_32" = "$PWD/native/libproot-omarchy-loader-arm.so"
test -d "$PROOT_TMP_DIR"
for arg in "$@"; do
    case "$arg" in
      --bind=*:/tmp) tmp=${arg#--bind=}; tmp=${tmp%:/tmp};;
      --bind=*:/run) run=${arg#--bind=}; run=${run%:/run};;
      --bind=/dev|--bind=/proc|--bind=/sys|--bind=/dev/urandom:*|--bind=/proc/self/fd*|--bind=*:/dev/shm) ;;
      --bind=*|--mount=*) exit 90;;
      --rootfs=*) guest=${arg#--rootfs=};;
    esac
done
test "$guest" = "$PWD/omarchy"
test "$tmp" = "${PROOT_TMP_DIR%/p}/tmp"
test "$run" = "${PROOT_TMP_DIR%/p}/run"
test -s "$tmp/omarchy-system-upgrade.sh"
test -d "$run"
case "$*" in
  *'/tmp/omarchy-system-upgrade.sh --check-only')
    echo OMARCHY_APT_STAGE=preflight
    echo OMARCHY_APT_STAGE=ready
    exit 0;;
  *'/usr/bin/env -i '*OMARCHY_APK_VERSION_CODE=700*OMARCHY_APK_VERSION_NAME=7.acceptance*'/bin/bash --noprofile --norc /tmp/omarchy-system-upgrade.sh') ;;
  *) exit 91;;
esac
/bin/ln -s "$PWD/other" "$tmp/symlink"
echo OMARCHY_APT_STAGE=preflight
echo 'secret repository information' >&2
echo OMARCHY_APT_STAGE=update
echo OMARCHY_APT_STAGE=upgrade
policy="$guest/usr/sbin/policy-rc.d"
mode=$(/bin/cat mode)
case "$mode" in
  crash) /bin/cat "$tmp/omarchy-policy-rc.d" > "$policy"; exit 9;;
  changed) printf personal > "$policy"; exit 10;;
  incomplete) exit 0;;
esac
echo OMARCHY_APT_STAGE=verify
echo OMARCHY_APT_STAGE=complete
test "$mode" = ok
'''


class LegacyDesktopHandoff(unittest.TestCase):
    def test_known_upgrade_commands_never_apply_inside_the_live_desktop(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            apt = root / "apt-get"
            upstream = root / "upstream"
            upstream.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$0.log"\n')
            upstream.chmod(0o700)
            source = ASSET.with_name("omarchy-apt-request.sh").read_text()
            apt.write_text(source.replace("/usr/bin/apt-get", '"$REAL_APT"'))
            apt.chmod(0o700)

            def invoke(*args):
                return subprocess.run([str(apt), *args], capture_output=True, text=True,
                                      env={"REAL_APT": str(upstream)}, timeout=3)

            for args in (["upgrade"], ["--no-remove", "--no-install-recommends", "-o",
                                        "Dpkg::Options::=--force-confold", "upgrade"]):
                self.assertEqual(75, invoke(*args).returncode)
                self.assertFalse((root / "upstream.log").exists())
                request, = root.glob("request-*")
                self.assertEqual(request.read_bytes(), b"")
                request.unlink()
            for args in (["update"], ["install", "python3"], ["--simulate", "upgrade"], ["check"]):
                self.assertEqual(0, invoke(*args).returncode)
                self.assertEqual(args, (root / "upstream.log").read_text().splitlines())
                self.assertFalse(list(root.glob("request-*")))
