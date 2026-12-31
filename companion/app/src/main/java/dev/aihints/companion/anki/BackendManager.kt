package dev.aihints.companion.anki

import android.content.Context
import dev.aihints.companion.core.AppLog
import dev.aihints.companion.core.Prefs

/**
 * Chooses the live backend and remembers why it is unavailable.
 *
 * Availability is re-checked lazily: AnkiDroid closes its collection whenever
 * the app is backgrounded, so a cached "connected" answer goes stale quickly.
 */
class BackendManager(
    context: Context,
    private val prefs: Prefs,
) {

    private val provider = ContentProviderPort(context.applicationContext)
    private val ankiConnect = AnkiConnectPort { prefs.ankiConnectUrl }

    private data class Snapshot(
        val port: AnkiPort? = null,
        val status: BackendStatus = BackendStatus(),
        val checkedAt: Long = 0L,
    )

    @Volatile
    private var snapshot = Snapshot()

    fun port(): AnkiPort? {
        val current = snapshot
        if (System.currentTimeMillis() - current.checkedAt < CACHE_MS) return current.port
        return refresh()
    }

    fun status(): BackendStatus {
        val current = snapshot
        if (System.currentTimeMillis() - current.checkedAt < CACHE_MS) return current.status
        refresh()
        return snapshot.status
    }

    fun invalidate() {
        snapshot = Snapshot()
    }

    @Synchronized
    fun refresh(): AnkiPort? {
        val mode = prefs.backendMode
        val candidates = when (mode) {
            "provider" -> listOf(provider)
            "ankiconnect" -> listOf(ankiConnect)
            else -> listOf(provider, ankiConnect)
        }
        for (candidate in candidates) {
            try {
                if (candidate.isAvailable()) {
                    val now = System.currentTimeMillis()
                    snapshot = Snapshot(
                        port = candidate,
                        status = BackendStatus(
                            backend = candidate.id,
                            label = candidate.label,
                            available = true,
                            reason = "",
                            capabilities = candidate.capabilities(),
                            checkedAt = now,
                        ),
                        checkedAt = now,
                    )
                    return candidate
                }
            } catch (e: Exception) {
                AppLog.d("Backend ${candidate.id} check failed: ${e.javaClass.simpleName}")
            }
        }
        val reason = when (mode) {
            "provider" -> "AnkiDroid API not available. Enable Settings → Advanced → Allow external API access."
            "ankiconnect" -> "AnkiConnect not reachable at ${prefs.ankiConnectUrl}."
            else -> "Neither the AnkiDroid API nor AnkiConnect is reachable."
        }
        val now = System.currentTimeMillis()
        snapshot = Snapshot(
            port = null,
            status = BackendStatus(
                backend = "none",
                label = "Not connected",
                available = false,
                reason = reason,
                checkedAt = now,
            ),
            checkedAt = now,
        )
        return null
    }

    companion object {
        private const val CACHE_MS = 3_000L
    }
}
