package dev.aihints.companion

import dev.aihints.companion.bridge.BridgeServer
import dev.aihints.companion.bridge.EventHub
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.lang.reflect.Method
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

class BridgeSecurityAndHubTest {

    private fun invokeIsLoopback(origin: String?): Boolean {
        val server = BridgeServer::class.java
        val method: Method = server.getDeclaredMethod("isLoopback", String::class.java)
        method.isAccessible = true
        // Allocate without running constructor (no Android Context needed for pure helper check)
        val unsafeClass = Class.forName("sun.misc.Unsafe")
        val theUnsafe = unsafeClass.getDeclaredField("theUnsafe").apply { isAccessible = true }.get(null)
        val allocate = unsafeClass.getMethod("allocateInstance", Class::class.java)
        val instance = allocate.invoke(theUnsafe, server)
        return method.invoke(instance, origin) as Boolean
    }

    @Test
    fun isLoopbackAllowsOnlyExactLoopbackAndAssetLoaderOrigins() {
        assertTrue(invokeIsLoopback(null))
        assertTrue(invokeIsLoopback("null"))
        assertTrue(invokeIsLoopback("http://127.0.0.1"))
        assertTrue(invokeIsLoopback("http://127.0.0.1:8766"))
        assertTrue(invokeIsLoopback("http://localhost:8766"))
        assertTrue(invokeIsLoopback("http://[::1]:8766"))
        assertTrue(invokeIsLoopback("https://appassets.androidplatform.net"))

        assertFalse(invokeIsLoopback("http://127.0.0.1.evil.com"))
        assertFalse(invokeIsLoopback("http://localhost.evil.com"))
        assertFalse(invokeIsLoopback("http://127.0.0.1@evil.com"))
        assertFalse(invokeIsLoopback("https://appassets.androidplatform.net.evil.com"))
        assertFalse(invokeIsLoopback("http://appassets.androidplatform.net"))
        assertFalse(invokeIsLoopback("https://evil.com"))
        assertFalse(invokeIsLoopback("not a valid uri"))
    }

    private fun invokeIsLoopbackHost(host: String): Boolean {
        val server = BridgeServer::class.java
        val method: Method = server.getDeclaredMethod("isLoopbackHost", String::class.java)
        method.isAccessible = true
        val unsafeClass = Class.forName("sun.misc.Unsafe")
        val theUnsafe = unsafeClass.getDeclaredField("theUnsafe").apply { isAccessible = true }.get(null)
        val instance = unsafeClass.getMethod("allocateInstance", Class::class.java).invoke(theUnsafe, server)
        return method.invoke(instance, host) as Boolean
    }

    @Test
    fun isLoopbackHostAllowsOnlyLoopbackHosts() {
        assertTrue(invokeIsLoopbackHost("127.0.0.1"))
        assertTrue(invokeIsLoopbackHost("127.0.0.1:8766"))
        assertTrue(invokeIsLoopbackHost("localhost:8766"))
        assertTrue(invokeIsLoopbackHost("[::1]:8766"))
        assertFalse(invokeIsLoopbackHost("evil.com:8766"))
        assertFalse(invokeIsLoopbackHost("127.0.0.1.evil.com:8766"))
        assertFalse(invokeIsLoopbackHost(""))
    }

    @Test
    fun eventHubHandlesConcurrentPublishAndSubscribeSafely() {
        val hub = EventHub()
        val error = AtomicReference<Throwable?>(null)
        val done = CountDownLatch(2)

        val publisher = Thread {
            try {
                for (i in 1..400) {
                    hub.publish("""{"nid":42,"seq":$i}""")
                }
            } catch (t: Throwable) {
                error.compareAndSet(null, t)
            } finally {
                done.countDown()
            }
        }
        val subscriber = Thread {
            try {
                for (i in 1..200) {
                    val q = hub.subscribe(42L)
                    hub.unsubscribe(42L, q)
                }
            } catch (t: Throwable) {
                error.compareAndSet(null, t)
            } finally {
                done.countDown()
            }
        }

        publisher.start()
        subscriber.start()
        assertTrue(done.await(5, TimeUnit.SECONDS))
        assertEquals(null, error.get())

        val replay42 = hub.subscribe(42L)
        val replay0 = hub.subscribe(0L)
        assertTrue("Expected replayed events", replay42.isNotEmpty() || replay0.isNotEmpty())
        hub.unsubscribe(42L, replay42)
        hub.unsubscribe(0L, replay0)
    }
}
