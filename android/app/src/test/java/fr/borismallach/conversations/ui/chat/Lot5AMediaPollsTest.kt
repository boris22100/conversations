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
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

private class FakeLot5AStorage : SessionStorage {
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
class Lot5AMediaPollsTest {
    private val dispatcher = UnconfinedTestDispatcher()
    private lateinit var server: MockWebServer
    private lateinit var client: ConversationsApiClient
    private lateinit var storage: FakeLot5AStorage
    private val me = UserProfile(id = 1, username = "boris", displayName = "Boris", role = "admin")

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        server = MockWebServer()
        server.start()
        val baseUrl = server.url("/").toString().trimEnd('/')
        storage = FakeLot5AStorage().apply { serverUrl = baseUrl }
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

    private fun enqueueMinimalWorkspace() {
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"}]"""))
        server.enqueue(MockResponse().setBody("""[{"id":10,"space_id":1,"name":"général","type":"public","muted":0}]"""))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("""{"ok":true}"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"}]"""))
        server.enqueue(MockResponse().setBody("""{"messages":[],"has_more":false,"latest_id":0,"statuses":{}}"""))
    }

    @Test
    fun multipartUploadAndMediaGalleryWork() = runTest {
        val vm = ChatViewModel(client, storage, me, autoConnectWs = false)
        enqueueMinimalWorkspace()
        vm.loadWorkspace(selectInitialChannel = true).join()
        repeat(8) { server.takeRequest() }

        vm.updateComposerText("Voici la photo")
        server.enqueue(
            MockResponse().setBody(
                """
                {
                  "id": 77,
                  "channel_id": 10,
                  "user_id": 1,
                  "username": "Boris",
                  "content": "Voici la photo",
                  "created_at": "2026-12-23 19:00:00",
                  "attachments": [
                    {"id": 9, "filename": "photo.jpg", "mime_type": "image/jpeg", "size": 4, "is_voice": 0}
                  ]
                }
                """.trimIndent(),
            ),
        )
        vm.uploadAttachment("photo.jpg", "image/jpeg", byteArrayOf(1, 2, 3, 4), isVoice = false).join()

        val req = server.takeRequest()
        assertEquals("/api/channels/10/upload", req.path)
        assertTrue(req.getHeader("Content-Type")!!.startsWith("multipart/form-data"))
        val rawBody = req.body.readUtf8()
        assertTrue(rawBody.contains("photo.jpg"))
        assertTrue(rawBody.contains("Voici la photo"))
        assertEquals("", vm.uiState.value.composerText)
        assertEquals(1, vm.uiState.value.messages.size)
        assertEquals(9, vm.uiState.value.messages[0].attachments[0].id)

        // Galerie médias du canal
        server.enqueue(
            MockResponse().setBody(
                """[{"id":9,"message_id":77,"filename":"photo.jpg","mime_type":"image/jpeg","size":4,"is_voice":0,"username":"Boris"}]""",
            ),
        )
        vm.loadMediaGallery("images").join()
        assertEquals(1, vm.uiState.value.mediaGalleryItems.size)
        assertEquals("photo.jpg", vm.uiState.value.mediaGalleryItems[0].filename)
    }

    @Test
    fun pollCreateVoteCloseAndWsPollUpdateWorkWithVoterIds() = runTest {
        val vm = ChatViewModel(client, storage, me, autoConnectWs = false)
        enqueueMinimalWorkspace()
        vm.loadWorkspace(selectInitialChannel = true).join()
        repeat(8) { server.takeRequest() }

        // Création sondage
        server.enqueue(
            MockResponse().setBody(
                """
                {
                  "id": 88,
                  "channel_id": 10,
                  "user_id": 1,
                  "username": "Boris",
                  "content": "📊 Sondage : Pizza ou Sushi ?",
                  "created_at": "2026-12-23 19:10:00",
                  "poll": {
                    "id": 5,
                    "created_by": 1,
                    "question": "Pizza ou Sushi ?",
                    "multiple": 0,
                    "closed": 0,
                    "options": [
                      {"id": 101, "label": "Pizza", "votes": 0, "voter_ids": []},
                      {"id": 102, "label": "Sushi", "votes": 0, "voter_ids": []}
                    ]
                  }
                }
                """.trimIndent(),
            ),
        )
        vm.createPoll("Pizza ou Sushi ?", listOf("Pizza", "Sushi"), multiple = false).join()
        assertEquals(1, vm.uiState.value.messages.size)
        assertEquals("Pizza ou Sushi ?", vm.uiState.value.messages[0].poll?.question)
        assertFalse(vm.uiState.value.messages[0].poll!!.options[0].isVotedBy(1))

        // Vote (test format voters avec objets user_id + username)
        server.enqueue(
            MockResponse().setBody(
                """
                {
                  "ok": true,
                  "poll": {
                    "id": 5,
                    "created_by": 1,
                    "question": "Pizza ou Sushi ?",
                    "multiple": false,
                    "closed": false,
                    "options": [
                      {"id": 101, "label": "Pizza", "votes": 1, "voters": [{"user_id": 1, "username": "Boris"}]},
                      {"id": 102, "label": "Sushi", "votes": 0, "voters": []}
                    ]
                  }
                }
                """.trimIndent(),
            ),
        )
        vm.votePoll(5, 101).join()
        val afterVote = vm.uiState.value.messages[0].poll!!
        assertEquals(1, afterVote.computedTotalVotes)
        assertTrue(afterVote.options[0].isVotedBy(1))
        assertFalse(afterVote.options[1].isVotedBy(1))

        // Événement WS poll_update (clôture temps réel)
        vm.handleWsEvent(
            """
            {
              "type": "poll_update",
              "channel_id": 10,
              "message_id": 88,
              "poll": {
                "id": 5,
                "created_by": 1,
                "question": "Pizza ou Sushi ?",
                "multiple": 0,
                "closed": 1,
                "options": [
                  {"id": 101, "label": "Pizza", "votes": 1, "voter_ids": [1]},
                  {"id": 102, "label": "Sushi", "votes": 0, "voter_ids": []}
                ]
              }
            }
            """.trimIndent(),
        )
        assertTrue(vm.uiState.value.messages[0].poll!!.closed)
    }
}
