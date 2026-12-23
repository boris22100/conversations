package fr.borismallach.conversations.push

import fr.borismallach.conversations.data.model.UserProfile
import fr.borismallach.conversations.data.network.ConversationsApiClient
import fr.borismallach.conversations.data.storage.SessionStorage
import fr.borismallach.conversations.ui.chat.ChatViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

private class FakeLot5DStorage : SessionStorage {
    override var serverUrl: String = ""
    override var darkTheme: Boolean = true
    override var unifiedPushEndpoint: String = ""
    override var lastSpaceId: Int = 1
    override var lastChannelId: Int = -1
    override var outboxJson: String = "[]"
    override fun getSavedServers(): List<String> = emptyList()
    override fun rememberServer(url: String) { serverUrl = url }
    override fun forgetServer(url: String) {}
    override fun saveAccessToken(token: String) {}
    override fun getAccessToken(): String? = "test-jwt"
    override fun clearAccessToken() {}
}

@OptIn(ExperimentalCoroutinesApi::class)
class Lot5DUnifiedPushTest {
    private val dispatcher = UnconfinedTestDispatcher()
    private lateinit var server: MockWebServer
    private lateinit var client: ConversationsApiClient
    private lateinit var storage: FakeLot5DStorage
    private val me = UserProfile(id = 1, username = "boris", displayName = "Boris", role = "admin")

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        server = MockWebServer()
        server.start()
        val baseUrl = server.url("/").toString().trimEnd('/')
        storage = FakeLot5DStorage().apply { serverUrl = baseUrl }
        client = ConversationsApiClient(
            baseUrlProvider = { baseUrl },
            tokenProvider = { "test-jwt" },
            allowCleartextForTests = true,
        )
    }

    @After
    fun tearDown() {
        server.shutdown()
        Dispatchers.resetMain()
    }

    @Test
    fun parsePushPayloadAndSelectNotificationChannels() {
        val mentionJson = """
            {"title":"Alice t'a mentionné (#infra)","body":"Salut @boris","channel_id":14,"space_id":2,"channel_name":"infra","sender":"Alice","mention":true}
        """.trimIndent().toByteArray(Charsets.UTF_8)

        val mentionPayload = NotificationHelper.parsePushPayload(mentionJson)
        assertNotNull(mentionPayload)
        assertEquals(14, mentionPayload!!.channelId)
        assertEquals(2, mentionPayload.spaceId)
        assertTrue(mentionPayload.mention)
        assertEquals(NotificationHelper.CHANNEL_ID_MENTIONS, NotificationHelper.selectNotificationChannel(mentionPayload))

        val normalJson = """
            {"title":"Alice (#général)","body":"Bonjour","channel_id":10,"space_id":1,"channel_name":"général","sender":"Alice","mention":false}
        """.trimIndent().toByteArray(Charsets.UTF_8)
        val normalPayload = NotificationHelper.parsePushPayload(normalJson)!!
        assertFalse(normalPayload.mention)
        assertEquals(NotificationHelper.CHANNEL_ID_MESSAGES, NotificationHelper.selectNotificationChannel(normalPayload))

        // Message direct (channel_name vide + sender présent) -> priorité Mentions/DM
        val dmJson = """
            {"title":"Alice","body":"On se capte ?","channel_id":22,"space_id":1,"channel_name":"","sender":"Alice","mention":false}
        """.trimIndent().toByteArray(Charsets.UTF_8)
        assertEquals(
            NotificationHelper.CHANNEL_ID_MENTIONS,
            NotificationHelper.selectNotificationChannel(NotificationHelper.parsePushPayload(dmJson)!!),
        )

        // Fallback texte brut & vide
        val plain = NotificationHelper.parsePushPayload("Alerte brute".toByteArray(Charsets.UTF_8))!!
        assertEquals("Alerte brute", plain.body)
        assertNull(NotificationHelper.parsePushPayload("   ".toByteArray(Charsets.UTF_8)))
    }

    @Test
    fun openNotificationTargetSwitchesSpaceAndSelectsChannel() = runTest {
        val vm = ChatViewModel(client, storage, me, autoConnectWs = false)

        // Démarrage initial sur espace 1 / canal 10
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"},{"id":2,"name":"Infra"}]"""))
        server.enqueue(MockResponse().setBody("""[{"id":10,"space_id":1,"name":"général","type":"public","muted":0}]"""))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("""{"ok":true}"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"},{"id":2,"name":"Infra"}]"""))
        server.enqueue(MockResponse().setBody("""{"messages":[],"has_more":false,"latest_id":0,"statuses":{}}"""))
        vm.start().join()
        assertEquals(1, vm.uiState.value.currentSpaceId)
        assertEquals(10, vm.uiState.value.currentChannelId)

        // Clic sur une notification visant l'espace 2 / canal 25
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"},{"id":2,"name":"Infra"}]"""))
        server.enqueue(MockResponse().setBody("""[{"id":21,"space_id":2,"name":"général","type":"public","muted":0},{"id":25,"space_id":2,"name":"alertes","type":"public","muted":0}]"""))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("""[{"id":500,"channel_id":25,"user_id":2,"username":"Alice","content":"Incident résolu","created_at":"2026-12-23 19:50:00"}]"""))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("""{"ok":true}"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"},{"id":2,"name":"Infra"}]"""))
        vm.openNotificationTarget(spaceId = 2, channelId = 25).join()

        assertEquals(2, vm.uiState.value.currentSpaceId)
        assertEquals(25, vm.uiState.value.currentChannelId)
        assertEquals(1, vm.uiState.value.messages.size)
        assertEquals("Incident résolu", vm.uiState.value.messages[0].content)
    }

    @Test
    fun unifiedPushRegisterAndUnregisterRequestsMatchBackendContract() = runTest {
        server.enqueue(MockResponse().setBody("""{"ok":true}"""))
        server.enqueue(MockResponse().setBody("""{"ok":true}"""))

        client.registerUnifiedPush("https://ntfy.example.org/up-xyz", "Google Pixel 11 Pro")
        client.unregisterUnifiedPush("https://ntfy.example.org/up-xyz")

        val regReq = server.takeRequest()
        assertEquals("/api/push/unifiedpush", regReq.path)
        assertEquals("Bearer test-jwt", regReq.getHeader("Authorization"))
        val regBody = regReq.body.readUtf8()
        assertTrue(regBody.contains("https://ntfy.example.org/up-xyz"))
        assertTrue(regBody.contains("Google Pixel 11 Pro"))

        val unregReq = server.takeRequest()
        assertEquals("/api/push/unifiedpush/unsubscribe", unregReq.path)
        assertTrue(unregReq.body.readUtf8().contains("https://ntfy.example.org/up-xyz"))
    }
}
