package fr.borismallach.conversations.ui.chat

import fr.borismallach.conversations.data.model.UserProfile
import fr.borismallach.conversations.data.network.ConversationsApiClient
import fr.borismallach.conversations.data.storage.SessionStorage
import fr.borismallach.conversations.ui.auth.AppRoute
import fr.borismallach.conversations.ui.auth.AuthViewModel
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
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

private class FakeLot131AStorage : SessionStorage {
    override var serverUrl: String = ""
    override var darkTheme: Boolean = true
    override var unifiedPushEndpoint: String = ""
    override var lastSpaceId: Int = 1
    override var lastChannelId: Int = -1
    override var outboxJson: String = "[]"
    override var cachedUserJson: String = ""
    private var token: String? = "test-jwt"

    override fun getSavedServers(): List<String> = if (serverUrl.isBlank()) emptyList() else listOf(serverUrl)
    override fun rememberServer(url: String) { serverUrl = url }
    override fun forgetServer(url: String) {}
    override fun saveAccessToken(token: String) { this.token = token }
    override fun getAccessToken(): String? = token
    override fun clearAccessToken() { token = null }
}

@OptIn(ExperimentalCoroutinesApi::class)
class Lot131ABackgroundSyncTest {
    private val dispatcher = UnconfinedTestDispatcher()
    private lateinit var server: MockWebServer
    private lateinit var baseUrl: String
    private lateinit var client: ConversationsApiClient
    private lateinit var storage: FakeLot131AStorage
    private val me = UserProfile(id = 1, username = "boris", displayName = "Boris", role = "admin")

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        server = MockWebServer()
        server.start()
        baseUrl = server.url("/").toString().trimEnd('/')
        storage = FakeLot131AStorage().apply { serverUrl = baseUrl }
        client = ConversationsApiClient(
            baseUrlProvider = { baseUrl },
            tokenProvider = { storage.getAccessToken() },
            allowCleartextForTests = true,
        )
    }

    @After
    fun tearDown() {
        runCatching { server.shutdown() }
        Dispatchers.resetMain()
    }

    @Test
    fun offlineBootstrapRestoresCachedUserInsteadOfLoggingOut() = runTest {
        storage.cachedUserJson = """{"id":1,"username":"boris","display_name":"Boris","role":"admin"}"""
        // Serveur volontairement indisponible (simule mode avion / zone blanche)
        server.shutdown()

        val authVm = AuthViewModel(storage, allowCleartextForTests = true)
        authVm.bootstrap().join()

        val state = authVm.uiState.value
        assertEquals(AppRoute.AUTHENTICATED, state.route)
        assertTrue(state.offlineBootstrap)
        assertEquals("boris", state.currentUser?.username)
        assertEquals("test-jwt", storage.getAccessToken())
    }

    @Test
    fun offlineBootstrapOn401ClearsCachedUserAndShowsAuth() = runTest {
        storage.cachedUserJson = """{"id":1,"username":"boris","display_name":"Boris","role":"admin"}"""
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"Session expirée"}"""))
        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"needs_setup":false}"""))
        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"enabled":false}"""))

        val authVm = AuthViewModel(storage, allowCleartextForTests = true)
        authVm.bootstrap().join()

        assertEquals(AppRoute.AUTH, authVm.uiState.value.route)
        assertEquals("", storage.cachedUserJson)
        assertEquals(null, storage.getAccessToken())
    }

    @Test
    fun outboxSchedulesWorkAndFlushesIdempotentlyViaRestEndpoint() = runTest {
        var scheduledCount = 0
        val vm = ChatViewModel(
            apiClient = client,
            storage = storage,
            currentUser = me,
            autoConnectWs = false,
            onScheduleOutboxWork = { scheduledCount += 1 },
            backgroundGraceMs = 10L,
        )

        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"}]"""))
        server.enqueue(MockResponse().setBody("""[{"id":10,"space_id":1,"name":"général","type":"public","muted":0}]"""))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("""{"ok":true}"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"}]"""))
        server.enqueue(MockResponse().setBody("""{"messages":[],"has_more":false,"latest_id":0,"statuses":{}}"""))
        vm.start().join()
        repeat(8) { server.takeRequest() }

        // Envoi hors-ligne -> file persistée + WorkManager planifié
        vm.updateComposerText("Envoyé en zone blanche")
        vm.sendComposer().join()
        assertEquals(1, vm.uiState.value.outbox.size)
        assertEquals(1, scheduledCount)
        val outboxId = vm.uiState.value.outbox.first().id

        // Retour réseau -> flushOutbox() via POST /api/channels/10/messages avec client_msg_id
        server.enqueue(
            MockResponse().setBody(
                """
                {
                  "id": 321,
                  "channel_id": 10,
                  "user_id": 1,
                  "username": "Boris",
                  "content": "Envoyé en zone blanche",
                  "created_at": "2026-12-24 13:05:00"
                }
                """.trimIndent(),
            ),
        )
        vm.flushOutbox()

        val req = server.takeRequest()
        assertEquals("/api/channels/10/messages", req.path)
        assertEquals("POST", req.method)
        assertEquals("Bearer test-jwt", req.getHeader("Authorization"))
        val body = req.body.readUtf8()
        assertTrue(body.contains(outboxId))
        assertTrue(body.contains("Envoyé en zone blanche"))

        assertTrue(vm.uiState.value.outbox.isEmpty())
        assertEquals("[]", storage.outboxJson)
        assertEquals(1, vm.uiState.value.messages.size)
        assertEquals(321, vm.uiState.value.messages[0].id)
    }

    @Test
    fun flushOutboxDropsPermanent403AndKeepsRetryable503() = runTest {
        var scheduledCount = 0
        storage.outboxJson = """[{"id":"m-bad","channel_id":10,"content":"Interdit"},{"id":"m-retry","channel_id":10,"content":"Réessayer"}]"""
        val vm = ChatViewModel(
            apiClient = client,
            storage = storage,
            currentUser = me,
            autoConnectWs = false,
            onScheduleOutboxWork = { scheduledCount += 1 },
        )

        server.enqueue(MockResponse().setResponseCode(403).setBody("""{"detail":"Accès refusé."}"""))
        server.enqueue(MockResponse().setResponseCode(503).setBody("""{"detail":"Indisponible"}"""))

        vm.flushOutbox()

        assertEquals(1, vm.uiState.value.outbox.size)
        assertEquals("m-retry", vm.uiState.value.outbox.first().id)
        assertEquals(1, scheduledCount)
        assertFalse(storage.outboxJson.contains("m-bad"))
    }
}
