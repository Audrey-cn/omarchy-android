// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4.ui.misc

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.io.FileNotFoundException
import java.nio.file.Files

class TinyDocumentTreeTest {
    private val data = Files.createTempDirectory("documents").toFile().canonicalFile
    private val public = data.resolve("files/public").apply { mkdirs() }
    private val guest = data.resolve("omarchy").apply { mkdir() }
    private val other = data.resolve("xfce").apply { mkdir() }
    private val backups = data.resolve("no_backup/system-snapshots").apply { mkdirs() }
    private val installed = mutableSetOf("omarchy", "xfce")
    private var blocked = false
    private var leases = 0
    private val tree = TinyDocumentTree(data, public, { installed }, listOf(Regex("^files$"))) {
        if (blocked) null else {
            leases++
            AutoCloseable { leases-- }
        }
    }

    @After fun cleanup() {
        Files.walk(data.toPath()).use { paths ->
            paths.sorted(Comparator.reverseOrder()).forEach { Files.deleteIfExists(it) }
        }
        assertEquals(0, leases)
    }

    private fun denied(block: () -> Unit) = assertThrows(FileNotFoundException::class.java) { block() }

    private fun guests() = buildList { tree.eachGuest { add(it.id) } }

    @Test fun publicAndInstalledGuestIdsRoundTrip() {
        for (root in listOf("public", "containers:xfce", "containers:omarchy")) {
            val id = tree.access(root) {
                assertTrue(it.protectedRoot)
                val child = it.child("note: 中文.txt")
                child.file.writeText("ok")
                assertEquals(listOf(child.id), it.children().map { file -> file.id }.toList())
                child.id
            }
            assertTrue(tree.isChild(root, id))
            assertTrue(tree.isChild(root.substringBefore(':') + ":", id))
            tree.access(id) {
                assertFalse(it.protectedRoot)
                assertEquals("ok", it.file.readText())
                val target = it.sibling("renamed")
                assertTrue(it.file.renameTo(target.file))
                tree.access(target.id) { renamed -> assertTrue(renamed.file.delete()) }
            }
            assertFalse(tree.isChild(root, id))
        }
        public.resolve("a").mkdir()
        public.resolve("ab").mkdir()
        assertFalse(tree.isChild("public:a", "public:ab"))
        assertFalse(tree.isChild("public", "containers:xfce"))
    }

    @Test fun privatePathsAndInvalidNamesAreNeverDocuments() {
        data.resolve("removed").mkdir()
        installed.addAll(listOf("no_backup", "files", "../", "missing"))
        assertEquals(listOf("containers:omarchy", "containers:xfce"), guests())
        for (id in listOf("unknown:", "containers:removed", "containers:files/public",
            "containers:no_backup/system-snapshots", "containers:/omarchy", "containers:omarchy/",
            "containers:omarchy/../no_backup", "public:../../no_backup", "public:.", "public://")) {
            denied { tree.access(id) {} }
            assertFalse(tree.isChild("containers:", id))
        }
        tree.access("containers") {
            assertTrue(it.virtual)
            denied { it.child("new") }
            denied { it.children() }
        }
        tree.access("containers:omarchy") { root ->
            denied { root.sibling("renamed") }
            for (name in listOf("", ".", "..", "a/b", "/ab", "a\u0000b")) {
                denied { root.child(name) }
                denied { root.child("safe").sibling(name) }
            }
        }
    }

    @Test fun linksCannotExposeBackupsOrMakeRecursiveSearchLoop() {
        backups.resolve("private.txt").writeText("private")
        Files.createSymbolicLink(guest.resolve("link").toPath(), backups.toPath())
        Files.createSymbolicLink(guest.resolve("loop").toPath(), guest.toPath())
        Files.createSymbolicLink(public.resolve("alias").toPath(), guest.toPath())
        tree.access("containers:omarchy") { assertTrue(it.children().none()) }
        tree.access("public:") { assertTrue(it.children().none()) }
        denied { tree.access("containers:omarchy/link/private.txt") {} }
        denied { tree.access("public:alias") {} }
        assertFalse(tree.isChild("public:", "public:alias/link/private.txt"))
    }

    @Test fun maintenanceBlocksOnlyOmarchyAndReleasesLeasesEvenOnError() {
        guest.resolve("note").writeText("original")
        denied {
            tree.access("containers:omarchy/note") {
                assertEquals(1, leases)
                throw FileNotFoundException()
            }
        }
        assertEquals(0, leases)
        blocked = true
        denied { tree.access("containers:omarchy/note") { it.file.writeText("bad") } }
        assertEquals("original", guest.resolve("note").readText())
        assertFalse(tree.isChild("containers:", "containers:omarchy/note"))
        assertEquals(listOf("containers:xfce"), guests())
        tree.access("public:") { assertEquals(public, it.file) }
        tree.access("containers:xfce") { assertEquals(other, it.file) }
        blocked = false
        assertTrue(tree.isChild("containers:", "containers:omarchy/note"))
        installed.remove("omarchy")
        denied { tree.access("containers:omarchy/note") {} }
    }

    private fun identity(file: File): TinyDocumentTree.FileIdentity {
        val stat = Files.readAttributes(file.toPath(), "unix:dev,ino,nlink")
        fun field(name: String) = (stat[name] as Number).toLong()
        return TinyDocumentTree.FileIdentity(field("dev"), field("ino"), field("nlink"))
    }

    @Test fun staleOpenFileCannotWriteThroughToBackupAfterDirectorySwap() {
        val id = "containers:omarchy/note"
        val note = guest.resolve("note").apply { writeText("original") }
        val handle = tree.access(id) { identity(it.file) }
        tree.access(id) { handle.requireCurrent(identity(it.file)) }
        val old = backups.resolve("old")
        Files.move(guest.toPath(), old.toPath())
        assertTrue(guest.mkdir())
        note.writeText("replacement")
        denied { tree.access(id) { handle.requireCurrent(identity(it.file)) } }
        val original = old.resolve("note")
        assertEquals(handle, identity(original))
        val alias = public.resolve("alias")
        Files.createLink(alias.toPath(), original.toPath())
        val linked = identity(alias)
        denied { linked.requireCurrent(identity(alias)) }
    }
}
