package fr.borismallach.conversations.ui.chat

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
import okio.Buffer
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

private class FakeLot5BStorage : SessionStorage {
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
class Lot5BVoiceNoteTest {
    private val dispatcher = UnconfinedTestDispatcher()
    private lateinit var server: MockWebServer
    private lateinit var client: ConversationsApiClient
    private lateinit var storage: FakeLot5BStorage
    private val me = UserProfile(id = 1, username = "boris", displayName = "Boris", role = "admin")

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        server = MockWebServer()
        server.start()
        val baseUrl = server.url("/").toString().trimEnd('/')
        storage = FakeLot5BStorage().apply { serverUrl = baseUrl }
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
    fun speedCycleAndDurationFormattingWork() {
        assertEquals(1.5f, nextPlaybackSpeed(1.0f), 0.001f)
        assertEquals(2.0f, nextPlaybackSpeed(1.5f), 0.001f)
        assertEquals(1.0f, nextPlaybackSpeed(2.0f), 0.001f)

        assertEquals("1x", formatPlaybackSpeed(1.0f))
        assertEquals("1.5x", formatPlaybackSpeed(1.5f))
        assertEquals("2x", formatPlaybackSpeed(2.0f))

        assertEquals("0:00", formatAudioDuration(0))
        assertEquals("0:09", formatAudioDuration(9_500))
        assertEquals("2:05", formatAudioDuration(125_000))

        val fname = buildVoiceFilename(1_700_000_000_000L)
        assertTrue(fname.startsWith("vocal-") && fname.endsWith(".m4a"))
    }

    @Test
    fun voiceUploadSetsIsVoiceTrueAndAuthenticatedDownloadWorks() = runTest {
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
        repeat(8) { server.takeRequest() }

        // Envoi note vocale (is_voice=true, ne vide pas le texte en cours du composeur)
        vm.updateComposerText("Brouillon en cours")
        server.enqueue(
            MockResponse().setBody(
                """
                {
                  "id": 91,
                  "channel_id": 10,
                  "user_id": 1,
                  "username": "Boris",
                  "content": "",
                  "created_at": "2026-12-23 19:35:00",
                  "attachments": [
                    {"id": 42, "filename": "vocal-20261223.m4a", "mime_type": "audio/mp4", "size": 5, "is_voice": 1}
                  ]
                }
                """.trimIndent(),
            ),
        )
        val audioBytes = byteArrayOf(10, 20, 30, 40, 50)
        vm.uploadAttachment("vocal-20261223.m4a", "audio/mp4", audioBytes, isVoice = true).join()

        val upReq = server.takeRequest()
        val bodyStr = upReq.body.readUtf8()
        assertEquals("/api/channels/10/upload", upReq.path)
        assertTrue(bodyStr.contains("name=\"is_voice\""))
        assertTrue(bodyStr.contains("true"))
        assertEquals("Brouillon en cours", vm.uiState.value.composerText)
        assertTrue(vm.uiState.value.messages[0].attachments[0].isVoice)

        // Téléchargement authentifié via downloadAttachmentBytes
        server.enqueue(MockResponse().setBody(Buffer().write(audioBytes)))
        val downloaded = vm.downloadAttachmentBytes(42)
        val dlReq = server.takeRequest()
        assertEquals("/api/files/42", dlReq.path)
        assertEquals("Bearer test-jwt", dlReq.getHeader("Authorization"))
        assertArrayEquals(audioBytes, downloaded)
    }
}
