// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4

import android.app.Application
import android.content.Intent
import android.os.FileObserver
import android.os.Handler
import android.os.Looper
import com.fct.tc4.ui.misc.Global
import com.fct.tc4.ui.page.SystemMaintenanceActivity
import java.io.File
import java.nio.file.Files

/** A guest can request the confirmation screen, never authorize an upgrade. */
internal object SystemUpdateRequest {
    @Volatile var menuSession: String? = null
        private set
    private var observer: FileObserver? = null

    fun install(app: Application): String {
        val dir = Files.createTempDirectory(File(app.filesDir, "tmp").apply { mkdirs() }.toPath(), "system-").toFile()
        val guest = "/tmp/${dir.name}"
        val launcher = File(dir, "apt-get")
        app.assets.open("omarchy-apt-request.sh").use { input ->
            launcher.outputStream().use { input.copyTo(it) }
        }
        check(launcher.setExecutable(true, true))
        observer?.stopWatching()
        @Suppress("DEPRECATION")
        val watch = object : FileObserver(dir.path, FileObserver.CLOSE_WRITE) {
            override fun onEvent(event: Int, path: String?) {
                if (path != "request" && path?.matches(Regex("request-[0-9]+")) != true) return
                Handler(Looper.getMainLooper()).post {
                    if (observer !== this || !Global.x11SessionActive || SystemMaintenance.blocked) return@post
                    app.startActivity(Intent(app, SystemMaintenanceActivity::class.java)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
                }
            }
        }
        // A fresh marker lets an upgraded guest detect support without guessing by version.
        File(dir, "menu-v1").createNewFile()
        menuSession = dir.name
        observer = watch
        watch.startWatching()
        return "export OMARCHY_ANDROID_UPDATES=$guest PATH=$guest:\$PATH"
    }
}
