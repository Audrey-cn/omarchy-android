// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4.ui.misc

import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS

/** A SAF ID names an installed guest or public file, never an arbitrary app path. */
internal class TinyDocumentTree(
    private val dataDir: File,
    private val publicDir: File,
    private val installed: () -> Set<String>,
    private val reserved: List<Regex>,
    private val acquireGuest: () -> AutoCloseable?
) {
    companion object {
        const val CONTAINERS = "containers"
        const val PUBLIC = "public"
        private val code = Regex("[a-zA-Z0-9]{1,32}")

        fun validName(name: String) =
            name.isNotEmpty() && name != "." && name != ".." && '/' !in name && '\u0000' !in name
    }

    data class Entry(val root: String, val relative: String, val file: File) {
        val id get() = "$root:$relative"
        val virtual get() = root == CONTAINERS && relative.isEmpty()
        val protectedRoot get() = relative.isEmpty() || (root == CONTAINERS && '/' !in relative)
        val omarchy get() = root == CONTAINERS && relative.substringBefore('/') == "omarchy"

        fun child(name: String): Entry {
            if (virtual || !validName(name)) throw FileNotFoundException()
            return Entry(root, if (relative.isEmpty()) name else "$relative/$name", File(file, name))
        }

        fun sibling(name: String): Entry {
            if (protectedRoot || !validName(name)) throw FileNotFoundException()
            val prefix = relative.substringBeforeLast('/', "")
            return Entry(root, if (prefix.isEmpty()) name else "$prefix/$name", File(file.parentFile, name))
        }

        fun children(): Sequence<Entry> {
            if (virtual || !Files.isDirectory(file.toPath(), NOFOLLOW_LINKS) || file.canonicalFile != file) {
                throw FileNotFoundException()
            }
            return file.list().orEmpty().asSequence().map { child(it) }.filter { it.visible() }
        }

        // A Linux tree contains device nodes, sockets and links. Never follow
        // these through SAF, including during recursive searches.
        fun visible() = Files.isDirectory(file.toPath(), NOFOLLOW_LINKS) ||
            Files.isRegularFile(file.toPath(), NOFOLLOW_LINKS)
    }

    // A guest can move to no_backup while a file manager keeps a document open.
    // A hard link could also give a backup file a second, seemingly public name.
    data class FileIdentity(val device: Long, val inode: Long, val links: Long) {
        fun requireCurrent(current: FileIdentity) {
            if (links != 1L || this != current) throw FileNotFoundException()
        }
    }

    private fun parse(id: String): Entry {
        val root = id.substringBefore(':')
        val relative = id.substringAfter(':', "")
        if (relative.isNotEmpty() && !relative.split('/').all(::validName)) throw FileNotFoundException()
        val base = when (root) {
            PUBLIC -> publicDir
            CONTAINERS -> dataDir
            else -> throw FileNotFoundException()
        }
        if (root == CONTAINERS && relative.isNotEmpty()) {
            val guest = relative.substringBefore('/')
            if (!code.matches(guest) || reserved.any { it.matches(guest) }) {
                throw FileNotFoundException()
            }
        }
        return Entry(root, relative, if (relative.isEmpty()) base else File(base, relative))
    }

    fun <T> access(id: String, operation: (Entry) -> T): T {
        val entry = parse(id)
        val lease = if (entry.omarchy) acquireGuest() ?: throw FileNotFoundException() else null
        return lease.use {
            if (!entry.virtual) {
                if (entry.root == CONTAINERS && entry.relative.substringBefore('/') !in installed()) {
                    throw FileNotFoundException()
                }
                val file = entry.file
                if (file.canonicalFile != file || !entry.visible()) throw FileNotFoundException()
                if (entry.protectedRoot && !file.isDirectory) throw FileNotFoundException()
            }
            operation(entry)
        }
    }

    fun eachGuest(operation: (Entry) -> Unit) {
        for (guest in installed()) {
            if (!code.matches(guest)) continue
            try {
                access("$CONTAINERS:$guest", operation)
            } catch (_: IOException) {
                // Busy or unavailable guests must not hide the other roots.
            }
        }
    }

    fun isChild(parentId: String, id: String): Boolean = try {
        access(parentId) { parent ->
            access(id) { child ->
                parent.root == child.root && (parent.relative.isEmpty() ||
                    child.relative == parent.relative || child.relative.startsWith(parent.relative + "/"))
            }
        }
    } catch (_: IOException) {
        false
    }
}
