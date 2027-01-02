package dev.aihints.companion.bridge

import android.content.Context
import android.content.Intent
import dev.aihints.companion.MainActivity
import dev.aihints.companion.anki.BackendManager
import dev.aihints.companion.core.AppLog
import dev.aihints.companion.python.PyEngine
import fi.iki.elonen.NanoHTTPD
import org.json.JSONException
import org.json.JSONObject
import java.io.PipedInputStream
import java.io.PipedOutputStream
import java.net.URI
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/**
 * Local HTTP surface for the reviewer WebView.
 *
 * Bound to 127.0.0.1 only, and every request except the two script files
 * must present the per-install secret embedded in the card-template script
 * URL. Loopback alone is not authentication: any web page in the phone
 * browser can reach 127.0.0.1 (a sandboxed iframe even sends
 * `Origin: null`), but it cannot read the user's templates to learn the
 * secret. The Origin check stays as defence in depth.
 */
class BridgeServer(
    private val context: Context,
    private val port: Int,
    private val hub: EventHub,
    private val backend: BackendManager,
    private val py: PyEngine,
    private val secret: String,
) : NanoHTTPD("127.0.0.1", port) {

    private val activeSse = ConcurrentHashMap.newKeySet<Pair<Thread, PipedOutputStream>>()
    private val assetCache = ConcurrentHashMap<String, ByteArray>()

    override fun stop() {
        activeSse.toList().forEach { (worker, stream) ->
            worker.interrupt()
            try { stream.close() } catch (_: Exception) {}
        }
        activeSse.clear()
        super.stop()
    }

    override fun serve(session: IHTTPSession): Response {
        val origin = session.headers["origin"]
        val path = session.uri.substringBefore('?')

        val hostHeader = session.headers["host"]
        if (hostHeader != null && !isLoopbackHost(hostHeader)) {
            AppLog.w("Rejected bridge request with non-loopback Host: $hostHeader")
            return newFixedLengthResponse(Response.Status.FORBIDDEN, "application/json; charset=utf-8", """{"ok":false,"error":"forbidden"}""")
        }
        if (session.method == Method.OPTIONS) {
            return preflight(session, origin)
        }
        // The two script files are the only unauthenticated surface: the
        // template loads bridge.js with the secret in its URL, and the
        // renderer carries no data. Everything else needs the secret,
        // presented as a header (fetch) or query parameter (EventSource
        // cannot set headers).
        val isScript = session.method == Method.GET && (path == "/bridge.js" || path == "/template.js")
        if (!isScript) {
            val presented = session.headers["x-ai-hints-token"]
                ?: session.parameters["t"]?.firstOrNull()
            if (!isAuthorized(presented, secret)) {
                AppLog.w("Rejected bridge request without valid secret: $path")
                return newFixedLengthResponse(Response.Status.FORBIDDEN, "application/json; charset=utf-8", """{"ok":false,"error":"forbidden"}""")
            }
            if (origin != null && !isLoopback(origin)) {
                AppLog.w("Rejected bridge request from origin $origin")
                return newFixedLengthResponse(Response.Status.FORBIDDEN, "application/json; charset=utf-8", """{"ok":false,"error":"forbidden"}""")
            }
            if (session.method == Method.POST && !isJsonContentType(session.headers["content-type"])) {
                // A cross-origin page can only send "simple" content types
                // without a preflight; requiring JSON closes that path too.
                AppLog.w("Rejected bridge POST with content-type ${session.headers["content-type"]}")
                return newFixedLengthResponse(Response.Status.FORBIDDEN, "application/json; charset=utf-8", """{"ok":false,"error":"forbidden"}""")
            }
        }

        return try {
            when {
                path == "/health" && session.method == Method.GET -> health(session, origin)
                path == "/open-app" && session.method == Method.POST -> openApp(session, origin, "")
                path == "/bridge.js" && session.method == Method.GET -> asset(session, origin, "ai_hints_bridge.js")
                path == "/template.js" && session.method == Method.GET -> asset(session, origin, "_ai_hints_template.js")
                path == "/resolve" && session.method == Method.POST -> resolve(session, origin)
                path == "/card_identity" && session.method == Method.POST -> cardIdentity(session, origin)
                path == "/state" && session.method == Method.POST -> state(session, origin)
                path == "/cmd" && session.method == Method.POST -> command(session, origin)
                path == "/events" && session.method == Method.GET -> events(session, origin)
                else -> text(session, Response.Status.NOT_FOUND, "not found", origin)
            }
        } catch (e: PayloadTooLargeException) {
            text(
                session,
                STATUS_PAYLOAD_TOO_LARGE,
                JSONObject().put("ok", false).put("error", e.message ?: "payload too large").toString(),
                origin,
            )
        } catch (e: BadRequestException) {
            text(
                session,
                Response.Status.BAD_REQUEST,
                JSONObject().put("ok", false).put("error", e.message ?: "bad request").toString(),
                origin,
            )
        } catch (e: JSONException) {
            text(session, Response.Status.BAD_REQUEST, """{"ok":false,"error":"bad json"}""", origin)
        } catch (e: Exception) {
            AppLog.e("Bridge error on $path", e)
            text(session, Response.Status.INTERNAL_ERROR, """{"ok":false,"error":"internal"}""", origin)
        }
    }

    // --------------------------------------------------------------- handlers
    private fun health(session: IHTTPSession, origin: String?): Response {
        val status = backend.status()
        val body = JSONObject()
            .put("ok", true)
            .put("port", port)
            .put("addonVersion", py.addonVersion)
            .put("pythonReady", py.ready)
            .put("backend", JSONObject()
                .put("id", status.backend)
                .put("label", status.label)
                .put("available", status.available)
                .put("reason", status.reason))
            .toString()
        return text(session, Response.Status.OK, body, origin)
    }

    private fun state(session: IHTTPSession, origin: String?): Response {
        val payload = JSONObject(body(session))
        val nid = requiredLong(payload, "nid", minValue = 0L, missingError = "nid required")
        val ord = optionalNonNegativeInt(payload, "ord", default = 0)
        val isAnswer = optionalBoolean(payload, "isAnswer", default = false)
        val deck = optionalString(payload, "deck", default = "")
        val result = py.call("state", nid, ord, isAnswer, deck)
        return text(session, Response.Status.OK, result, origin)
    }

    private fun resolve(session: IHTTPSession, origin: String?): Response {
        val payload = JSONObject(body(session))
        val req = parseResolveRequest(payload)
        val result = py.call("resolve_card", req.deck, req.noteType, req.text, req.ord)
        val parsed = try { JSONObject(result) } catch (_: Exception) { null }
        AppLog.d("resolve_card ord=${req.ord} -> ok=${parsed?.optBoolean("ok")} nid=${parsed?.optLong("nid", 0L)}")
        return text(session, Response.Status.OK, result, origin)
    }

    private fun cardIdentity(session: IHTTPSession, origin: String?): Response {
        val cid = requiredLong(JSONObject(body(session)), "cid", minValue = 1L, missingError = "cid required")
        return text(session, Response.Status.OK, py.call("resolve_card_id", cid), origin)
    }

    // No /install-templates endpoint: template installation is an app-only
    // action (AppViewModel calls the Python engine directly, behind the
    // in-app confirmation), never something a reviewer page can trigger.

    private fun command(session: IHTTPSession, origin: String?): Response {
        val payload = JSONObject(body(session))
        val nid = requiredLong(payload, "nid", minValue = 0L, missingError = "nid required")
        val ord = optionalNonNegativeInt(payload, "ord", default = 0)
        val command = payload.optJSONObject("command") ?: payload
        if (command.optString("action") == "open_app") {
            return openApp(session, origin, command.optString("tab", ""))
        }
        // Non-object commands (e.g. a raw JSON string) go to Python verbatim
        // so it can report "bad command" instead of a misleading empty action.
        val commandJson = payload.optJSONObject("command")?.toString()
            ?: payload.optString("command").takeIf { it.isNotBlank() }
            ?: command.toString()
        val result = py.call("command", nid, ord, commandJson)
        return text(session, Response.Status.OK, result, origin)
    }

    /**
     * The reviewer's "App…" button. A WebView in another app cannot start this
     * activity directly, so the bridge (a foreground service) does it on its
     * behalf. If Android blocks the background activity launch, the persistent
     * notification remains the fallback.
     */
    private fun openApp(session: IHTTPSession, origin: String?, tab: String): Response {
        return try {
            val intent = Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            if (tab.isNotBlank()) intent.putExtra(MainActivity.EXTRA_TAB, tab)
            context.startActivity(intent)
            text(session, Response.Status.OK, """{"ok":true}""", origin)
        } catch (e: Exception) {
            AppLog.w("Could not open app from reviewer: ${e.message}")
            text(
                session,
                Response.Status.CONFLICT,
                """{"ok":false,"error":"open the AI-Hints app from the notification"}""",
                origin,
            )
        }
    }

    private fun events(session: IHTTPSession, origin: String?): Response {
        val rawNid = session.parameters["nid"]?.firstOrNull()
        val nid = if (rawNid.isNullOrBlank()) {
            0L
        } else {
            val parsed = rawNid.toLongOrNull()
            if (parsed == null || parsed < 0L) {
                throw BadRequestException("invalid field: nid")
            }
            parsed
        }
        if (activeSse.size >= MAX_SSE_CONNECTIONS) {
            return text(
                session,
                STATUS_TOO_MANY_REQUESTS,
                """{"ok":false,"error":"too many event streams"}""",
                origin,
            )
        }
        val queue: ArrayBlockingQueue<String> = hub.subscribe(nid)
        val out = PipedOutputStream()
        val input = PipedInputStream(out, 16 * 1024)
        lateinit var entry: Pair<Thread, PipedOutputStream>
        val worker = thread(start = false, isDaemon = true, name = "aihints-sse-$nid") {
            try {
                out.write("retry: 3000\n\n".toByteArray())
                out.flush()
                while (!Thread.currentThread().isInterrupted) {
                    val event = queue.poll(15, TimeUnit.SECONDS)
                    if (event == null) {
                        out.write(": ping\n\n".toByteArray())
                    } else {
                        out.write("data: $event\n\n".toByteArray())
                    }
                    out.flush()
                }
            } catch (e: Exception) {
                // Client went away (AnkiDroid reloaded the card). Expected.
            } finally {
                activeSse.remove(entry)
                hub.unsubscribe(nid, queue)
                try { out.close() } catch (_: Exception) {}
            }
        }
        entry = worker to out
        activeSse.add(entry)
        worker.start()
        val response = newChunkedResponse(Response.Status.OK, "text/event-stream", input)
        response.addHeader("Cache-Control", "no-cache")
        response.addHeader("X-Accel-Buffering", "no")
        addCors(response, origin)
        return response
    }

    private fun asset(session: IHTTPSession, origin: String?, name: String): Response {
        val bytes = assetCache.getOrPut(name) {
            context.assets.open(name).use { it.readBytes() }
        }
        val response = newFixedLengthResponse(
            Response.Status.OK,
            "application/javascript; charset=utf-8",
            bytes.inputStream(),
            bytes.size.toLong(),
        )
        response.addHeader("Cache-Control", "no-store")
        addCors(response, origin)
        return response
    }

    // ---------------------------------------------------------------- helpers
    private fun body(session: IHTTPSession): String {
        // Read the raw request bytes and decode as UTF-8. NanoHTTPD's
        // parseBody/postData decodes with a default ASCII-ish charset when
        // the client sends no charset parameter, irreversibly replacing
        // non-ASCII payload text (e.g. Malayalam card text from fetch())
        // with U+FFFD and breaking JSON/text resolution.
        val rawLength = session.headers["content-length"]?.trim()
        if (rawLength == null) {
            val te = session.headers["transfer-encoding"]?.lowercase()
            if (te != null && te.contains("chunked")) {
                throw BadRequestException("chunked transfer encoding not supported")
            }
            return ""
        }
        val lengthLong = rawLength.toLongOrNull()
            ?: throw BadRequestException("invalid content-length")
        if (lengthLong < 0L) throw BadRequestException("invalid content-length")
        if (lengthLong > MAX_BODY_BYTES) {
            throw PayloadTooLargeException("request body exceeds $MAX_BODY_BYTES bytes")
        }
        val length = lengthLong.toInt()
        if (length == 0) return ""
        val stream = session.inputStream ?: return ""
        return try {
            val bytes = ByteArray(length)
            var offset = 0
            while (offset < length) {
                val read = stream.read(bytes, offset, length - offset)
                if (read < 0) break
                offset += read
            }
            String(bytes, 0, offset, Charsets.UTF_8)
        } catch (e: Exception) {
            throw BadRequestException("failed to read request body")
        }
    }

    private fun text(
        session: IHTTPSession,
        status: Response.IStatus,
        body: String,
        origin: String?,
    ): Response {
        val response = newFixedLengthResponse(status, "application/json; charset=utf-8", body)
        addCors(response, origin)
        return response
    }

    private fun preflight(session: IHTTPSession, origin: String?): Response {
        val response = newFixedLengthResponse(Response.Status.NO_CONTENT, "text/plain", "")
        addCors(response, origin)
        response.addHeader("Access-Control-Max-Age", "600")
        return response
    }

    private fun addCors(response: Response, origin: String?) {
        // Echo local origins, plus "null": AnkiDroid's older study screen
        // loads card HTML from a file address, so the reviewer itself can
        // send Origin: null. Echoing it grants nothing by itself — every
        // non-script request still needs the per-install secret, which a
        // sandboxed iframe on a website does not have. Never "*".
        if (origin != null && (isLoopback(origin) || origin == "null")) {
            response.addHeader("Access-Control-Allow-Origin", origin)
            if (origin != "null") {
                response.addHeader("Access-Control-Allow-Private-Network", "true")
            }
        }
        response.addHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        response.addHeader("Access-Control-Allow-Headers", "Content-Type, X-AI-Hints-Token")
        response.addHeader("Vary", "Origin")
    }

    private fun isLoopbackHost(hostHeader: String): Boolean {
        val raw = hostHeader.trim().lowercase()
        if (raw.isEmpty()) return false
        val hostOnly = if (raw.startsWith("[")) {
            val end = raw.indexOf(']')
            if (end <= 0) return false
            raw.substring(1, end)
        } else {
            raw.substringBefore(':')
        }
        return hostOnly == "127.0.0.1" || hostOnly == "localhost" || hostOnly == "::1"
    }

    private fun isLoopback(origin: String?): Boolean {
        // "null" is NOT local: <iframe sandbox="allow-scripts"> on any
        // website sends Origin: null. Absent Origin (native clients) is
        // decided by the secret check, not here.
        if (origin == null || origin == "null") return false
        val uri = try {
            URI(origin)
        } catch (_: Exception) {
            return false
        }
        if (uri.userInfo != null) return false
        val scheme = uri.scheme?.lowercase() ?: return false
        val host = uri.host?.lowercase() ?: return false
        if (scheme == "http" && (host == "127.0.0.1" || host == "localhost" || host == "::1" || host == "[::1]")) {
            return true
        }
        // AnkiDroid 2.26 "New study screen" serves card HTML through
        // AndroidX WebKit's asset loader, so reviewer fetch() calls
        // arrive with this origin. Only a local WebView using the
        // asset loader can produce it; a remote web page cannot.
        return scheme == "https" && host == "appassets.androidplatform.net"
    }

    internal class BadRequestException(message: String) : Exception(message)
    internal class PayloadTooLargeException(message: String) : Exception(message)

    internal data class ResolveRequest(
        val deck: String,
        val noteType: String,
        val text: String,
        val ord: Int,
    )

    internal companion object {
        internal const val MAX_BODY_BYTES = 2 * 1024 * 1024
        private const val MAX_SSE_CONNECTIONS = 32
        private val STATUS_PAYLOAD_TOO_LARGE = object : Response.IStatus {
            override fun getDescription(): String = "413 Payload Too Large"
            override fun getRequestStatus(): Int = 413
        }
        private val STATUS_TOO_MANY_REQUESTS = object : Response.IStatus {
            override fun getDescription(): String = "429 Too Many Requests"
            override fun getRequestStatus(): Int = 429
        }
        /** Constant-time secret comparison; blank never authorizes. */
        fun isAuthorized(presented: String?, secret: String): Boolean {
            if (presented.isNullOrEmpty() || secret.isEmpty()) return false
            return java.security.MessageDigest.isEqual(
                presented.toByteArray(Charsets.UTF_8),
                secret.toByteArray(Charsets.UTF_8),
            )
        }

        fun isJsonContentType(contentType: String?): Boolean {
            val mime = contentType?.substringBefore(';')?.trim()?.lowercase() ?: return false
            return mime == "application/json"
        }

        fun parseResolveRequest(payload: JSONObject): ResolveRequest = ResolveRequest(
            deck = optionalString(payload, "deck", default = ""),
            noteType = optionalString(payload, "noteType", default = ""),
            text = optionalString(payload, "text", default = ""),
            ord = optionalNonNegativeInt(payload, "ord", default = 0),
        )

        fun optionalString(payload: JSONObject, key: String, default: String = ""): String {
            if (!payload.has(key) || payload.isNull(key)) return default
            val value = payload.get(key)
            if (value is String) return value
            throw BadRequestException("invalid field: $key")
        }

        fun optionalNonNegativeInt(payload: JSONObject, key: String, default: Int = 0): Int {
            if (!payload.has(key) || payload.isNull(key)) return default
            val parsed = toWholeLong(payload.get(key))
                ?: throw BadRequestException("invalid field: $key")
            if (parsed < 0L || parsed > Int.MAX_VALUE.toLong()) {
                throw BadRequestException("invalid field: $key")
            }
            return parsed.toInt()
        }

        fun optionalBoolean(payload: JSONObject, key: String, default: Boolean = false): Boolean {
            if (!payload.has(key) || payload.isNull(key)) return default
            val value = payload.get(key)
            if (value is Boolean) return value
            throw BadRequestException("invalid field: $key")
        }

        fun requiredLong(
            payload: JSONObject,
            key: String,
            minValue: Long,
            missingError: String,
        ): Long {
            if (!payload.has(key) || payload.isNull(key)) {
                throw BadRequestException(missingError)
            }
            val parsed = toWholeLong(payload.get(key))
                ?: throw BadRequestException("invalid field: $key")
            if (parsed < minValue) {
                throw BadRequestException(missingError)
            }
            return parsed
        }

        private fun toWholeLong(value: Any?): Long? = when (value) {
            is Int -> value.toLong()
            is Long -> value
            is Short -> value.toLong()
            is Byte -> value.toLong()
            is Double -> if (
                value.isFinite() &&
                value % 1.0 == 0.0 &&
                value >= Long.MIN_VALUE.toDouble() &&
                value <= Long.MAX_VALUE.toDouble()
            ) value.toLong() else null
            is Float -> if (
                value.isFinite() &&
                value % 1.0f == 0.0f &&
                value >= Long.MIN_VALUE.toFloat() &&
                value <= Long.MAX_VALUE.toFloat()
            ) value.toLong() else null
            else -> null
        }
    }
}
