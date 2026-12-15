// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4.install

import android.content.Context
import com.fct.tc4.R
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.nio.file.StandardCopyOption.REPLACE_EXISTING
import java.util.concurrent.atomic.AtomicBoolean

enum class SetupPhase { IDLE, DOWNLOADING, IMPORTING, PAUSED, VERIFYING, INSTALLING, COMPLETE, FAILED }
data class DesktopSetupState(val phase: SetupPhase = SetupPhase.IDLE, val image: ImageSpec? = null,
    val downloaded: Long = 0, val message: String = "", val bytesPerSecond: Long = 0,
    val importUri: String? = null) {
    internal val needsDownloadRestart: Boolean get() = downloaded == 0L && importUri == null

    // state.json is sampled while downloading. The checkpoint is authoritative after an
    // interruption, a route change, or a failed final hash that discarded the body.
    internal inline fun recheckDownload(
        text: (Int) -> String,
        restored: Boolean = false,
        available: (ImageSpec) -> Long
    ): DesktopSetupState {
        if (image == null || (phase != SetupPhase.PAUSED && phase != SetupPhase.FAILED)) return this
        // A paused import can still reopen the document. A failed import must not trap
        // the retry button on an invalid URI or hide an earlier network checkpoint.
        if (phase == SetupPhase.PAUSED && importUri != null) {
            return if (restored) copy(message = text(R.string.omarchy_setup_interrupted)) else this
        }
        val bytes = try { available(image) } catch (_: java.io.IOException) { 0L }
        val checked = copy(downloaded = bytes, bytesPerSecond = 0, importUri = null)
        if (phase == SetupPhase.FAILED) return checked
        // Changing the route can hide a checkpoint or make it available again.
        return checked.copy(message = text(when {
            checked.needsDownloadRestart -> R.string.omarchy_setup_paused_restart
            restored -> R.string.omarchy_setup_interrupted
            else -> R.string.omarchy_setup_paused
        }))
    }
}

object InitialDesktopState {
    val running = AtomicBoolean(false)
    private val mutable = MutableStateFlow(DesktopSetupState())
    val state = mutable.asStateFlow()
    private var initialized = false
    private var lastSaved = 0L
    fun directory(context: Context) = File(context.filesDir, "initial-desktop").apply {
        require(!Files.isSymbolicLink(toPath()))
        if (!isDirectory) check(mkdirs())
    }
    @Synchronized fun load(context: Context) {
        if (initialized) return
        initialized = true
        val file = File(directory(context), "state.json")
        if (!Files.exists(file.toPath(), java.nio.file.LinkOption.NOFOLLOW_LINKS)) return
        try {
            check(!Files.isSymbolicLink(file.toPath()) && file.isFile && file.length() <= InitialImageCatalog.MAX_BYTES)
            val json = JSONObject(file.readText())
            val image = InitialImageCatalog.parse(json.getString("image")).single()
            var phase = SetupPhase.valueOf(json.getString("phase"))
            if (phase in setOf(SetupPhase.DOWNLOADING, SetupPhase.IMPORTING, SetupPhase.VERIFYING, SetupPhase.INSTALLING)) phase = SetupPhase.PAUSED
            if (phase == SetupPhase.COMPLETE && !File(context.dataDir, "omarchy").isDirectory) return
            mutable.value = DesktopSetupState(phase, image, json.optLong("downloaded").coerceIn(0, image.bytes),
                json.optString("message"),
                importUri = json.optString("importUri").takeIf { it.startsWith("content://") && it.length <= 16 * 1024 })
                .recheckDownload(context, restored = true)
        } catch (_: Exception) { mutable.value = DesktopSetupState(message = context.getString(R.string.omarchy_setup_state_unavailable)) }
    }
    private fun DesktopSetupState.recheckDownload(context: Context, restored: Boolean = false) =
        recheckDownload(context::getString, restored) { image ->
            ResumableImageDownloader(mirrorStore = DownloadMirrorStore(context))
                .partialBytes(image, File(directory(context), "downloads"))
        }
    @Synchronized fun refreshCheckpoint(context: Context) {
        mutable.value = mutable.value.recheckDownload(context)
    }
    @Synchronized fun update(context: Context, requested: DesktopSetupState, persist: Boolean = true) {
        val next = requested.recheckDownload(context)
        mutable.value = next
        val now = android.os.SystemClock.elapsedRealtime()
        if (!persist || (next.phase == SetupPhase.DOWNLOADING && now - lastSaved < 1000)) return
        lastSaved = now
        val image = next.image ?: run { File(directory(context), "state.json").delete(); return }
        val json = JSONObject().put("phase", next.phase.name).put("image", InitialImageCatalog.encode(listOf(image)))
            .put("downloaded", next.downloaded).put("message", next.message).put("importUri", next.importUri)
        val target = File(directory(context), "state.json")
        val temp = File(target.parentFile, "state.json.tmp")
        check(!Files.isSymbolicLink(target.toPath()) && !Files.isSymbolicLink(temp.toPath()))
        FileOutputStream(temp).use { it.write(json.toString().toByteArray()); it.fd.sync() }
        Files.move(temp.toPath(), target.toPath(), ATOMIC_MOVE, REPLACE_EXISTING)
    }
}
