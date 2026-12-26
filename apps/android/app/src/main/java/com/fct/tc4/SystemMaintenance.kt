// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4

import android.app.Application
import android.content.Context
import android.os.Process
import android.system.Os
import android.util.Log
import com.fct.tc4.ui.misc.Global
import com.fct.tc4.ui.misc.OmarchyDesktopShutdown
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import java.io.File
import java.io.RandomAccessFile
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS

enum class MaintenanceAction { BACKUP, UPGRADE, RESTORE }

data class MaintenanceState(
    val busy: Boolean = false, val action: MaintenanceAction? = null,
    val progress: String = "", val error: String? = null,
    val backupTime: Long = 0, val failed: Boolean = false, val undoFailedUpgrade: Boolean = false,
    val running: Boolean = false, val completed: Boolean = false
)

internal class MaintenanceFailure(val messageId: Int) : Exception()

/** One owner per app process. Rotation must not abort a tree swap or dpkg. */
object SystemMaintenance {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val current = MutableStateFlow(MaintenanceState())
    private lateinit var app: Context
    private lateinit var snapshots: SystemSnapshots
    private lateinit var tree: SystemTree
    private var documentUsers = 0
    private val lock = Any()
    private var editing = false
    @Volatile private var unsafe = false
    val blocked get() = current.value.busy || current.value.failed || unsafe

    fun initialize(application: Application) {
        if (Application.getProcessName() != application.packageName) return
        app = application
        tree = SystemTree(app, ::progress)
        snapshots = SystemSnapshots(app.dataDir, File(app.noBackupFilesDir, "system-snapshots"),
            tree::copy, tree::digest)
        try {
            if (tree.needsReconciliation() || snapshots.needsReconciliation()) {
                begin(null)
            } else {
                current.value = idle(snapshots.status())
            }
        } catch (_: Exception) {
            unsafe = true
            current.value = MaintenanceState(error = app.getString(R.string.maintenance_journal_error))
        }
    }

    private fun idle(status: SnapshotStatus) = MaintenanceState(
        backupTime = status.timestamp, failed = status.failed, undoFailedUpgrade = status.undoFailedUpgrade,
        running = OmarchyDesktopShutdown.hasSession
    )

    fun state(context: Context): StateFlow<MaintenanceState> {
        check(context.applicationContext === app)
        current.update { it.copy(running = OmarchyDesktopShutdown.hasSession) }
        return current
    }

    // Binder calls arrive off the main thread. Never hold a JVM monitor while
    // doing IO or waiting for a client in a different process.
    internal fun acquireDocumentAccess(): AutoCloseable? = synchronized(lock) {
        if (blocked || editing) return null
        documentUsers++
        var open = true
        AutoCloseable {
            synchronized(lock) {
                if (open) {
                    open = false
                    documentUsers--
                }
            }
        }
    }

    internal fun <T> writeConfig(code: String, write: () -> T): T? =
        if (code != "omarchy") write() else acquireDocumentAccess()?.use { write() }

    // Prevent import, deletion and a system operation from replacing the same directory.
    internal suspend fun <T> editingGuest(code: String, operation: suspend () -> T): T {
        if (code != "omarchy") return operation()
        synchronized(lock) {
            check(!blocked && !editing && documentUsers == 0) { app.getString(R.string.maintenance_busy) }
            editing = true
        }
        try {
            return operation()
        } finally {
            synchronized(lock) { editing = false }
        }
    }

    fun start(context: Context, action: MaintenanceAction) {
        check(context.applicationContext === app)
        begin(action)
    }

