package com.fct.tc4.ui.misc

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.cancel
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class XServerRecoveryCoordinatorTest {
    @Test fun disconnectsAreCoalescedAndRecoveryCanRunAgainAfterCompletion() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        val coordinator = XServerRecoveryCoordinator(scope)
        val releaseFirst = CompletableDeferred<Unit>()
        var attempts = 0
        coordinator.register(Any()) {
            attempts++
            if (attempts == 1) releaseFirst.await()
        }
        val first = coordinator.request()!!
        assertSame(first, coordinator.request())
        assertEquals(1, attempts)
        releaseFirst.complete(Unit)
        first.join()
        coordinator.request()!!.join()
        assertEquals(2, attempts)
        scope.cancel()
    }

    @Test fun releaseCancelsPendingRecoveryAndAnOldOwnerCannotReleaseTheNewOne() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        val coordinator = XServerRecoveryCoordinator(scope)
        val old = Any()
        val new = Any()
        val started = CompletableDeferred<Unit>()
        val cancelled = CompletableDeferred<Unit>()
        var newAttempts = 0
        coordinator.register(old) {
            started.complete(Unit)
            try { awaitCancellation() } finally { cancelled.complete(Unit) }
        }
        coordinator.request()!!
        started.await()
        coordinator.register(new) { newAttempts++ }
        cancelled.await()
        coordinator.release(old)
        coordinator.request()!!.join()
        assertEquals(1, newAttempts)
        coordinator.release(new)
        assertNull(coordinator.request())
        scope.cancel()
    }

    @Test fun aFailedRecoveryIsReportedAndTheNextDisconnectCanRetry() = runBlocking {
        val errors = mutableListOf<Throwable>()
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        val coordinator = XServerRecoveryCoordinator(scope, errors::add)
        var attempts = 0
        coordinator.register(Any()) {
            attempts++
            if (attempts == 1) throw IllegalStateException("restart failed")
        }
        coordinator.request()!!.join()
        assertEquals(1, errors.size)
        coordinator.request()!!.join()
        assertEquals(2, attempts)
        scope.cancel()
    }
}
