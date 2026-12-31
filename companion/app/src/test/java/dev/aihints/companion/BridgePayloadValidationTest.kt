package dev.aihints.companion

import android.app.Application
import dev.aihints.companion.bridge.BridgeServer
import org.robolectric.annotation.Config
import fi.iki.elonen.NanoHTTPD
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.ByteArrayInputStream
import java.io.InputStream
import java.lang.reflect.Proxy

@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class, sdk = [34])
class BridgePayloadValidationTest {

    @Test
    fun parseResolveRequestAcceptsValidAndOmittedFields() {
        val full = BridgeServer.parseResolveRequest(
            JSONObject("""{"deck":"Kerala PSC","noteType":"Cloze","text":"Capital of Kerala","ord":2}"""),
        )
        assertEquals("Kerala PSC", full.deck)
        assertEquals("Cloze", full.noteType)
        assertEquals("Capital of Kerala", full.text)
        assertEquals(2, full.ord)

        val empty = BridgeServer.parseResolveRequest(JSONObject("{}"))
        assertEquals("", empty.deck)
        assertEquals("", empty.noteType)
        assertEquals("", empty.text)
        assertEquals(0, empty.ord)

        val nulls = BridgeServer.parseResolveRequest(
            JSONObject("""{"deck":null,"noteType":null,"text":null,"ord":null}"""),
        )
        assertEquals("", nulls.deck)
        assertEquals("", nulls.noteType)
        assertEquals("", nulls.text)
        assertEquals(0, nulls.ord)
    }

    @Test
    fun parseResolveRequestRejectsMalformedFieldTypes() {
        val cases = listOf(
            """{"deck":[],"noteType":{},"ord":"zero","text":12345}""" to "invalid field: deck",
            """{"deck":"D","noteType":{},"text":"hello","ord":0}""" to "invalid field: noteType",
            """{"deck":"D","noteType":"Basic","text":42,"ord":0}""" to "invalid field: text",
            """{"deck":"D","noteType":"Basic","text":"hello","ord":"zero"}""" to "invalid field: ord",
            """{"deck":"D","noteType":"Basic","text":"hello","ord":-1}""" to "invalid field: ord",
            """{"deck":"D","noteType":"Basic","text":"hello","ord":1.5}""" to "invalid field: ord",
            """{"deck":"D","noteType":"Basic","text":"hello","ord":true}""" to "invalid field: ord",
        )
        for ((raw, expectedError) in cases) {
            val ex = assertThrows(
                "Expected BadRequestException for $raw",
                BridgeServer.BadRequestException::class.java,
            ) {
                BridgeServer.parseResolveRequest(JSONObject(raw))
            }
            assertEquals(expectedError, ex.message)
        }
    }

    @Test
    fun requiredLongAndOptionalBooleanRejectMalformedTypes() {
        assertEquals(123L, BridgeServer.requiredLong(JSONObject("""{"nid":123}"""), "nid", 0L, "nid required"))
        assertEquals(false, BridgeServer.optionalBoolean(JSONObject("{}"), "isAnswer", false))
        assertEquals(true, BridgeServer.optionalBoolean(JSONObject("""{"isAnswer":true}"""), "isAnswer", false))

        assertEquals(
            "nid required",
            assertThrows(BridgeServer.BadRequestException::class.java) {
                BridgeServer.requiredLong(JSONObject("{}"), "nid", 0L, "nid required")
            }.message,
        )
        assertEquals(
            "invalid field: nid",
            assertThrows(BridgeServer.BadRequestException::class.java) {
                BridgeServer.requiredLong(JSONObject("""{"nid":"123"}"""), "nid", 0L, "nid required")
            }.message,
        )
        assertEquals(
            "invalid field: cid",
            assertThrows(BridgeServer.BadRequestException::class.java) {
                BridgeServer.requiredLong(JSONObject("""{"cid":{}}"""), "cid", 1L, "cid required")
            }.message,
        )
        assertEquals(
            "invalid field: isAnswer",
            assertThrows(BridgeServer.BadRequestException::class.java) {
                BridgeServer.optionalBoolean(JSONObject("""{"isAnswer":"true"}"""), "isAnswer", false)
            }.message,
        )
    }

