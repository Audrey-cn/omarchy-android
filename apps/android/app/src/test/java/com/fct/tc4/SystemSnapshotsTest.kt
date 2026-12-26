// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4

import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.io.IOException
import java.nio.file.Files
import java.nio.file.attribute.PosixFilePermissions
import java.security.MessageDigest

class SystemSnapshotsTest {
    private class Interrupted : Error()

    private class Fixture(val data: File) {
        val active = File(data, "omarchy").apply { mkdir() }
        val store = File(data, "no_backup/system-snapshots")
        val journal = File(store, "state")
        fun note(root: File = active) = File(root, "我的 项目.txt")
        fun slots() = store.listFiles().orEmpty().filter { it.name.startsWith("tree-") }

        init {
            note().writeText("原文件")
            check(active.setLastModified(1_700_000_000_000))
        }

        fun hash(root: File): String {
            val text = root.lastModified().toString() + ":" + note(root).readText()
            return MessageDigest.getInstance("SHA-256").digest(text.toByteArray())
                .joinToString("") { "%02x".format(it) }
        }

        fun copy(source: File, target: File) {
            check(!target.exists() && target.mkdir())
            note(source).copyTo(note(target))
        }

        fun engine(
            copier: (File, File) -> Unit = ::copy,
            digest: (File) -> String = ::hash
        ) = SystemSnapshots(data, store, copier, digest)

        // Reproduce both abrupt termination and the Android cross-parent mtime change.
        fun cutAfter(moves: Int): SystemSnapshots {
            val engine = engine()
            val rename = engine.renameTree
            var count = 0
            engine.renameTree = { source, target ->
                if (moves == 0) throw Interrupted()
                rename(source, target)
                check(target.setLastModified(1_800_000_000_000))
                if (++count == moves) throw Interrupted()
            }
            return engine
        }
    }

    private fun fixture(test: Fixture.() -> Unit) {
        val root = Files.createTempDirectory("system-snapshots-")
        try {
            Fixture(root.toFile()).test()
        } finally {
            Files.walk(root).use { paths ->
                paths.sorted(Comparator.reverseOrder()).forEach { Files.deleteIfExists(it) }
            }
        }
    }

    @Test fun manualBackupNeverMovesTheActiveTreeAndRestoresAreReversible() = fixture {
        val engine = engine()
        assertEquals(SnapshotStatus(false, false, 0), engine.status())
        assertFalse(engine.needsReconciliation())
        assertFalse(store.exists())
        assertThrows(IllegalStateException::class.java) { engine.restore() }
        engine.renameTree = { _, _ -> fail("manual backup moved the active guest") }
        val old = hash(active)
        engine.backup()
        assertTrue(engine.status().available)
        assertTrue(engine.status().timestamp > 0)
        assertEquals(old, hash(slots().single()))
        note().writeText("升级以来的新文件")
        assertTrue(active.setLastModified(1_710_000_000_000))
        val newer = hash(active)
        engine().restore()
        assertEquals(old, hash(active))
        assertEquals(newer, hash(slots().single()))
        engine().restore()
        assertEquals(newer, hash(active))
        assertEquals(old, hash(slots().single()))
    }

    @Test fun failedCopyOrDigestPreservesBothTheOriginalAndThePreviousSnapshot() = fixture {
        engine().backup()
        val saved = slots().single()
        note().writeText("new")
        val partial = engine(copier = { src, dst ->
            assertTrue(saved.isDirectory)
            copy(src, dst)
            throw IOException("no space")
        })
        assertThrows(IOException::class.java) { partial.upgrade { fail() } }
        val bad = engine(copier = { src, dst ->
            copy(src, dst)
            note(dst).writeText("truncated")
        })
        assertThrows(IllegalStateException::class.java) { bad.backup() }
        assertThrows(IllegalStateException::class.java) { engine(digest = { "" }).backup() }
        assertEquals("new", note().readText())
        assertEquals(saved, slots().single())
        assertEquals("原文件", note(saved).readText())
        assertFalse(engine().needsReconciliation())
        assertFalse(engine().status().failed)
    }

