package fr.borismallach.conversations.push

import fr.borismallach.conversations.data.model.UnifiedPushPayload
import fr.borismallach.conversations.data.network.ConversationsApiClient
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class Lot131BNotificationsTest {
    private lateinit var server: MockWebServer
    private lateinit var client: ConversationsApiClient

    @Before
    fun setUp() {
        NotificationHelper.clearAllStackedHistory()
        server = MockWebServer()
        server.start()
        val baseUrl = server.url("/").toString().trimEnd('/')
        client = ConversationsApiClient(
            baseUrlProvider = { baseUrl },
            tokenProvider = { "test-jwt" },
            allowCleartextForTests = true,
        )
    }

    @After
    fun tearDown() {
        NotificationHelper.clearAllStackedHistory()
        server.shutdown()
    }

    @Test
    fun registerUnifiedPushSendsRfc8291KeysAndDiscreetFlag() = runTest {
        server.enqueue(MockResponse().setBody("""{"ok":true}"""))

        client.registerUnifiedPush(
            endpoint = "https://ntfy.example.org/up-e2e",
            deviceLabel = "Pixel 11 Pro",
            p256dh = "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlUls0VJXg7A8u-Ts1XbjhazAkj7I99e8QcYP7DkM",
            auth = "test_auth_secret_dummy",
            discreet = true,
        )

        val req = server.takeRequest()
        assertEquals("/api/push/unifiedpush", req.path)
        val body = req.body.readUtf8()
        assertTrue(body.contains("p256dh"))
        assertTrue(body.contains("BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlUls0VJXg7A8u-Ts1XbjhazAkj7I99e8QcYP7DkM"))
        assertTrue(body.contains("test_auth_secret_dummy"))
        assertTrue(body.contains("\"discreet\":true"))
    }

    @Test
    fun discreetPolicyRedactsSenderChannelAndPreview() {
        val raw = UnifiedPushPayload(
            title = "Alice (#infra)",
            body = "Clé API : xyz",
            channelId = 42,
            spaceId = 2,
            channelName = "infra",
            sender = "Alice",
            mention = true,
            discreet = false,
        )

        val untouched = NotificationHelper.applyDiscreetPolicy(raw, localDiscreet = false)
        assertEquals("Alice (#infra)", untouched.title)
        assertEquals("Clé API : xyz", untouched.body)
        assertFalse(untouched.discreet)

        val redacted = NotificationHelper.applyDiscreetPolicy(raw, localDiscreet = true)
        assertTrue(redacted.discreet)
        assertEquals("Conversations", redacted.title)
        assertEquals("Nouvelle mention reçue", redacted.body)
        assertEquals("", redacted.sender)
        assertEquals("", redacted.channelName)
        assertEquals(42, redacted.channelId)
        assertEquals(2, redacted.spaceId)
    }

    @Test
    fun messagingStyleHistoryStacksPerChannelAndCapsAtEight() {
        repeat(10) { idx ->
            NotificationHelper.recordMessageForStack(
                channelId = 7,
                entry = StackedNotifMessage(sender = "Alice", text = "Msg #$idx", timestampMs = 1000L + idx),
                conversationTitle = "#général",
            )
        }
        val stacked = NotificationHelper.getStackedMessages(7)
        assertEquals(8, stacked.size)
        assertEquals("Msg #2", stacked.first().text)
        assertEquals("Msg #9", stacked.last().text)

        NotificationHelper.clearStackedHistory(7)
        assertTrue(NotificationHelper.getStackedMessages(7).isEmpty())
    }
}
