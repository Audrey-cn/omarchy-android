// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4

import android.content.Context
import java.io.File
import java.io.IOException
import java.nio.file.FileVisitResult
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.Path
import java.nio.file.SimpleFileVisitor
import java.nio.file.attribute.BasicFileAttributes
import java.util.UUID

/** Synchronous. The caller owns shutdown, an exclusive, verified cold backup and user consent. */
class SystemAptUpgrade(private val context: Context) {
    // Check the active guest before rotating a known-good snapshot. The
    // upgrade repeats all checks on its verified working copy.
    fun preflight() = launch(checkOnly = true) {}
    fun run(progress: (String) -> Unit) = launch(checkOnly = false, progress)

    private fun launch(checkOnly: Boolean, progress: (String) -> Unit) {
        val guest = File(context.dataDir.canonicalFile, "omarchy")
        val sbin = File(guest, "usr/sbin")
        val policy = File(sbin, "policy-rc.d")
        check(guest.isDirectory && guest.canonicalFile == guest &&
            Files.isRegularFile(File(guest, ".tiny.yaml").toPath(), NOFOLLOW_LINKS) &&
            sbin.isDirectory && sbin.canonicalFile == sbin &&
            Files.notExists(policy.toPath(), NOFOLLOW_LINKS)) { "Invalid Ubuntu guest or existing service policy" }

        val guard = "#!/bin/sh\n# Omarchy ${UUID.randomUUID()}\nexit 101\n".toByteArray()
        // Keep PRoot scratch and translated /tmp paths short. Both PRoot and
        // APT's temporary GnuPG home may need AF_UNIX socket pathnames.
        val work = Files.createDirectory(context.filesDir.toPath().resolve("u" + UUID.randomUUID().toString().take(5)))
        try {
            val tmp = Files.createDirectory(work.resolve("tmp")).toFile()
            val run = Files.createDirectory(work.resolve("run")).toFile()
            val trace = Files.createDirectory(work.resolve("p")).toFile()
            val script = "omarchy-system-upgrade.sh"
            context.assets.open(script).use { input ->
                File(tmp, script).outputStream().use { input.copyTo(it) }
            }
            File(tmp, "omarchy-policy-rc.d").writeBytes(guard)
            val native = File(context.applicationInfo.nativeLibraryDir)
            val runtime = ProotRuntimePolicy.select("omarchy", "proot", false)
            fun library(name: String) = File(native, name).also {
                check(it.isFile && it.canExecute()) { "Incomplete bundled PRoot runtime" }
            }.absolutePath
            val pkg = context.packageManager.getPackageInfo(context.packageName, 0)
            val identity = OmarchyRuntimeIdentity.environment("omarchy", pkg.longVersionCode.toInt(), pkg.versionName ?: "unknown")
            // No boot command, user mounts, terminal profile or sockets from a live session.
            val command = listOf(
                library(runtime.executableLibrary), "-0", "--kill-on-exit", "--link2symlink", "--sysvipc",
                "-L", "--rootfs=$guest", "--cwd=/root",
                "--bind=/dev", "--bind=/proc", "--bind=/sys", "--bind=/dev/urandom:/dev/random",
                "--bind=/proc/self/fd:/dev/fd", "--bind=/proc/self/fd/0:/dev/stdin",
                "--bind=/proc/self/fd/1:/dev/stdout", "--bind=/proc/self/fd/2:/dev/stderr",
                "--bind=$tmp:/dev/shm", "--bind=$tmp:/tmp", "--bind=$run:/run",
                "/usr/bin/env", "-i", "HOME=/root", "USER=root", "SHELL=/bin/bash", "TERM=dumb",
                "PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C"
            ) + identity + listOf("/bin/bash", "--noprofile", "--norc", "/tmp/$script") +
                if (checkOnly) listOf("--check-only") else emptyList()
            val builder = ProcessBuilder(command).directory(context.dataDir).redirectErrorStream(true)
            builder.environment().apply {
                clear()
                put("PATH", "/system/bin")
                put("LD_LIBRARY_PATH", File(context.filesDir, "bootstrap/lib").absolutePath)
                put("PROOT_TMP_DIR", trace.absolutePath)
                put("PROOT_LOADER", library(runtime.loaderLibrary))
                put("PROOT_LOADER_32", library(runtime.loader32Library))
            }
            execute(builder, checkOnly, progress)
            check(Files.notExists(policy.toPath(), NOFOLLOW_LINKS)) { "Service policy cleanup failed" }
        } finally {
            try {
                // A killed guest cannot run its EXIT trap. Only remove this run's exact policy.
                if (sbin.canonicalFile == sbin && Files.isRegularFile(policy.toPath(), NOFOLLOW_LINKS) &&
                    policy.length() == guard.size.toLong() && policy.readBytes().contentEquals(guard)) {
                    Files.delete(policy.toPath())
                }
            } finally {
                removeWork(work)
            }
        }
    }

    private fun execute(builder: ProcessBuilder, checkOnly: Boolean, progress: (String) -> Unit) {
        val stages = if (checkOnly) listOf("preflight", "ready")
            else listOf("preflight", "update", "upgrade", "verify", "complete")
        var seen = 0
        val child = builder.start()
        try {
            child.outputStream.close()
            // Drain all output, but do not expose repository URLs or package script text to Android.
            child.inputStream.bufferedReader().useLines { lines ->
                for (line in lines) {
                    if (seen < stages.size && line == "OMARCHY_APT_STAGE=${stages[seen]}") {
                        val stage = stages[seen++]
                        if (stage != "complete") progress(stage)
                    }
                }
            }
            val code = child.waitFor()
            check(code == 0 && seen == stages.size) {
                "System upgrade failed during ${stages.getOrNull(seen - 1) ?: "startup"} ($code)"
            }
        } finally {
            if (child.isAlive) {
                child.destroyForcibly()
                child.waitFor()
            }
        }
    }

    private fun removeWork(work: Path) {
        // Package scripts can leave symlinks in /tmp and /run. Never traverse them on Android.
        Files.walkFileTree(work, object : SimpleFileVisitor<Path>() {
            override fun visitFile(file: Path, attrs: BasicFileAttributes): FileVisitResult {
                Files.delete(file)
                return FileVisitResult.CONTINUE
            }

            override fun postVisitDirectory(dir: Path, exc: IOException?): FileVisitResult {
                if (exc != null) throw exc
                Files.delete(dir)
                return FileVisitResult.CONTINUE
            }
        })
    }
}
