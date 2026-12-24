package fr.borismallach.conversations.ui.auth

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
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

private class InMemorySessionStorage : SessionStorage {
    override var serverUrl: String = ""
    override var darkTheme: Boolean = true
    override var unifiedPushEndpoint: String = ""
    override var lastSpaceId: Int = 1
    override var lastChannelId: Int = -1
    override var outboxJson: String = "[]"
    private val servers = linkedSetOf<String>()
    private var token: String? = null

    override fun getSavedServers(): List<String> = servers.toList()
    override fun rememberServer(url: String) {
        val c = url.trim().trimEnd('/')
        serverUrl = c
        if (c.isNotEmpty()) servers.add(c)
    }
    override fun forgetServer(url: String) {
        val c = url.trim().trimEnd('/')
        servers.remove(c)
        if (serverUrl == c) {
            serverUrl = ""
            token = null
        }
    }
    override fun saveAccessToken(token: String) { this.token = token }
    override fun getAccessToken(): String? = token
    override fun clearAccessToken() { token = null }
}

@OptIn(ExperimentalCoroutinesApi::class)
class AuthViewModelTest {
    private val testDispatcher = UnconfinedTestDispatcher()
    private lateinit var server: MockWebServer
    private lateinit var baseUrl: String
    private lateinit var storage: InMemorySessionStorage

    @Before
    fun setUp() {
        Dispatchers.setMain(testDispatcher)
        server = MockWebServer()
        server.start()
        baseUrl = server.url("/").toString().trimEnd('/')
        storage = InMemorySessionStorage()
    }

    @After
    fun tearDown() {
        server.shutdown()
        Dispatchers.resetMain()
    }

    @Test
    fun serverProbeDetectsFirstRunSetupAndOidc() = runTest {
        val vm = AuthViewModel(storage, allowCleartextForTests = true)
        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"needs_setup":true}"""))
        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"enabled":true,"provider_name":"Stalwart"}"""))

        vm.submitServer(baseUrl).join()

        val state = vm.uiState.value
        assertEquals(AppRoute.AUTH, state.route)
        assertEquals(AuthTab.REGISTER, state.authTab)
        assertTrue(state.needsSetup)
        assertTrue(state.oidcEnabled)
        assertEquals("Stalwart", state.oidcProviderName)
        assertEquals(listOf(baseUrl), storage.getSavedServers())
    }

    @Test
    fun loginWithTwoFactorTransitionsAndClearsPasswordAfterSuccess() = runTest {
        storage.rememberServer(baseUrl)
        val vm = AuthViewModel(storage, allowCleartextForTests = true)
        vm.updateUsername("boris")
        vm.updatePassword("strongpass123")

        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"requires_2fa":true,"username":"boris"}"""))
        vm.submitLogin().join()
        assertEquals(AppRoute.TWO_FACTOR, vm.uiState.value.route)
        assertNull(storage.getAccessToken())

        vm.updateTotpCode("123 456")
        server.enqueue(
            MockResponse().setResponseCode(200).setBody(
                """{"id":1,"username":"boris","role":"admin","access_token":"tok-2fa","token_type":"bearer"}""",
            ),
        )
        server.enqueue(MockResponse().setResponseCode(200).setBody("""[{"id":1,"name":"Principal"}]"""))
        vm.submitTwoFactor().join()

        val state = vm.uiState.value
        assertEquals(AppRoute.AUTHENTICATED, state.route)
        assertEquals("tok-2fa", storage.getAccessToken())
        assertEquals("", state.password)
        assertEquals("", state.totpCode)
        assertEquals(1, state.spaces.size)
    }

    @Test
    fun oidcCallbackExchangeAndErrorMapping() = runTest {
        storage.rememberServer(baseUrl)
        val vm = AuthViewModel(storage, allowCleartextForTests = true)

        vm.oidcLoginUrl()
        vm.onOidcCallback(code = null, error = "provision_disabled").join()
        assertEquals(AppRoute.AUTH, vm.uiState.value.route)
        assertTrue(vm.uiState.value.errorMessage!!.contains("désactivée"))

        server.enqueue(
            MockResponse().setResponseCode(200).setBody(
                """{"access_token":"tok-oidc","token_type":"bearer","user":{"id":2,"username":"sso_boris","role":"member"}}""",
            ),
        )
        server.enqueue(MockResponse().setResponseCode(200).setBody("[]"))
        vm.oidcLoginUrl()
        vm.onOidcCallback(code = "one-time-code", error = null).join()

        assertEquals(AppRoute.AUTHENTICATED, vm.uiState.value.route)
        assertEquals("tok-oidc", storage.getAccessToken())
        assertEquals("sso_boris", vm.uiState.value.currentUser?.username)
    }

    @Test
    fun expiredTokenOnBootstrapClearsSessionAndLogoutRevokes() = runTest {
        storage.rememberServer(baseUrl)
        storage.saveAccessToken("expired-jwt")
        val vm = AuthViewModel(storage, allowCleartextForTests = true)

        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"Session expirée"}"""))
        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"needs_setup":false}"""))
        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"enabled":false}"""))
        vm.bootstrap().join()

        assertEquals(AppRoute.AUTH, vm.uiState.value.route)
        assertNull(storage.getAccessToken())
        assertFalse(vm.uiState.value.isLoading)

        storage.saveAccessToken("live-jwt")
        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"ok":true}"""))
        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"needs_setup":false}"""))
        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"enabled":false}"""))
        vm.logout().join()

        assertEquals(AppRoute.AUTH, vm.uiState.value.route)
        assertNull(storage.getAccessToken())
        assertNull(vm.uiState.value.currentUser)
    }
}
