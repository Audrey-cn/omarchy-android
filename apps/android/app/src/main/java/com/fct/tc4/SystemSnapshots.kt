// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4

import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.nio.file.StandardCopyOption.REPLACE_EXISTING
import java.nio.file.attribute.FileTime
import java.security.MessageDigest
import java.util.UUID
import java.util.concurrent.TimeUnit.NANOSECONDS

data class SnapshotStatus(
    val available: Boolean,
    val failed: Boolean,
    val timestamp: Long,
    val undoFailedUpgrade: Boolean = false
)

/**
 * Caller holds the exclusive guest lock and keeps the desktop stopped throughout.
 * Only rename whole trees on the same filesystem. A published snapshot is never
 * the destination of a copy. Reconcile before launching or modifying the guest.
 */
class SystemSnapshots(
    val dataDir: File,
    val store: File,
    val copyTree: (File, File) -> Unit,
    val digest: (File) -> String
) {
    private val active = File(dataDir, "omarchy")
    private val journal = File(store, "state")
    private val idPattern = Regex("[a-f0-9]{32}")
    private val shaPattern = Regex("[a-f0-9]{64}")
    internal var renameTree: (File, File) -> Unit = { source, target ->
        Files.move(source.toPath(), target.toPath(), ATOMIC_MOVE)
    }

    private data class Tree(
        val id: String, val hash: String, val mtime: Long, val timestamp: Long, val failed: Boolean
    ) {
        fun encode() = listOf(id, hash, mtime, timestamp, failed).joinToString(",")
    }

    // During a copy only the new staging tree is disposable. After a successful
    // swap only the previous, superseded snapshot is disposable.
    private data class State(
        val snapshot: Tree? = null, val failed: Boolean = false,
        val discard: String? = null, val incoming: Tree? = null, val outgoing: Tree? = null
    )

    fun status(): SnapshotStatus {
        val state = ready()
        return SnapshotStatus(state.snapshot != null, state.failed, state.snapshot?.timestamp ?: 0,
            undoFailedUpgrade = state.snapshot?.failed == true)
    }

    fun backup() {
        createBackup(upgrading = false)
    }

    fun upgrade(run: () -> Unit) {
        // Persist the failure latch *before* running any package scripts. It also
        // survives process death or inability to commit the success record.
        val reserved = createBackup(upgrading = true)
        run()
        check(ready() == reserved) { "Snapshot changed during upgrade" }
        publish(reserved.copy(failed = false))
    }

    fun restore() {
        val state = ready()
        val saved = checkNotNull(state.snapshot) { "No system backup" }
        check(hash(slot(saved.id)) == saved.hash) { "System backup checksum mismatch" }
        val undo = describeActive(state.failed)
        switch(state, saved, undo)
    }

    fun needsReconciliation(): Boolean {
        val state = read()
        return state.incoming != null || state.discard != null
    }

    fun reconcile() {
        val state = read()
        when {
            state.incoming != null -> finishSwitch(state, recovering = true)
            state.discard != null -> discard(state)
            else -> validateReady(state)
        }
    }

    private fun createBackup(upgrading: Boolean): State {
        val state = ready()
        check(!state.failed) { "Restore the last verified backup before retrying" }
        directory(active)
        if (!exists(store)) Files.createDirectories(store.toPath())
        checkRoots()
        val id = newId()
        val staging = state.copy(discard = id)
        publish(staging)
        val target = slot(id)
        val original = try {
            copyTree(active, target)
            directory(target)
            val original = describeActive(failed = false)
            restoreTime(target, original)
            check(hash(target) == original.hash) { "System backup copy checksum mismatch" }
            original
        } catch (error: Exception) {
            try {
                discard(staging)
            } catch (cleanup: Exception) {
                error.addSuppressed(cleanup)
            }
            throw error
        }
        val clone = original.copy(id = id, failed = upgrading)
        // A manual backup leaves the original guest at its existing path.
        if (!upgrading) return commit(State(snapshot = clone, discard = state.snapshot?.id))
        return switch(state, clone, original)
    }

    private fun switch(state: State, incoming: Tree, outgoing: Tree): State {
        val pending = state.copy(incoming = incoming, outgoing = outgoing)
        publish(pending)
        return finishSwitch(pending, recovering = false)
    }

    private fun finishSwitch(state: State, recovering: Boolean): State {
        val incoming = checkNotNull(state.incoming)
        val outgoing = checkNotNull(state.outgoing)
        val source = slot(incoming.id)
        val destination = slot(outgoing.id)
        val retired = state.snapshot?.id?.takeUnless { it == incoming.id }
        if (retired != null) directory(slot(retired))

        // A -> outgoing, incoming -> A. Both renames are atomic, and precisely
        // two of these three names must exist at every recoverable checkpoint.
        val hasActive = exists(active)
        val hasSource = exists(source)
        val hasDestination = exists(destination)
        check(listOf(hasActive, hasSource, hasDestination).count { it } == 2) {
            "Ambiguous system snapshot transaction"
        }
        if (!hasDestination) {
            directory(active)
            if (recovering) {
                verify(active, outgoing)
                verify(source, incoming)
            }
            move(active, destination)
        }
        restoreTime(destination, outgoing)
        if (hasSource) {
            if (recovering && hasDestination) {
                verify(destination, outgoing)
                verify(source, incoming)
            }
            move(source, active)
        }
        restoreTime(active, incoming)
        if (recovering && !hasSource) {
            verify(destination, outgoing)
            verify(active, incoming)
        }
        return commit(State(snapshot = outgoing, failed = incoming.failed, discard = retired))
    }

    private fun commit(state: State): State {
        publish(state)
        return if (state.discard == null) state else discard(state)
    }

    private fun describeActive(failed: Boolean): Tree {
        val hash = hash(active)
        val time = Files.getLastModifiedTime(active.toPath(), NOFOLLOW_LINKS).to(NANOSECONDS)
        return Tree(newId(), hash, time, System.currentTimeMillis(), failed)
    }

    private fun restoreTime(file: File, tree: Tree) {
        // Cross-parent renames on Android can change the moved directory's mtime.
        directory(file)
        Files.setLastModifiedTime(file.toPath(), FileTime.from(tree.mtime, NANOSECONDS))
    }

    private fun verify(file: File, tree: Tree) {
        check(hash(file) == tree.hash) { "Interrupted system transaction checksum mismatch" }
    }

    private fun hash(file: File): String {
        directory(file)
        return digest(file).lowercase().also { check(shaPattern.matches(it)) { "Invalid tree SHA-256" } }
    }

    private fun move(source: File, target: File) {
        directory(source)
        check(Files.notExists(target.toPath(), NOFOLLOW_LINKS)) { "Snapshot destination occupied" }
        renameTree(source, target)
    }

    private fun discard(state: State): State {
        val clean = state.copy(discard = null)
        validateReady(clean)
        directory(active)
        val path = slot(checkNotNull(state.discard))
        if (!Files.notExists(path.toPath(), NOFOLLOW_LINKS)) {
            // Only the journal's discarded tree may contain directories needing
            // u+rwx for removal (e.g. 0555 package dirs and mode-000 font mounts).
            // Never chmod a regular file, which might have hard links elsewhere.
            val dirs = arrayListOf(path)
            var next = 0
            while (next < dirs.size) {
                val dir = dirs[next++]
                directory(dir)
                if (!dir.canRead()) check(dir.setReadable(true, true))
                if (!dir.canWrite()) check(dir.setWritable(true, true))
                if (!dir.canExecute()) check(dir.setExecutable(true, true))
                Files.newDirectoryStream(dir.toPath()).use { children ->
                    for (child in children) {
                        if (Files.isDirectory(child, NOFOLLOW_LINKS)) dirs.add(child.toFile())
                        else Files.delete(child)
                    }
                }
            }
            for (dir in dirs.asReversed()) Files.delete(dir.toPath())
        }
        publish(clean)
        return clean
    }

    private fun ready() = read().also { validateReady(it) }

    private fun validateReady(state: State) {
        check(state.incoming == null && state.discard == null) { "Reconcile system snapshots first" }
        // A user can uninstall the guest without deleting its cold backup. Keep
        // status readable so the app can reinstall it. Writes still require A.
        state.snapshot?.let { directory(slot(it.id)) }
    }

    private fun directory(file: File) {
        check(Files.isDirectory(file.toPath(), NOFOLLOW_LINKS)) { "Missing or linked snapshot directory" }
    }

    private fun exists(file: File) = Files.exists(file.toPath(), NOFOLLOW_LINKS)

    private fun checkRoots() {
        directory(dataDir)
        val root = dataDir.absoluteFile.toPath()
        val path = store.absoluteFile.toPath()
        check(root == root.normalize() && path == path.normalize() && path.startsWith(root)
                && path != root && !path.startsWith(root.resolve("omarchy"))) {
            "Snapshot storage must be separate from the guest and private to this app"
        }
        var parent = root
        for (part in root.relativize(path)) {
            parent = parent.resolve(part)
            if (!Files.notExists(parent, NOFOLLOW_LINKS)) directory(parent.toFile())
        }
        if (exists(active)) directory(active)
    }

    private fun slot(id: String): File {
        check(idPattern.matches(id)) { "Invalid snapshot ID" }
        return File(store, "tree-$id")
    }

    private fun newId() = UUID.randomUUID().toString().replace("-", "").also {
        check(Files.notExists(slot(it).toPath(), NOFOLLOW_LINKS))
    }

    private fun decode(text: String): Tree? {
        if (text == "-") return null
        val parts = text.split(',')
        check(parts.size == 5 && idPattern.matches(parts[0]) && shaPattern.matches(parts[1]))
        return Tree(parts[0], parts[1], parts[2].toLong(), parts[3].toLong(), parts[4].toBooleanStrict())
    }

    private fun checksum(text: String): String = MessageDigest.getInstance("SHA-256")
        .digest(text.toByteArray()).joinToString("") { "%02x".format(it) }

    private fun read(): State {
        checkRoots()
        if (Files.notExists(store.toPath(), NOFOLLOW_LINKS)) return State()
        if (Files.notExists(journal.toPath(), NOFOLLOW_LINKS)) {
            check(store.list()?.none { it.startsWith("tree-") } == true) { "Missing snapshot journal" }
            return State()
        }
        check(Files.isRegularFile(journal.toPath(), NOFOLLOW_LINKS) && journal.length() in 1..2048)
        val lines = journal.readLines()
        check(lines.size == 2 && checksum(lines[0]) == lines[1]) { "Corrupt snapshot journal" }
        val fields = lines[0].split('|')
        check(fields.size == 6 && fields[0] == "v1")
        val state = State(decode(fields[1]), fields[2].toBooleanStrict(), fields[3].takeUnless { it == "-" },
            decode(fields[4]), decode(fields[5]))
        check(!state.failed || state.snapshot != null)
        check((state.incoming == null) == (state.outgoing == null))
        check(state.discard == null || (state.incoming == null && state.discard != state.snapshot?.id))
        if (state.incoming != null) {
            check(state.outgoing!!.id !in listOf(state.incoming.id, state.snapshot?.id))
            check(state.snapshot?.id != state.incoming.id || state.snapshot == state.incoming)
        }
        return state
    }

    private fun publish(state: State) {
        val record = listOf("v1", state.snapshot?.encode() ?: "-", state.failed, state.discard ?: "-",
            state.incoming?.encode() ?: "-", state.outgoing?.encode() ?: "-").joinToString("|")
        val temp = File.createTempFile(".state-", ".tmp", store)
        try {
            FileOutputStream(temp).use {
                it.write(("$record\n" + checksum(record) + "\n").toByteArray())
                it.fd.sync()
            }
            Files.move(temp.toPath(), journal.toPath(), ATOMIC_MOVE, REPLACE_EXISTING)
        } finally {
            temp.delete()
        }
    }
}
