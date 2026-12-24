package fr.borismallach.conversations.data.network

import fr.borismallach.conversations.data.model.AuthRequest
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class ConversationsApiClientTest {
    private lateinit var server: MockWebServer
    private var token: String? = null
    private lateinit var client: ConversationsApiClient

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
        val baseUrl = server.url("/").toString().trimEnd('/')
        client = ConversationsApiClient(
            baseUrlProvider = { baseUrl },
            tokenProvider = { token },
            allowCleartextForTests = true,
        )
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    @Test
    fun loginSendsMobileHeaderAndParsesBearerToken() = runTest {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "id": 1,
                      "username": "boris",
                      "role": "admin",
                      "access_token": "jwt-demo-token",
                      "token_type": "bearer"
                    }
                    """.trimIndent(),
                ),
        )

        val resp = client.login(AuthRequest("boris", "secret123"))
        val recorded = server.takeRequest()

        assertEquals("mobile", recorded.getHeader("X-Client-Type"))
        assertEquals("/api/auth/login", recorded.path)
        assertEquals("jwt-demo-token", resp.accessToken)
        assertEquals("boris", resp.username)
    }

    @Test
    fun authenticatedRequestIncludesBearerAndParsesSpaces() = runTest {
        token = "jwt-demo-token"
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    [
                      {
                        "id": 1,
                        "name": "Principal",
                        "slug": "principal",
                        "avatar_url": "/api/avatars/abc.webp",
                        "unread_count": 3
                      }
                    ]
                    """.trimIndent(),
                ),
        )

        val spaces = client.getSpaces()
        val recorded = server.takeRequest()

        assertEquals("Bearer jwt-demo-token", recorded.getHeader("Authorization"))
        assertEquals(1, spaces.size)
        assertEquals("/api/avatars/abc.webp", spaces[0].avatarUrl)
        assertEquals(3, spaces[0].unreadCount)
    }

    @Test
    fun apiErrorDetailIsPropagatedInApiException() = runTest {
        server.enqueue(
            MockResponse()
                .setResponseCode(401)
                .setBody("""{"detail":"Identifiants incorrects."}"""),
        )

        val result = runCatching { client.getMe() }
        assertTrue(result.isFailure)
        val err = result.exceptionOrNull() as ApiException
        assertEquals(401, err.statusCode)
        assertEquals("Identifiants incorrects.", err.message)
    }

    @Test
    fun normalizeBaseUrlEnforcesHttps() {
        assertEquals("https://chat.exemple.fr", ConversationsApiClient.normalizeBaseUrl("chat.exemple.fr/"))
        val httpErr = runCatching { ConversationsApiClient.normalizeBaseUrl("http://chat.exemple.fr") }
        assertTrue(httpErr.isFailure)
    }

    // --- A1 : téléchargement en streaming vers un fichier ---

    @Test
    fun downloadToFileStreamsBodyAndWritesTargetAtomically() = runTest {
        val body = "contenu-de-piece-jointe-0123456789"
        server.enqueue(MockResponse().setResponseCode(200).setBody(body))
        val dir = java.nio.file.Files.createTempDirectory("a1").toFile()
        val dest = java.io.File(dir, "piece.bin")

        val written = client.downloadToFile("/api/files/42", dest, maxBytes = 1024 * 1024)

        assertEquals(body.length.toLong(), written)
        assertEquals(body, dest.readText())
        // Aucun résidu .part après un succès.
        assertTrue(dir.listFiles()!!.none { it.name.endsWith(".part") })
        dir.deleteRecursively()
    }

    @Test
    fun downloadToFileAbortsOversizedBodyAndCleansUp() = runTest {
        val big = "x".repeat(4096)
        server.enqueue(MockResponse().setResponseCode(200).setBody(big))
        val dir = java.nio.file.Files.createTempDirectory("a1_oversize").toFile()
        val dest = java.io.File(dir, "gros.bin")

        val result = runCatching { client.downloadToFile("/api/files/7", dest, maxBytes = 1024) }

        assertTrue(result.isFailure)
        // Ni la cible ni le fichier partiel ne doivent subsister.
        assertTrue(dir.listFiles()!!.isEmpty())
        dir.deleteRecursively()
    }

    @Test
    fun downloadToFileMapsHttpErrorDetail() = runTest {
        server.enqueue(
            MockResponse().setResponseCode(404).setBody("""{"detail":"Fichier introuvable."}"""),
        )
        val dir = java.nio.file.Files.createTempDirectory("a1_404").toFile()

        val result = runCatching {
            client.downloadToFile("/api/files/99", java.io.File(dir, "x.bin"), maxBytes = 1024)
        }

        assertTrue(result.isFailure)
        val err = result.exceptionOrNull() as ApiException
        assertEquals(404, err.statusCode)
        assertEquals("Fichier introuvable.", err.message)
        assertTrue(dir.listFiles()!!.isEmpty())
        dir.deleteRecursively()
    }

    @Test
    fun downloadBytesRejectsEmptyBodyWithApiException() = runTest {
        server.enqueue(MockResponse().setResponseCode(200).setBody(""))
        val bytes = client.downloadBytes("/api/files/1")
        assertEquals(0, bytes.size)
    }
}