    private fun begin(action: MaintenanceAction?) {
        synchronized(lock) {
            val state = current.value
            if (state.busy || (state.failed && action != MaintenanceAction.RESTORE)) return
            if (editing || documentUsers != 0 || OmarchyDesktopShutdown.isStopping || unsafe) {
                current.value = state.copy(error = app.getString(if (unsafe)
                    R.string.maintenance_journal_error else R.string.maintenance_busy))
                return
            }
            current.value = state.copy(action = action, busy = true, completed = false,
                progress = app.getString(R.string.maintenance_preparing), error = null)
        }
        scope.launch {
            var error: Int? = null
            try {
                check("omarchy" in Global.installedContainers || action == null)
                if (OmarchyDesktopShutdown.hasSession) {
                    if (!OmarchyDesktopShutdown.hasOmarchySession) throw MaintenanceFailure(R.string.maintenance_not_idle)
                    withContext(Dispatchers.IO) {
                        if (guestProcesses(packagesOnly = true)) throw MaintenanceFailure(R.string.maintenance_not_idle)
                    }
                    OmarchyDesktopShutdown.stopForMaintenance()
                }
                withContext(Dispatchers.IO) { perform(action) }
            } catch (e: Exception) {
                Log.e("SystemMaintenance", "Operation $action stopped at ${current.value.progress}", e)
                error = (e as? MaintenanceFailure)?.messageId ?: R.string.maintenance_operation_error
            }
            val status = try {
                check(!tree.needsReconciliation())
                snapshots.status()
            } catch (_: Exception) {
                unsafe = true
                null
            }
            current.value = if (status == null) {
                MaintenanceState(error = app.getString(R.string.maintenance_journal_error))
            } else {
                val message = when (action) {
                    MaintenanceAction.BACKUP -> R.string.maintenance_backup_done
                    MaintenanceAction.UPGRADE -> R.string.maintenance_upgrade_done
                    MaintenanceAction.RESTORE -> R.string.maintenance_restore_done
                    null -> R.string.maintenance_done
                }
                idle(status).copy(action = action, completed = error == null,
                    progress = if (error == null) app.getString(message) else "",
                    error = error?.let { app.getString(it) })
            }
        }
    }

    private fun progress(id: Int) {
        current.update { it.copy(progress = app.getString(id)) }
    }

    private suspend fun perform(action: MaintenanceAction?) {
        RandomAccessFile(File(app.noBackupFilesDir, "system-maintenance.lock"), "rw").use { file ->
            val lease = file.channel.tryLock() ?: throw MaintenanceFailure(R.string.maintenance_not_idle)
            try {
                for (n in 0 until 20) {
                    if (!guestProcesses()) break
                    delay(250)
                }
                if (guestProcesses()) throw MaintenanceFailure(R.string.maintenance_not_idle)
                tree.reconcile()
                snapshots.reconcile()
                if (action == null) return
                val root = File(app.dataDir, "omarchy")
                if (action != MaintenanceAction.RESTORE &&
                    (!Files.isRegularFile(File(root, ".tiny.yaml").toPath(), NOFOLLOW_LINKS)
                     || !Files.isRegularFile(File(root, "var/lib/dpkg/status").toPath(), NOFOLLOW_LINKS))) {
                    throw MaintenanceFailure(R.string.maintenance_invalid_guest)
                }
                when (action) {
                    MaintenanceAction.BACKUP -> snapshots.backup()
                    MaintenanceAction.RESTORE -> snapshots.restore()
                    MaintenanceAction.UPGRADE -> {
                        val apt = SystemAptUpgrade(app)
                        try {
                            apt.preflight()
                        } catch (cause: Exception) {
                            throw MaintenanceFailure(R.string.maintenance_preflight_error).apply { initCause(cause) }
                        }
                        snapshots.upgrade {
                            apt.run { stage ->
                                progress(when (stage) {
                                    "update" -> R.string.maintenance_index
                                    "upgrade" -> R.string.maintenance_upgrading
                                    "verify" -> R.string.maintenance_audit
                                    else -> R.string.maintenance_preparing
                                })
                            }
                        }
                    }
                }
            } finally {
                lease.release()
            }
        }
    }

    /** Restrict process inspection to our Android UID, including detached PRoot children. */
    private fun guestProcesses(packagesOnly: Boolean = false): Boolean {
        val own = Process.myUid()
        val root = File(app.dataDir, "omarchy").absolutePath
        val proc = File("/proc").listFiles() ?: throw MaintenanceFailure(R.string.maintenance_not_idle)
        return proc.any { path ->
            val pid = path.name.toIntOrNull() ?: return@any false
            if (pid == Process.myPid() || runCatching { Os.stat(path.path).st_uid }.getOrNull() != own)
                return@any false
            val name = runCatching { File(path,"comm").readText().trim() }.getOrNull() ?: return@any false
            if (name in setOf("apt","apt-get","dpkg","dpkg-deb","unattended-upgr")) return@any true
            if (packagesOnly) return@any false
            val exe = runCatching { Os.readlink(File(path, "exe").path) }.getOrNull().orEmpty()
            val cwd = runCatching { Os.readlink(File(path, "cwd").path) }.getOrNull().orEmpty()
            name == "proot" || exe.substringAfterLast('/').startsWith("libproot") ||
                exe.startsWith("$root/") || cwd == root || cwd.startsWith("$root/")
        }
    }
}