    @Test fun failedUpgradeCannotRotateTheGoodBackupEvenAfterAnUndo() = fixture {
        engine().backup()
        note().writeText("before APT")
        assertThrows(IOException::class.java) {
            engine().upgrade {
                assertTrue(engine().status().failed)
                assertEquals("before APT", note(slots().single()).readText())
                note().writeText("interrupted")
                throw IOException("dpkg")
            }
        }
        val restarted = engine()
        restarted.reconcile()
        assertTrue(restarted.status().failed)
        assertFalse(restarted.status().undoFailedUpgrade)
        assertThrows(IllegalStateException::class.java) { restarted.upgrade { fail() } }
        assertThrows(IllegalStateException::class.java) { restarted.backup() }
        restarted.restore()
        assertEquals("before APT", note().readText())
        assertTrue(engine().status().undoFailedUpgrade)
        assertFalse(engine().status().failed)
        engine().restore()
        assertEquals("interrupted", note().readText())
        assertTrue(engine().status().failed)
        assertThrows(IllegalStateException::class.java) { engine().backup() }
        engine().restore()
        engine().upgrade { note().writeText("success") }
        assertFalse(engine().status().failed)
        assertEquals("success", note().readText())
        assertFalse(engine().status().undoFailedUpgrade)
        engine().restore()
        assertEquals("before APT", note().readText())
    }

    @Test fun processDeathWhileCopyingDiscardsOnlyTheIncompleteClone() = fixture {
        engine().backup()
        val previous = slots().single()
        note().writeText("current")
        val interrupted = engine(copier = { src, dst ->
            copy(src, dst)
            throw Interrupted()
        })
        assertThrows(Interrupted::class.java) { interrupted.upgrade { fail() } }
        assertTrue(engine().needsReconciliation())
        assertEquals(2, slots().size)
        engine().reconcile()
        assertEquals(previous, slots().single())
        assertEquals("current", note().readText())
        assertFalse(engine().status().failed)
    }

    @Test fun upgradeInterruptionBeforeOrAfterEitherRenameKeepsAVerifiedBackup() {
        for (cut in 0..2) fixture {
            engine().backup()
            note().writeText("last good")
            val original = hash(active)
            assertThrows(Interrupted::class.java) { cutAfter(cut).upgrade { fail() } }
            assertTrue(engine().needsReconciliation())
            assertThrows(IllegalStateException::class.java) { engine().backup() }
            engine().reconcile()
            engine().reconcile()
            assertEquals(original, hash(active))
            assertEquals(original, hash(slots().single()))
            assertTrue(engine().status().failed)
            engine().restore()
            assertFalse(engine().status().failed)
        }
    }

    @Test fun restoreInterruptionBeforeOrAfterEitherRenameResumesWithoutLosingUndo() {
        for (cut in 0..2) fixture {
            val original = hash(active)
            engine().backup()
            note().writeText("after")
            assertTrue(active.setLastModified(1_720_000_000_000))
            val current = hash(active)
            assertThrows(Interrupted::class.java) { cutAfter(cut).restore() }
            assertTrue(engine().needsReconciliation())
            engine().reconcile()
            assertEquals(original, hash(active))
            assertEquals(current, hash(slots().single()))
            engine().restore()
            assertEquals(current, hash(active))
        }
    }

    @Test fun refuseAnyAmbiguousOrCorruptRecoveryInsteadOfReplacingUserFiles() = fixture {
        engine().backup()
        val original = slots().single()
        note().writeText("latest")
        assertThrows(Interrupted::class.java) { cutAfter(1).restore() }
        check(active.mkdir())
        note().writeText("unexpected user data")
        assertThrows(IllegalStateException::class.java) { engine().reconcile() }
        assertEquals("unexpected user data", note().readText())
        assertEquals(2, slots().size)
        check(note().delete() && active.delete())
        note(original).writeText("damaged")
        assertThrows(IllegalStateException::class.java) { engine().reconcile() }
        assertFalse(active.exists())
        assertEquals(setOf("latest", "damaged"), slots().map { note(it).readText() }.toSet())
    }

