// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4

import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.io.IOException
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.attribute.PosixFilePermissions

class SystemFontPlaceholderTest {
    private class Fixture(val data: File) {
        val noBackup = File(data, "no_backup").apply { mkdir() }
        val active = File(data, "omarchy").apply { mkdir() }
        val snapshot = File(noBackup, "system-snapshots/tree-" + "b".repeat(32)).apply { mkdirs() }
        val record = File(noBackup, "system-font-mode")
        val owner = stat(data).owner
        val font = SystemFontPlaceholder.PATH

        fun stat(file: File): SystemFontPlaceholder.Info {
            val attrs = Files.readAttributes(file.toPath(), "unix:dev,ino,uid,mode", NOFOLLOW_LINKS)
            return SystemFontPlaceholder.Info((attrs["dev"] as Number).toLong(), (attrs["ino"] as Number).toLong(),
                (attrs["uid"] as Number).toInt(), (attrs["mode"] as Number).toInt() and 4095, file.lastModified())
        }

        fun chmod(file: File, mode: Int) {
            val permissions = when (mode) {
                0 -> "---------"
                448 -> "rwx------"
                else -> error("unexpected mode")
            }
            Files.setPosixFilePermissions(file.toPath(), PosixFilePermissions.fromString(permissions))
        }

        fun empty(root: File) = File(root, font).apply {
            check(mkdirs())
            chmod(this, 0)
        }

        fun directoryStat(file: File) = if (Files.isDirectory(file.toPath(), NOFOLLOW_LINKS)) stat(file) else null

        fun guard(change: (File, Int) -> Unit = ::chmod) =
            SystemFontPlaceholder(data, noBackup, owner, ::directoryStat, change)

        fun interrupt(root: File, beforeReset: Boolean = true): File {
            val dir = empty(root)
            val interrupted = guard { file, mode ->
                assertTrue(record.isFile)
                if (mode == 0 && beforeReset) throw IOException("interrupted before reset")
                chmod(file, mode)
                if (mode == 0) throw IOException("interrupted before journal removal")
            }
            assertThrows(IOException::class.java) { interrupted.inspect(root) }
            assertTrue(guard().needsReconciliation())
            return dir
        }
    }

    private fun fixture(test: Fixture.() -> Unit) {
        val root = Files.createTempDirectory("font-placeholder-").toFile().canonicalFile
        val fixture = Fixture(root)
        try {
            fixture.test()
        } finally {
            for (tree in listOf(fixture.active, fixture.snapshot)) {
                val dir = File(tree, fixture.font)
                if (Files.isDirectory(dir.toPath(), NOFOLLOW_LINKS)) fixture.chmod(dir, 448)
            }
            Files.walk(root.toPath()).use { list ->
                list.sorted(Comparator.reverseOrder()).forEach { Files.deleteIfExists(it) }
            }
        }
    }

    @Test fun interruptedInspectionRestoresBothGuestAndBackupBeforeReuse() = fixture {
        for (tree in listOf(active, snapshot)) {
            val dir = interrupt(tree)
            assertEquals(448, stat(dir).mode)
            assertThrows(IllegalStateException::class.java) { guard().inspect(tree) }
            guard().reconcile()
            guard().reconcile()
            assertEquals(0, stat(dir).mode)
            assertEquals(dir, guard().inspect(tree))
            assertEquals(0, stat(dir).mode)
            assertFalse(record.exists())
        }
    }

    @Test fun completedChmodAndAlreadyDiscardedStagingAreIdempotent() = fixture {
        val dir = interrupt(active, beforeReset = false)
        assertEquals(0, stat(dir).mode)
        guard { _, _ -> fail("already reset") }.reconcile()
        assertFalse(record.exists())
        interrupt(snapshot)
        check(snapshot.deleteRecursively())
        guard { _, _ -> fail("no staging tree remains") }.reconcile()
        assertFalse(record.exists())
    }

    @Test fun nonEmptyMountRejectsBackupWithoutChangingContentsOrMode() = fixture {
        val dir = empty(active)
        chmod(dir, 448)
        val file = File(dir, "user font").apply { writeText("preserve") }
        chmod(dir, 0)
        assertThrows(IllegalStateException::class.java) { guard().inspect(active) }
        assertEquals(0, stat(dir).mode)
        assertFalse(record.exists())
        chmod(dir, 448)
        assertEquals("preserve", file.readText())
    }

    @Test fun unmarkedPrivateDirectoryAndSymlinkAreNeverChanged() = fixture {
        val noChanges = guard { _, _ -> fail("unrelated directory") }
        assertNull(noChanges.inspect(active))
        val unrelated = empty(active)
        chmod(unrelated, 448)
        assertNull(noChanges.inspect(active))
        val link = File(snapshot, font)
        check(link.parentFile!!.mkdirs())
        Files.createSymbolicLink(link.toPath(), unrelated.toPath())
        assertNull(noChanges.inspect(snapshot))
        assertFalse(record.exists())
        assertEquals(448, stat(unrelated).mode)
    }

    @Test fun linkedParentIsNeverTraversedDuringInspectionOrRecovery() = fixture {
        val dir = empty(active)
        Files.createSymbolicLink(File(snapshot, "usr").toPath(), File(active, "usr").toPath())
        assertNull(guard { _, _ -> fail("followed linked parent") }.inspect(snapshot))
        assertEquals(0, stat(dir).mode)
        Files.delete(File(snapshot, "usr").toPath())
        val interrupted = interrupt(snapshot)
        val parent = File(snapshot, "usr")
        val held = File(snapshot, "held")
        check(parent.renameTo(held))
        Files.createSymbolicLink(parent.toPath(), held.toPath())
        assertThrows(IllegalStateException::class.java) { guard { _, _ -> fail() }.reconcile() }
        Files.delete(parent.toPath())
        check(held.renameTo(parent))
        guard().reconcile()
        assertEquals(0, stat(interrupted).mode)
    }

    @Test fun foreignGuestAndCorruptJournalAreRefusedBeforeAnyChmod() = fixture {
        val dir = empty(active)
        val foreign = SystemFontPlaceholder(data, noBackup, owner + 1, ::directoryStat) { _, _ -> fail() }
        assertThrows(IllegalStateException::class.java) { foreign.inspect(active) }
        assertFalse(record.exists())
        record.writeText("tree-" + "a".repeat(32))
        assertThrows(IllegalStateException::class.java) { guard().reconcile() }
        assertTrue(record.exists())
        assertEquals(0, stat(dir).mode)
    }

    @Test fun neverChmodAReplacementOrAnUnexpectedModeAfterInterruption() = fixture {
        val dir = interrupt(active)
        val saved = File(data, "original")
        check(dir.renameTo(saved))
        check(dir.mkdir())
        chmod(dir, 448)
        val noChanges = guard { _, _ -> fail("identity mismatch") }
        assertThrows(IllegalStateException::class.java) { noChanges.reconcile() }
        assertEquals(448, stat(dir).mode)
        check(dir.delete())
        Files.createSymbolicLink(dir.toPath(), saved.toPath())
        assertThrows(IllegalStateException::class.java) { noChanges.reconcile() }
        assertEquals(448, stat(saved).mode)
        Files.delete(dir.toPath())
        check(saved.renameTo(dir))
        Files.setPosixFilePermissions(dir.toPath(), PosixFilePermissions.fromString("rwxr-xr-x"))
        assertThrows(IllegalStateException::class.java) { noChanges.reconcile() }
        assertTrue(record.exists())
        assertEquals(493, stat(dir).mode)
    }
}
