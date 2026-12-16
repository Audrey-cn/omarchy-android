// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4.ui.misc

import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/** Main-thread owner gate for unexpected X server process disconnects. */
internal class XServerRecoveryCoordinator(
    private val scope: CoroutineScope,
    private val reportError: (Throwable) -> Unit = {}
) {
    private data class Session(val owner: Any, val recover: suspend () -> Unit)
    private var session: Session? = null
    private var pending: Job? = null

    fun register(owner: Any, recover: suspend () -> Unit) {
        pending?.cancel()
        pending = null
        session = Session(owner, recover)
    }

    fun release(owner: Any) {
        if (session?.owner !== owner) return
        session = null
        pending?.cancel()
        pending = null
    }

    fun request(): Job? {
        val target = session ?: return null
        if (pending?.isActive == true) return pending
        return scope.launch {
            try {
                target.recover()
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                reportError(error)
            } catch (error: LinkageError) {
                reportError(error)
            }
        }.also { pending = it }
    }
}

internal object OmarchyXServerRecovery {
    private val coordinator = XServerRecoveryCoordinator(
        CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    ) { Log.w("OmarchyX11Recovery", "X server recovery failed", it) }

    fun register(owner: Any, recover: suspend () -> Unit) = coordinator.register(owner, recover)
    fun release(owner: Any) = coordinator.release(owner)
    fun request() = coordinator.request()
}
