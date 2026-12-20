// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4.ui.misc

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.ServiceConnection
import android.content.pm.ServiceInfo
import android.os.BatteryManager
import android.os.Build
import android.os.IBinder
import android.util.Log
import com.fct.tc4.R
import com.termux.x11.CmdEntryPointService
import com.termux.x11.MainActivity
import org.json.JSONObject
import java.io.File

/** Keeps the active container visible to Android while its desktop is in the background. */
class OmarchyKeepAliveService : Service() {
    companion object {
        const val ACTION_STOP_DESKTOP = "com.omarchy.android.action.STOP_DESKTOP"
        private const val CHANNEL = "omarchy-desktop-session"
        private const val NOTICE = 2402
    }

    private var xserverBound = false
    private var batteryRegistered = false
    private val batteryReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            publishBatteryStatus(intent)
        }
    }
    private val xserverConnection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, service: IBinder?) {}
        override fun onServiceDisconnected(name: ComponentName?) {
            Log.w("OmarchyKeepAlive", "X server process disconnected; requesting recovery")
            OmarchyXServerRecovery.request()
        }
        override fun onBindingDied(name: ComponentName?) {
            Log.w("OmarchyKeepAlive", "X server binding died; rebinding and requesting recovery")
            releaseXServerBinding()
            bindXServer()
            OmarchyXServerRecovery.request()
        }
        // CmdEntryPointService deliberately supplies no binder. Keep the binding
        // until onDestroy: it exists to protect the separate :xserver process.
        override fun onNullBinding(name: ComponentName?) {}
    }

    override fun onCreate() {
        super.onCreate()
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL, getString(R.string.omarchy_keep_alive_channel), NotificationManager.IMPORTANCE_LOW).apply {
                setSound(null, null)
                enableVibration(false)
                setShowBadge(false)
            }
        )
        val returnIntent = Intent(this, MainActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)
        }
        val stopIntent = PendingIntent.getService(this, 1,
            Intent(this, OmarchyKeepAliveService::class.java).setAction(ACTION_STOP_DESKTOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val notice = Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_launcher_monochrome)
            .setContentTitle(getString(R.string.omarchy_keep_alive_title))
            .setContentText(getString(R.string.omarchy_keep_alive_text))
            .setStyle(Notification.BigTextStyle().bigText(getString(R.string.omarchy_keep_alive_text)))
            .setContentIntent(PendingIntent.getActivity(this, 0, returnIntent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
            .addAction(Notification.Action.Builder(null, getString(R.string.omarchy_stop_desktop), stopIntent).build())
            .setCategory(Notification.CATEGORY_SERVICE)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setShowWhen(false)
            .build()
        // An interactive Linux session is not a data transfer. Android 14+ has
        // a dedicated special-use declaration for this user-visible workload.
        // Older versions retain the existing dataSync compatibility path.
        try {
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(NOTICE, notice, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
            } else if (Build.VERSION.SDK_INT >= 29) {
                startForeground(NOTICE, notice, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
            } else {
                startForeground(NOTICE, notice)
            }
        } catch (error: RuntimeException) {
            Log.w("OmarchyKeepAlive", "Background residency unavailable", error)
            stopSelf()
            return
        }
        OmarchyDesktopShutdown.serviceStarted(this)
        registerBatteryBridge()
        bindXServer()
    }

    private fun bindXServer() {
        if (xserverBound) return
        try {
            xserverBound = bindService(
                Intent(this, CmdEntryPointService::class.java),
                xserverConnection, BIND_AUTO_CREATE or BIND_IMPORTANT
            )
        } catch (error: RuntimeException) {
            Log.w("OmarchyKeepAlive", "X server priority binding unavailable", error)
        }
    }

    // The container's ViewModel owns this service. A process restart must not
    // recreate a notification that claims a dead desktop is still running.
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP_DESKTOP) OmarchyDesktopShutdown.requestStop()
        return START_NOT_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onTimeout(startId: Int, fgsType: Int) {
        Log.w("OmarchyKeepAlive", "Android ended the desktop residency time budget")
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    internal fun stopForDesktopShutdown() {
        releaseXServerBinding()
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun releaseXServerBinding() {
        if (xserverBound) {
            xserverBound = false
            try { unbindService(xserverConnection) }
            catch (error: RuntimeException) { Log.w("OmarchyKeepAlive", "X server unbind failed", error) }
        }
    }

    private fun registerBatteryBridge() {
        if (batteryRegistered) return
        try {
            val sticky = registerReceiver(batteryReceiver, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
            batteryRegistered = true
            publishBatteryStatus(sticky)
        } catch (error: RuntimeException) {
            Log.w("OmarchyKeepAlive", "Battery bridge unavailable", error)
        }
    }

    private fun unregisterBatteryBridge() {
        if (!batteryRegistered) return
        batteryRegistered = false
        try {
            unregisterReceiver(batteryReceiver)
        } catch (error: RuntimeException) {
            Log.w("OmarchyKeepAlive", "Battery bridge unregister failed", error)
        }
    }

    private fun publishBatteryStatus(intent: Intent?) {
        val rawLevel = intent?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val rawScale = intent?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
        if (rawLevel < 0 || rawScale <= 0) return
        val percent = ((rawLevel * 100) / rawScale).coerceIn(0, 100)
        val status = intent?.getIntExtra(BatteryManager.EXTRA_STATUS, -1) ?: -1
        val charging = status == BatteryManager.BATTERY_STATUS_CHARGING ||
            status == BatteryManager.BATTERY_STATUS_FULL
        try {
            val tmpDir = File(filesDir, "tmp")
            if (!tmpDir.exists()) tmpDir.mkdirs()
            val target = File(tmpDir, "omarchy-host-status.json")
            val payload = if (target.isFile) {
                try { JSONObject(target.readText()) } catch (_: Exception) { JSONObject() }
            } else {
                JSONObject()
            }
            payload.put("battery_level", percent)
            payload.put("battery_charging", charging)
            payload.put("battery_ts", System.currentTimeMillis() / 1000L)
            val staged = File(tmpDir, ".omarchy-host-status.json.tmp")
            staged.writeText(payload.toString())
            if (!staged.renameTo(target)) {
                target.writeText(payload.toString())
                staged.delete()
            }
        } catch (error: Exception) {
            Log.w("OmarchyKeepAlive", "Failed to publish host battery status", error)
        }
    }

    override fun onDestroy() {
        OmarchyDesktopShutdown.serviceStopped(this)
        unregisterBatteryBridge()
        releaseXServerBinding()
        stopForeground(STOP_FOREGROUND_REMOVE)
        super.onDestroy()
    }
}
