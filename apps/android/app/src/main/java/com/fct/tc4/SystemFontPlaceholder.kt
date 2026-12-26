// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4

import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.StandardCopyOption.ATOMIC_MOVE

/** PRoot leaves an empty mode-000 Android font mount point in the guest.
 * Access it only with the guest stopped and the system maintenance lock held.
 */
internal class SystemFontPlaceholder(
    private val data: File,
    private val noBackup: File,
    private val uid: Int,
    private val stat: (File) -> Info,
    private val chmod: (File, Int) -> Unit
) {
    data class Info(val device: Long, val inode: Long, val owner: Int, val mode: Int, val mtime: Long)

    companion object {
        const val PATH = "usr/share/fonts/androidm"
        private const val PRIVATE = 448 // 0700
        private val slot = Regex("tree-[0-9a-f]{32}")
    }

    private val record = File(noBackup, "system-font-mode")
    private val store = File(noBackup, "system-snapshots")

    fun needsReconciliation() = !Files.notExists(record.toPath(), NOFOLLOW_LINKS)

    // The journal carries a slot name, never a caller-supplied absolute path.
    private fun rootFor(name: String): File {
        if (name == "omarchy") return File(data, name)
        check(slot.matches(name)) { "Unknown snapshot slot" }
        return File(store, name)
    }

    private fun identity(root: File, info: Info): String {
        val base = stat(root)
        check(base.owner == uid && info.owner == uid && info.device == base.device)
        return "${root.name}|v1|$uid|${base.device}|${base.inode}|${info.inode}|${info.mtime}|000"
    }

    fun inspect(root: File): File? {
        check(!needsReconciliation()) { "Recover font permissions first" }
        check(root == rootFor(root.name))
        val dir = File(root, PATH)
        if (dir.canonicalFile != dir.absoluteFile || !Files.isDirectory(dir.toPath(), NOFOLLOW_LINKS)) return null
        val info = stat(dir)
        if (info.mode != 0) return null
        val stamp = identity(root, info)
        val temp = File.createTempFile(".font-", ".tmp", noBackup)
        try {
            FileOutputStream(temp).use {
                it.write(stamp.toByteArray())
                it.fd.sync()
            }
            Files.move(temp.toPath(), record.toPath(), ATOMIC_MOVE)
        } finally {
            temp.delete()
        }
        try {
            chmod(dir, PRIVATE)
            check(dir.list()?.isEmpty() == true) { "Non-empty font mount placeholder" }
        } finally {
            reconcile()
        }
        return dir
    }

    fun reconcile() {
        if (!needsReconciliation()) return
        check(Files.isRegularFile(record.toPath(), NOFOLLOW_LINKS) && record.length() in 1..256)
        val stamp = record.readText()
        val fields = stamp.split('|')
        check(fields.size == 8 && fields[1] == "v1" && fields[2] == uid.toString() &&
            fields.subList(3, 7).all { it.toLongOrNull() != null } && fields[7] == "000")
        val root = rootFor(fields[0])
        check(root.canonicalFile == root.absoluteFile)
        // A failed staging copy may already have been discarded by the snapshot engine.
        if (root.parentFile == store && Files.notExists(root.toPath(), NOFOLLOW_LINKS)) {
            Files.delete(record.toPath())
            return
        }
        val dir = File(root, PATH)
        check(dir.canonicalFile == dir.absoluteFile && Files.isDirectory(dir.toPath(), NOFOLLOW_LINKS))
        val info = stat(dir)
        check(stamp == identity(root, info) && (info.mode == PRIVATE || info.mode == 0)) {
            "Font mount identity or permissions changed"
        }
        if (info.mode == PRIVATE) chmod(dir, 0)
        check(stat(dir).mode == 0)
        Files.delete(record.toPath())
    }
}
