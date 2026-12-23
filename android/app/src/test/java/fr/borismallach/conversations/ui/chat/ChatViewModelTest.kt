package fr.borismallach.conversations.ui.chat

import androidx.compose.ui.graphics.Color
import fr.borismallach.conversations.data.model.UserProfile
import fr.borismallach.conversations.data.network.ConversationsApiClient
import fr.borismallach.conversations.data.storage.SessionStorage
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

private class FakeChatStorage : SessionStorage {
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
class ChatViewModelTest {
    private val dispatcher = UnconfinedTestDispatcher()
    private lateinit var server: MockWebServer
    private lateinit var client: ConversationsApiClient
    private lateinit var storage: FakeChatStorage
    private val me = UserProfile(id = 1, username = "boris", displayName = "Boris", role = "admin")

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        server = MockWebServer()
        server.start()
        val baseUrl = server.url("/").toString().trimEnd('/')
        storage = FakeChatStorage().apply { serverUrl = baseUrl }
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
    fun workspaceLoadParsesSqliteBooleansPaginationAndReactions() = runTest {
        val vm = ChatViewModel(client, storage, me, autoConnectWs = false)

        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal","slug":"principal","unread_count":0}]"""))
        server.enqueue(MockResponse().setBody("""[{"id":10,"space_id":1,"name":"général","type":"public","muted":1,"unread_count":2}]"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"username":"boris","display_name":"Boris","role":"admin"}]"""))
        server.enqueue(
            MockResponse()
                .addHeader("X-Has-More", "true")
                .setBody(
                    """
                    [
                      {
                        "id": 42,
                        "channel_id": 10,
                        "user_id": 1,
                        "username": "Boris",
                        "is_webhook": 0,
                        "pinned": 1,
                        "content": "Bonjour **monde** @boris",
                        "created_at": "2026-12-23 13:00:00",
                        "reactions": {"👍": [{"user_id": 1, "username": "Boris"}]}
                      }
                    ]
                    """.trimIndent(),
                ),
        )
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("""{"ok":true}"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal","unread_count":0}]"""))
        server.enqueue(MockResponse().setBody("""{"messages":[],"has_more":false,"latest_id":42,"statuses":{"1":"online"}}"""))

        vm.loadWorkspace(selectInitialChannel = true).join()

        val state = vm.uiState.value
        assertEquals(1, state.spaces.size)
        assertEquals(10, state.currentChannelId)
        assertTrue(state.currentChannel!!.muted)
        assertTrue(state.hasMoreMessages)
        assertEquals(1, state.messages.size)
        assertTrue(state.messages[0].pinned)
        assertFalse(state.messages[0].isWebhook)
        assertEquals("Boris", state.messages[0].reactions["👍"]?.firstOrNull()?.username)
        assertEquals("online", state.presenceMap[1])
    }

    @Test
    fun offlineSendQueuesInPersistentOutboxAndWsEventUpdatesFeed() = runTest {
        val vm = ChatViewModel(client, storage, me, autoConnectWs = false)

        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"}]"""))
        server.enqueue(MockResponse().setBody("""[{"id":10,"space_id":1,"name":"général","type":"public","muted":0}]"""))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("""{"ok":true}"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"}]"""))
        server.enqueue(MockResponse().setBody("""{"messages":[],"has_more":false,"latest_id":0,"statuses":{}}"""))
        vm.loadWorkspace(selectInitialChannel = true).join()

        vm.updateComposerText("Message hors-ligne")
        vm.sendComposer().join()
        assertEquals("", vm.uiState.value.composerText)
        assertEquals(1, vm.uiState.value.outbox.size)
        assertTrue(storage.outboxJson.contains("Message hors-ligne"))

        vm.handleWsEvent(
            """{"type":"message","message":{"id":99,"channel_id":10,"user_id":2,"username":"Alice","content":"Salut","created_at":"2026-12-23 13:10:00"}}""",
        )
        assertEquals(1, vm.uiState.value.messages.size)
        vm.handleWsEvent("""{"type":"message_edited","channel_id":10,"message_id":99,"content":"Salut modifié","edited_at":"2026-12-23 13:11:00"}""")
        assertEquals("Salut modifié", vm.uiState.value.messages[0].content)
        vm.handleWsEvent("""{"type":"message_deleted","channel_id":10,"message_id":99}""")
        assertTrue(vm.uiState.value.messages.isEmpty())
    }

    @Test
    fun searchAndMarkdownExtractionWorkCorrectly() = runTest {
        val vm = ChatViewModel(client, storage, me, autoConnectWs = false)
        server.enqueue(
            MockResponse()
                .addHeader("X-Has-More", "false")
                .setBody("""[{"id":7,"channel_id":10,"channel_name":"général","username":"Boris","content":"Déploiement OK","created_at":"2026-12-23 12:00:00"}]"""),
        )
        vm.executeSearch("Déploiement").join()
        assertEquals(1, vm.uiState.value.searchResults.size)
        assertEquals("général", vm.uiState.value.searchResults[0].channelName)

        assertEquals(
            "https://meet.jit.si/conv-general-a1b2c3",
            extractJitsiUrl("Visio lancée : https://meet.jit.si/conv-general-a1b2c3"),
        )
        val formatted = formatMessageAnnotated("**Gras** et `code` @boris", Color.Blue, Color.Gray, Color.LightGray)
        assertTrue(formatted.text.contains("Gras"))
        assertTrue(formatted.text.contains("@boris"))
    }
}