    @Test
    fun serveResolveReturns400ImmediatelyOnMalformedFieldTypesWithoutTouchingPython() {
        // Allocate BridgeServer without initializing Android Context / PyEngine;
        // if validation ever fell through to py.call(...), it would throw NPE and return 500.
        val unsafeClass = Class.forName("sun.misc.Unsafe")
        val theUnsafe = unsafeClass.getDeclaredField("theUnsafe").apply { isAccessible = true }.get(null)
        val server = unsafeClass
            .getMethod("allocateInstance", Class::class.java)
            .invoke(theUnsafe, BridgeServer::class.java) as BridgeServer

        val bodyBytes = """{"deck":[],"noteType":{},"ord":"zero","text":12345}""".toByteArray(Charsets.UTF_8)
        val session = fakePostSession("/resolve", bodyBytes)

        val response = server.serve(session)
        assertEquals(NanoHTTPD.Response.Status.BAD_REQUEST, response.status)
        val body = response.data.bufferedReader(Charsets.UTF_8).use { it.readText() }
        val json = JSONObject(body)
        assertEquals(false, json.getBoolean("ok"))
        assertTrue(json.getString("error").contains("invalid field"))
    }

    @Test
    fun serveRejectsOversizedBodyWith413AndChunkedWith400AndBadHostWith403() {
        val unsafeClass = Class.forName("sun.misc.Unsafe")
        val theUnsafe = unsafeClass.getDeclaredField("theUnsafe").apply { isAccessible = true }.get(null)
        val server = unsafeClass
            .getMethod("allocateInstance", Class::class.java)
            .invoke(theUnsafe, BridgeServer::class.java) as BridgeServer

        val oversized = fakePostSession(
            "/resolve",
            ByteArray(0),
            extraHeaders = mapOf("content-length" to (3 * 1024 * 1024).toString()),
        )
        val res413 = server.serve(oversized)
        assertEquals(413, res413.status.requestStatus)

        val chunked = fakePostSession(
            "/resolve",
            "{}".toByteArray(Charsets.UTF_8),
            extraHeaders = mapOf("transfer-encoding" to "chunked"),
        )
        val res400 = server.serve(chunked)
        assertEquals(NanoHTTPD.Response.Status.BAD_REQUEST, res400.status)

        val badHost = fakePostSession(
            "/resolve",
            "{}".toByteArray(Charsets.UTF_8),
            extraHeaders = mapOf("host" to "evil.com:8766"),
        )
        val res403 = server.serve(badHost)
        assertEquals(NanoHTTPD.Response.Status.FORBIDDEN, res403.status)
    }

    private fun fakePostSession(
        uri: String,
        bodyBytes: ByteArray,
        extraHeaders: Map<String, String> = emptyMap(),
    ): NanoHTTPD.IHTTPSession {
        val headers = mutableMapOf(
            "origin" to "http://127.0.0.1:8766",
            "content-length" to bodyBytes.size.toString(),
            "content-type" to "application/json; charset=utf-8",
        ).apply { putAll(extraHeaders) }
        val stream: InputStream = ByteArrayInputStream(bodyBytes)
        return Proxy.newProxyInstance(
            NanoHTTPD.IHTTPSession::class.java.classLoader,
            arrayOf(NanoHTTPD.IHTTPSession::class.java),
        ) { _, method, _ ->
            when (method.name) {
                "getHeaders" -> headers
                "getUri" -> uri
                "getMethod" -> NanoHTTPD.Method.POST
                "getInputStream" -> stream
                "getParameters" -> emptyMap<String, List<String>>()
                else -> null
            }
        } as NanoHTTPD.IHTTPSession
    }
}