    @Test fun damagedSnapshotAndJournalFailBeforeSwitching() = fixture {
        engine().backup()
        note().writeText("current")
        note(slots().single()).writeText("modified")
        assertThrows(IllegalStateException::class.java) { engine().restore() }
        journal.appendText("bad record")
        assertThrows(IllegalStateException::class.java) { engine().reconcile() }
        assertTrue(journal.delete())
        assertThrows(IllegalStateException::class.java) { engine().backup() }
        assertEquals("current", note().readText())
        assertEquals("modified", note(slots().single()).readText())
    }

    @Test fun removingTheGuestDoesNotBlockReinstallationOrConsumeTheBackup() = fixture {
        engine().backup()
        val before = engine().status()
        check(note().delete() && active.delete())
        engine().reconcile()
        assertEquals(before, engine().status())
        assertThrows(IllegalStateException::class.java) { engine().restore() }
        assertThrows(IllegalStateException::class.java) { engine().backup() }
        assertThrows(IllegalStateException::class.java) { engine().upgrade { fail() } }
        check(active.mkdir())
        note().writeText("new install")
        engine().restore()
        assertEquals("原文件", note().readText())
        assertEquals("new install", note(slots().single()).readText())
    }

    @Test fun cleanupDoesNotFollowLinksAndCanRemoveAnEmptyModeZeroDirectory() = fixture {
        val outside = File(data, "unrelated").apply { mkdir() }
        note(outside).writeText("keep")
        engine().backup()
        val old = slots().single()
        Files.createSymbolicLink(File(old, "link").toPath(), outside.toPath())
        val empty = File(old, "usr/share/fonts/androidm").apply { mkdirs() }
        Files.setPosixFilePermissions(empty.toPath(), PosixFilePermissions.fromString("---------"))
        engine().backup()
        assertFalse(old.exists())
        assertEquals("keep", note(outside).readText())
        assertEquals(1, slots().size)
    }

    @Test fun retiringAReadOnlyBackupOnlyChangesDirectoriesInsideThatBackup() = fixture {
        val outside = File(data, "elsewhere").apply { mkdir() }
        val external = note(outside).apply { writeText("keep") }
        engine().backup()
        val old = slots().single()
        val readOnly = File(old, "opt/readonly").apply { mkdirs() }
        val inaccessible = File(old, "var/unreadable").apply { mkdirs() }
        Files.createSymbolicLink(File(readOnly, "linked").toPath(), outside.toPath())
        Files.createLink(File(readOnly, "same-inode").toPath(), external.toPath())
        note(inaccessible).writeText("discarded")
        val dirMode = PosixFilePermissions.fromString("r-xr-xr-x")
        val fileMode = PosixFilePermissions.fromString("r--r--r--")
        Files.setPosixFilePermissions(external.toPath(), fileMode)
        Files.setPosixFilePermissions(outside.toPath(), dirMode)
        Files.setPosixFilePermissions(readOnly.toPath(), dirMode)
        Files.setPosixFilePermissions(inaccessible.toPath(), PosixFilePermissions.fromString("---------"))
        try {
            engine().upgrade { note().writeText("updated") }
            assertFalse(old.exists())
            assertEquals("keep", external.readText())
            assertEquals(dirMode, Files.getPosixFilePermissions(outside.toPath()))
            assertEquals(fileMode, Files.getPosixFilePermissions(external.toPath()))
            assertFalse(engine().needsReconciliation())
        } finally {
            for (dir in listOf(outside, readOnly, inaccessible)) {
                if (dir.exists()) Files.setPosixFilePermissions(dir.toPath(), PosixFilePermissions.fromString("rwx------"))
            }
        }
    }

    @Test fun rejectForeignStoresAndLinkedDirectoryComponents() = fixture {
        val other = File(data, "other").apply { mkdir() }
        val foreign = SystemSnapshots(other, store, ::copy, ::hash)
        assertThrows(IllegalStateException::class.java) { foreign.backup() }
        assertThrows(IllegalStateException::class.java) {
            SystemSnapshots(data, File(active, "snapshots"), ::copy, ::hash).backup()
        }
        Files.createSymbolicLink(store.parentFile!!.toPath(), other.toPath())
        assertThrows(IllegalStateException::class.java) { engine().backup() }
        assertEquals(0, other.listFiles()!!.size)
        assertEquals("原文件", note().readText())
    }
}
