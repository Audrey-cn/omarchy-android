// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4.ui.misc

import android.app.ActivityManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.fct.tc4.ui.page.DesktopSetupActivity
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith

/** An opt-in service lifecycle probe against the separate acceptance app, with no guest install. */
@RunWith(AndroidJUnit4::class)
class DesktopResidencyDeviceTest {
    private fun waitFor(message: String, predicate: () -> Boolean) {
        val deadline = SystemClock.elapsedRealtime() + 10_000
        while (SystemClock.elapsedRealtime() < deadline) {
            if (predicate()) return
            SystemClock.sleep(200)
        }
        assertTrue(message, predicate())
    }

    @Test fun userVisibleDesktopUsesItsOwnForegroundServiceTypeAndCanStop() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        assumeTrue(InstrumentationRegistry.getArguments().getString("desktopResidencyAcceptance") == "true")
        val context = instrumentation.targetContext
        assertEquals("com.omarchy.android.acceptance", context.packageName)
        val component = ComponentName(context, OmarchyKeepAliveService::class.java)
        val intent = Intent().setComponent(component)
        val manager = context.getSystemService(ActivityManager::class.java)
        @Suppress("DEPRECATION")
        fun foreground() = manager.getRunningServices(Int.MAX_VALUE).any { it.service == component && it.foreground }
        val serviceInfo = context.packageManager.getServiceInfo(component, 0)
        val expectedType = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            else if (Build.VERSION.SDK_INT >= 29) ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC else 0
        if (Build.VERSION.SDK_INT >= 29) assertTrue(serviceInfo.foregroundServiceType and expectedType != 0)
        assertFalse("Start only with a fresh isolated service", foreground())
        ActivityScenario.launch(DesktopSetupActivity::class.java).use { scenario ->
            try {
                scenario.onActivity { activity -> activity.startForegroundService(intent) }
                waitFor("Desktop foreground service failed to start") { foreground() }
                if (Build.VERSION.SDK_INT >= 29) {
                    val dump = ParcelFileDescriptor.AutoCloseInputStream(
                        instrumentation.uiAutomation.executeShellCommand("dumpsys activity services ${component.flattenToShortString()}")
                    ).bufferedReader().use { it.readText() }
                    val expectedHex = "0x${expectedType.toString(16).padStart(8, '0')}"
                    assertTrue("Actual running foreground service type must be $expectedHex",
                        Regex("isForeground=true[^\\n]*types=${expectedHex}(?:\\s|$)").containsMatchIn(dump))
                }
                scenario.moveToState(androidx.lifecycle.Lifecycle.State.CREATED)
                SystemClock.sleep(3000)
                assertTrue("Background desktop residency stopped unexpectedly", foreground())
            } finally {
                context.stopService(intent)
                waitFor("Desktop foreground service did not stop") { !foreground() }
            }
        }
    }
}
