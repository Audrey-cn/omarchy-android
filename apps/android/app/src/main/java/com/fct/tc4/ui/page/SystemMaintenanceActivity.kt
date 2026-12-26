// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4.ui.page

import android.app.Activity
import android.app.Dialog
import android.content.Intent
import android.content.res.ColorStateList
import android.os.Bundle
import android.view.WindowManager
import android.widget.Toast
import androidx.activity.addCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.isVisible
import androidx.fragment.app.DialogFragment
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.fct.tc4.MaintenanceAction
import com.fct.tc4.MaintenanceState
import com.fct.tc4.R
import com.fct.tc4.SystemMaintenance
import com.fct.tc4.databinding.ActivitySystemMaintenanceBinding
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import kotlinx.coroutines.launch
import java.text.DateFormat
import java.util.Date

class SystemMaintenanceActivity : AppCompatActivity() {
    companion object {
        private const val CONFIRM = "maintenance-confirm"

        fun open(activity: Activity) {
            activity.startActivity(Intent(activity, SystemMaintenanceActivity::class.java).apply {
                addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            })
        }
    }

    private lateinit var binding: ActivitySystemMaintenanceBinding
    // Asking the controller for the flow also refreshes desktop ownership on re-entry.
    private val states get() = SystemMaintenance.state(applicationContext)
    private var normalRestoreTint: ColorStateList? = null
    private var normalRestoreText: ColorStateList? = null
    private var lastBusy = false
    private val blockBack by lazy {
        onBackPressedDispatcher.addCallback(this, enabled = false) {
            Toast.makeText(this@SystemMaintenanceActivity, R.string.maintenance_busy, Toast.LENGTH_SHORT).show()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivitySystemMaintenanceBinding.inflate(layoutInflater)
        setContentView(binding.root)
        ViewCompat.setOnApplyWindowInsetsListener(binding.root) { view, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }
        normalRestoreTint = binding.maintenanceRestore.backgroundTintList
        normalRestoreText = binding.maintenanceRestore.textColors
        binding.maintenanceBack.setOnClickListener { if (!states.value.busy) finish() }
        binding.maintenanceBackup.setOnClickListener { ask(MaintenanceAction.BACKUP) }
        binding.maintenanceUpgrade.setOnClickListener { ask(MaintenanceAction.UPGRADE) }
        binding.maintenanceRestore.setOnClickListener { ask(MaintenanceAction.RESTORE) }
        render(states.value)
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                states.collect { render(it) }
            }
        }
    }

    private fun date(time: Long) = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT)
        .format(Date(time))

    private fun allowed(action: MaintenanceAction, state: MaintenanceState): Boolean =
        !state.busy && when (action) {
            MaintenanceAction.RESTORE -> state.backupTime > 0
            else -> !state.failed
        }

    private fun status(state: MaintenanceState): String = when {
        state.busy -> state.progress.ifBlank { getString(R.string.maintenance_busy) }
        state.failed && state.backupTime > 0 -> getString(R.string.maintenance_failed)
        state.failed || !state.error.isNullOrBlank() -> getString(R.string.maintenance_error_title)
        state.completed -> state.progress.ifBlank { getString(R.string.maintenance_done) }
        state.running -> getString(R.string.maintenance_running)
        else -> getString(R.string.maintenance_scope)
    }

    private fun render(state: MaintenanceState) = with(binding) {
        if (state.busy) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        blockBack.isEnabled = state.busy
        maintenanceBack.isEnabled = !state.busy
        maintenanceProgress.isVisible = state.busy
        maintenanceBackup.isEnabled = allowed(MaintenanceAction.BACKUP, state)
        maintenanceUpgrade.isEnabled = allowed(MaintenanceAction.UPGRADE, state)
        maintenanceRestore.isEnabled = allowed(MaintenanceAction.RESTORE, state)
        maintenanceUndoHint.isVisible = state.backupTime > 0
        maintenanceUndoHint.setText(if (state.undoFailedUpgrade) R.string.maintenance_incomplete_hint
            else R.string.maintenance_undo_hint)
        maintenanceBackupTime.text = if (state.backupTime > 0) date(state.backupTime)
            else getString(R.string.maintenance_none)
        val failed = !state.busy && (state.failed || !state.error.isNullOrBlank())
        val urgent = state.failed && maintenanceRestore.isEnabled
        maintenanceStatus.text = status(state)
        maintenanceStatus.setTextColor(getColor(when {
            failed -> R.color.omarchy_error
            state.completed && !state.busy -> R.color.omarchy_secondary
            else -> R.color.omarchy_on_surface_variant
        }))
        maintenanceError.text = state.error
        maintenanceError.isVisible = !state.busy && !state.error.isNullOrBlank()
        maintenanceCard.strokeColor = getColor(if (urgent) R.color.omarchy_error else R.color.omarchy_outline)
        maintenanceRestore.setText(when {
            urgent -> R.string.maintenance_restore_now
            state.undoFailedUpgrade -> R.string.maintenance_undo_restore
            else -> R.string.maintenance_restore
        })
        maintenanceRestore.backgroundTintList = if (urgent) ColorStateList.valueOf(getColor(R.color.omarchy_primary))
            else normalRestoreTint
        if (urgent) maintenanceRestore.setTextColor(getColor(R.color.omarchy_on_primary))
        else normalRestoreText?.let { maintenanceRestore.setTextColor(it) }
        if (lastBusy != state.busy) maintenanceScroll.scrollTo(0, 0)
        lastBusy = state.busy
    }

    private fun ask(action: MaintenanceAction) {
        val manager = supportFragmentManager
        if (!allowed(action, states.value) || manager.isStateSaved || manager.findFragmentByTag(CONFIRM) != null) return
        Confirmation().apply {
            arguments = Bundle().apply { putString("action", action.name) }
        }.showNow(manager, CONFIRM)
    }

    // FragmentManager restores the prompt on rotation. Only the positive click starts a job.
    class Confirmation : DialogFragment() {
        override fun onCreateDialog(savedInstanceState: Bundle?): Dialog {
            val screen = requireActivity() as SystemMaintenanceActivity
            val action = MaintenanceAction.valueOf(requireNotNull(requireArguments().getString("action")))
            val snapshot = screen.states.value
            val title = when (action) {
                MaintenanceAction.BACKUP -> R.string.maintenance_backup
                MaintenanceAction.UPGRADE -> R.string.maintenance_upgrade
                MaintenanceAction.RESTORE -> if (snapshot.undoFailedUpgrade) R.string.maintenance_undo_restore
                    else R.string.maintenance_restore
            }
            val details = when (action) {
                MaintenanceAction.BACKUP -> getString(R.string.maintenance_confirm_backup)
                MaintenanceAction.UPGRADE -> getString(R.string.maintenance_confirm_upgrade)
                MaintenanceAction.RESTORE -> getString(
                    if (snapshot.undoFailedUpgrade) R.string.maintenance_confirm_undo else R.string.maintenance_confirm_restore,
                    screen.date(snapshot.backupTime))
            }
            val warning = if (snapshot.running) getString(R.string.maintenance_running) + "\n\n" else ""
            return MaterialAlertDialogBuilder(screen)
                .setTitle(title)
                .setMessage(warning + details)
                .setNegativeButton(R.string.tc4_btn_cancel, null)
                .setPositiveButton(title) { _, _ ->
                    val now = screen.states.value
                    if (!screen.allowed(action, now) || now.backupTime != snapshot.backupTime ||
                        now.undoFailedUpgrade != snapshot.undoFailedUpgrade ||
                        (now.running && !snapshot.running)) {
                        Toast.makeText(screen, R.string.maintenance_changed, Toast.LENGTH_LONG).show()
                    } else {
                        SystemMaintenance.start(screen, action)
                        screen.render(screen.states.value)
                    }
                }.create()
        }
    }
}
