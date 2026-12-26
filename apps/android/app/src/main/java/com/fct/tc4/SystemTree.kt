// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4

import android.content.Context
import android.system.ErrnoException
import android.system.Os
import android.system.OsConstants
import java.io.File
import java.io.IOException
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.security.MessageDigest

/**
 * Run the APK's tar outside PRoot, with no guest bind mounts or user shell.
 * No intermediate archive, no shared storage, no dereferencing guest symlinks.
 */
internal class SystemTree(private val app: Context, private val progress: (Int) -> Unit) {
    private val tar = File(app.applicationInfo.nativeLibraryDir, "lib__bin__tar__.so")
    private val font = SystemFontPlaceholder.PATH
    private val fonts = SystemFontPlaceholder(app.dataDir, app.noBackupFilesDir, android.os.Process.myUid(),
        stat = { file ->
            try {
                val st = Os.lstat(file.path)
                if (!OsConstants.S_ISDIR(st.st_mode)) null
                else SystemFontPlaceholder.Info(st.st_dev, st.st_ino, st.st_uid, st.st_mode and 4095, st.st_mtime)
            } catch (e: ErrnoException) {
                if (e.errno != OsConstants.ENOENT) throw e
                null
            }
        },
        chmod = { dir, mode -> Os.chmod(dir.path, mode) })

    fun needsReconciliation() = fonts.needsReconciliation()

    /** Run under the maintenance lock before snapshot reconciliation can rename trees. */
    fun reconcile() = fonts.reconcile()

    private fun process(args: List<String>, errors: File): Process {
        val builder = ProcessBuilder(args).redirectError(errors)
        builder.environment().apply {
            clear()
            put("PATH", "/system/bin")
            put("LC_ALL", "C")
            put("LD_LIBRARY_PATH", File(app.filesDir, "bootstrap/lib").path)
        }
        return builder.start()
    }

    private fun <T> command(args: List<String>, ignoredPlaceholder: File? = null, block: (Process) -> T): T {
        val log = File.createTempFile("tree-", ".log", app.cacheDir)
        try {
            val proc = process(args, log)
            try {
                val result = block(proc)
                // tar can return 0 while warning that a socket was skipped.
                val code = proc.waitFor()
                val placeholderWarning = ignoredPlaceholder != null && code == 1 &&
                    log.length() in 1..1024 && log.readText().trim() ==
                    "du: ${ignoredPlaceholder.path}: Permission denied"
                if (!placeholderWarning && (code != 0 || log.length() != 0L)) {
                    throw IOException("System tree read or write was incomplete")
                }
                return result
            } finally {
                if (proc.isAlive) {
                    proc.destroyForcibly()
                    proc.waitFor()
                }
            }
        } finally {
            log.delete()
        }
    }

    private fun source(root: File, skip: Boolean, format: String): List<String> =
        listOf(tar.path, "--format=$format", "--numeric-owner", "--sort=name", "-C", root.path) +
            (if (skip) listOf("--exclude=./$font") else emptyList()) + listOf("-cf", "-", ".")

    fun copy(root: File, target: File) {
        progress(R.string.maintenance_measuring)
        val skip = fonts.inspect(root)
        // du never follows links. Reserve space for the package transaction as
        // well as a filesystem allocation margin. An ENOSPC still aborts safely.
        val kib = command(listOf("/system/bin/du", "-sk", root.path), ignoredPlaceholder = skip) {
            it.inputStream.bufferedReader().use { reader -> reader.readText().trim().takeWhile(Char::isDigit).toLong() }
        }
        requireSpace(target.parentFile!!, kib * 1024L)
        progress(R.string.maintenance_copying)
        check(target.mkdir())
        command(source(root, skip != null, "posix")) { writer ->
            command(listOf(tar.path, "-C", target.path, "--no-same-owner",
                "--preserve-permissions", "--delay-directory-restore", "-xf", "-")) { reader ->
                reader.outputStream.use { out ->
                    writer.inputStream.use { input -> input.copyTo(out, 256 * 1024) }
                }
            }
        }
        if (skip != null) {
            val out = File(target, font)
            check(fonts.checkedParent(target) == out.parentFile && out.mkdir())
            Files.setLastModifiedTime(out.toPath(), Files.getLastModifiedTime(skip.toPath(), NOFOLLOW_LINKS))
            Os.chmod(out.path, 0)
            Files.setLastModifiedTime(out.parentFile!!.toPath(),
                Files.getLastModifiedTime(skip.parentFile!!.toPath(), NOFOLLOW_LINKS))
        }
    }

    private fun requireSpace(dir: File, bytes: Long) {
        if (bytes <= 0 || dir.usableSpace < bytes + maxOf(768L * 1024 * 1024, bytes / 10)) {
            throw MaintenanceFailure(R.string.maintenance_space_error)
        }
    }

    fun digest(root: File): String {
        progress(R.string.maintenance_verifying)
        val skip = fonts.inspect(root)
        val md = MessageDigest.getInstance("SHA-256")
        if (skip != null) md.update("empty:$font:0:${Os.lstat(skip.path).st_mtime}\n".toByteArray())
        command(source(root, skip != null, "gnu")) { proc ->
            proc.inputStream.use { input ->
                val buffer = ByteArray(256 * 1024)
                while (true) {
                    val count = input.read(buffer)
                    if (count == -1) break
                    md.update(buffer, 0, count)
                }
            }
        }
        return md.digest().joinToString("") { "%02x".format(it) }
    }
}
