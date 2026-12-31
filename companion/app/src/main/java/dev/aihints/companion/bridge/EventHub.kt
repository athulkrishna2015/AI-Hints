package dev.aihints.companion.bridge

import org.json.JSONObject
import java.util.ArrayDeque
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArraySet

/**
 * Fan-out of Python events to reviewer WebViews, keyed by note id.
 *
 * Events are also replayed for a few seconds so a WebView that connects a
 * moment after generation starts still shows the spinner.
 */
class EventHub {

    private val listeners = ConcurrentHashMap<Long, CopyOnWriteArraySet<ArrayBlockingQueue<String>>>()
    private val recent = ConcurrentHashMap<Long, ArrayDeque<Pair<Long, String>>>()
    @Volatile
    private var lastPruneAt = 0L

    fun subscribe(nid: Long): ArrayBlockingQueue<String> {
        val queue = ArrayBlockingQueue<String>(64)
        listeners.compute(nid) { _, existing ->
            (existing ?: CopyOnWriteArraySet()).apply { add(queue) }
        }
        val cutoff = System.currentTimeMillis() - REPLAY_MS
        recent.computeIfPresent(nid) { _, ring ->
            val snapshot = synchronized(ring) { ring.toList() }
            snapshot.forEach { (at, json) ->
                if (at >= cutoff) queue.offer(json)
            }
            ring
        }
        return queue
    }

    fun unsubscribe(nid: Long, queue: ArrayBlockingQueue<String>) {
        listeners.computeIfPresent(nid) { _, set ->
            set.remove(queue)
            if (set.isEmpty()) null else set
        }
    }

    fun publish(json: String) {
        val nid = try {
            JSONObject(json).optLong("nid", 0L)
        } catch (e: Exception) {
            0L
        }
        val now = System.currentTimeMillis()
        recent.compute(nid) { _, existing ->
            val ring = existing ?: ArrayDeque()
            synchronized(ring) {
                ring.addLast(now to json)
                while (ring.size > REPLAY_COUNT) ring.removeFirst()
            }
            ring
        }
        if (recent.size > 256 && now - lastPruneAt >= 1_000L) {
            lastPruneAt = now
            val cutoff = now - REPLAY_MS
            for (key in recent.keys) {
                recent.computeIfPresent(key) { _, entries ->
                    val stale = synchronized(entries) {
                        val last = entries.peekLast()
                        last == null || last.first < cutoff
                    }
                    if (stale) null else entries
                }
            }
        }
        listeners[nid]?.forEach { queue ->
            if (!queue.offer(json)) {
                queue.poll()
                queue.offer(json)
            }
        }
    }

    companion object {
        private const val REPLAY_COUNT = 6
        private const val REPLAY_MS = 15_000L
    }
}
