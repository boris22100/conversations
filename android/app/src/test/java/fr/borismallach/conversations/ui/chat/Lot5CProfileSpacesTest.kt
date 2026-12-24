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

private class FakeLot5CStorage : SessionStorage {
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
class Lot5CProfileSpacesTest {
    private val dispatcher = UnconfinedTestDispatcher()
    private lateinit var server: MockWebServer
    private lateinit var client: ConversationsApiClient
    private lateinit var storage: FakeLot5CStorage
    private val me = UserProfile(id = 1, username = "boris", displayName = "Boris", role = "admin")

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        server = MockWebServer()
        server.start()
        val baseUrl = server.url("/").toString().trimEnd('/')
        storage = FakeLot5CStorage().apply { serverUrl = baseUrl }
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
    fun profilePasswordAnd2faFlowRotatesBearerToken() = runTest {
        val rotated = mutableListOf<String>()
        val updatedUsers = mutableListOf<UserProfile>()
        val vm = ChatViewModel(
            apiClient = client,
            storage = storage,
            currentUser = me,
            autoConnectWs = false,
            onTokenRotated = { rotated.add(it) },
            onUserUpdated = { updatedUsers.add(it) },
        )

        server.enqueue(
            MockResponse().setBody(
                """{"id":1,"username":"boris","display_name":"BoWiz","bio":"Homelab","role":"admin","status":"busy","auto_away_minutes":15,"vip_user_ids":[],"access_token":"tok-pwd-2","token_type":"bearer"}""",
            ),
        )
        vm.saveProfile("BoWiz", "Homelab", "busy", 15, "oldpass123", "newpass456").join()
        assertEquals(listOf("tok-pwd-2"), rotated)
        assertEquals("BoWiz", vm.uiState.value.currentUser.displayName)
        assertEquals("busy", vm.uiState.value.currentUser.status)

        server.enqueue(MockResponse().setBody("""{"secret":"JBSWY3DPEHPK3PXP","otpauth_url":"otpauth://totp/Conversations:boris?secret=JBSWY3DPEHPK3PXP","qr_svg":"<svg/>"}"""))
        vm.startTotpSetup().join()
        assertEquals("JBSWY3DPEHPK3PXP", vm.uiState.value.totpSetupData?.secret)

        server.enqueue(
            MockResponse().setBody(
                """{"ok":true,"totp_enabled":true,"backup_codes":["AAAA-1111","BBBB-2222"],"access_token":"tok-2fa-3","token_type":"bearer"}""",
            ),
        )
        vm.verifyTotpSetup("123456", "password123").join()
        assertTrue(vm.uiState.value.currentUser.totpEnabled)
        assertEquals(2, vm.uiState.value.totpBackupCodes.size)
        assertEquals(listOf("tok-pwd-2", "tok-2fa-3"), rotated)

        server.enqueue(
            MockResponse().setBody(
                """{"ok":true,"totp_enabled":false,"access_token":"tok-2fa-4","token_type":"bearer"}""",
            ),
        )
        vm.disableTotp("newpass456").join()
        assertFalse(vm.uiState.value.currentUser.totpEnabled)
        assertEquals(listOf("tok-pwd-2", "tok-2fa-3", "tok-2fa-4"), rotated)
        assertEquals(3, updatedUsers.size)
    }

    @Test
    fun spaceUpdateAvatarUploadAndMemberManagementWork() = runTest {
        val vm = ChatViewModel(client, storage, me, autoConnectWs = false)

        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal","slug":"principal","my_role":"owner","member_count":1}]"""))
        server.enqueue(MockResponse().setBody("""[{"id":10,"space_id":1,"name":"général","type":"public","muted":0}]"""))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("[]"))
        server.enqueue(MockResponse().setBody("""{"ok":true}"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal","my_role":"owner","member_count":1}]"""))
        server.enqueue(MockResponse().setBody("""{"messages":[],"has_more":false,"latest_id":0,"statuses":{}}"""))
        vm.loadWorkspace(selectInitialChannel = true).join()
        repeat(8) { server.takeRequest() }

        server.enqueue(MockResponse().setBody("""{"id":1,"name":"Homelab","slug":"principal","description":"Infra","icon":"🛠️","avatar_url":""}"""))
        vm.updateCurrentSpace("Homelab", "Infra", "🛠️").join()
        assertEquals("Homelab", vm.uiState.value.currentSpace?.name)
        assertEquals("owner", vm.uiState.value.currentSpace?.myRole)

        server.enqueue(MockResponse().setBody("""{"ok":true,"avatar_url":"/api/avatars/deadbeef000000000000000000000000.webp"}"""))
        vm.uploadCurrentSpaceAvatar("space.png", "image/png", byteArrayOf(1, 2, 3, 4)).join()
        assertEquals("/api/avatars/deadbeef000000000000000000000000.webp", vm.uiState.value.currentSpace?.avatarUrl)

        server.enqueue(MockResponse().setBody("""{"ok":true,"user_id":2,"username":"alice","role":"member"}"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"username":"boris","space_role":"owner"},{"id":2,"username":"alice","space_role":"member"}]"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"username":"boris"},{"id":2,"username":"alice"}]"""))
        vm.addSpaceMember("@alice", "member").join()
        assertEquals(2, vm.uiState.value.spaceMembers.size)
        assertEquals(2, vm.uiState.value.currentSpace?.memberCount)

        server.enqueue(MockResponse().setBody("""{"ok":true,"user_id":2,"role":"admin"}"""))
        server.enqueue(MockResponse().setBody("""[{"id":1,"username":"boris","space_role":"owner"},{"id":2,"username":"alice","space_role":"admin"}]"""))
        vm.updateSpaceMemberRole(2, "admin").join()
        assertEquals("admin", vm.uiState.value.spaceMembers.find { it.id == 2 }?.spaceRole)
    }
}
