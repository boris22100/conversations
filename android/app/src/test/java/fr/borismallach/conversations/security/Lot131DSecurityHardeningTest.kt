package fr.borismallach.conversations.security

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
import java.io.File
import java.nio.file.Files

private class FakeLot131DStorage : SessionStorage {
    override var serverUrl: String = ""
    override var darkTheme: Boolean = true
    override var unifiedPushEndpoint: String = ""
    override var unifiedPushP256dh: String = ""
    override var unifiedPushAuth: String = ""
    override var discreetNotifications: Boolean = false
    override var screenSecurityEnabled: Boolean = false
    override var lastSpaceId: Int = 1
    override var lastChannelId: Int = -1
    override var outboxJson: String = "[]"
    override var cachedUserJson: String = ""
    private var token: String? = null

    override fun getSavedServers(): List<String> = if (serverUrl.isBlank()) emptyList() else listOf(serverUrl)
    override fun rememberServer(url: String) { serverUrl = url }
    override fun forgetServer(url: String) {}
    override fun saveAccessToken(token: String) { this.token = token }
    override fun getAccessToken(): String? = token
    override fun clearAccessToken() { token = null }
}

@OptIn(ExperimentalCoroutinesApi::class)
class Lot131DSecurityHardeningTest {
    private val dispatcher = UnconfinedTestDispatcher()
    private lateinit var server: MockWebServer
    private lateinit var baseUrl: String
    private lateinit var storage: FakeLot131DStorage

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        server = MockWebServer()
        server.start()
        baseUrl = server.url("/").toString().trimEnd('/')
        storage = FakeLot131DStorage().apply { serverUrl = baseUrl }
    }

    @After
    fun tearDown() {
        runCatching { server.shutdown() }
        Dispatchers.resetMain()
    }

    @Test
    fun isSafeHttpsUrlAcceptsOnlyCleanHttps() {
        assertTrue(isSafeHttpsUrl("https://meet.jit.si/conversations-room-123"))
        assertTrue(isSafeHttpsUrl("https://conversations.mallach.fr/api/files/12?dl=1"))

        assertFalse(isSafeHttpsUrl(""))
        assertFalse(isSafeHttpsUrl("http://conversations.mallach.fr"))
        assertFalse(isSafeHttpsUrl("javascript:alert(1)"))
        assertFalse(isSafeHttpsUrl("file:///etc/passwd"))
        assertFalse(isSafeHttpsUrl("content://media/external/images/1"))
        assertFalse(isSafeHttpsUrl("intent://scan/#Intent;end"))
        assertFalse(isSafeHttpsUrl("https://user:pass@conversations.mallach.fr/"))
        assertFalse(isSafeHttpsUrl("https://conversations.mallach.fr/test\nheader"))
    }

    @Test
    fun purgeLocalMediaCachesDeletesPrivateSubdirectories() {
        val root = Files.createTempDirectory("conv_cache_test").toFile()
        try {
            val voice = File(root, "voice_cache/voice_1.m4a").apply { parentFile?.mkdirs(); writeText("audio") }
            val att = File(root, "shared_attachments/12_doc.pdf").apply { parentFile?.mkdirs(); writeText("pdf") }
            val img = File(root, "image_cache/coil_01.bin").apply { parentFile?.mkdirs(); writeText("img") }
            val keep = File(root, "unrelated.txt").apply { writeText("keep") }

            purgeLocalMediaCaches(root, imageLoader = null)

            assertFalse(voice.exists())
            assertFalse(att.exists())
            assertFalse(img.exists())
            assertTrue(keep.exists())
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun oidcCallbackGuardRejectsUnsolicitedAndExpiredCallbacksAndAcceptsValidFlow() = runTest {
        var fakeNow = 1_000_000L
        val vm = AuthViewModel(storage, allowCleartextForTests = true).apply {
            clockMs = { fakeNow }
        }

        // 1. Callback non sollicité (attaque CSRF deep-link) -> rejeté sans requête HTTP
        vm.onOidcCallback(code = "attacker-code", error = null).join()
        assertEquals(0, server.requestCount)
        assertTrue(vm.uiState.value.errorMessage?.contains("ignoré", ignoreCase = true) == true)

        // 2. Callback expiré (> 5 min) -> rejeté sans requête HTTP
        vm.oidcLoginUrl()
        fakeNow += 6L * 60L * 1000L
        vm.onOidcCallback(code = "stale-code", error = null).join()
        assertEquals(0, server.requestCount)
        assertTrue(vm.uiState.value.errorMessage?.contains("ignoré", ignoreCase = true) == true)

        // 3. Callback valide dans le TTL -> échange exécuté
        vm.oidcLoginUrl()
        fakeNow += 30_000L
        server.enqueue(
            MockResponse().setBody(
                """{"access_token":"oidc-jwt-ok","token_type":"bearer","user":{"id":1,"username":"boris","display_name":"Boris","role":"admin"}}""",
            ),
        )
        server.enqueue(MockResponse().setBody("""[{"id":1,"name":"Principal"}]"""))
        vm.onOidcCallback(code = "valid-code", error = null).join()

        assertEquals(AppRoute.AUTHENTICATED, vm.uiState.value.route)
        assertEquals("oidc-jwt-ok", storage.getAccessToken())

        // 4. Option FLAG_SECURE persistée
        vm.setScreenSecurity(true)
        assertTrue(storage.screenSecurityEnabled)
        assertTrue(vm.uiState.value.screenSecurityEnabled)
    }
}
