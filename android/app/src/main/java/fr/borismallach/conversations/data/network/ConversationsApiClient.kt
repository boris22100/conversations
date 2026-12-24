package fr.borismallach.conversations.data.network

import android.content.Context
import coil.ImageLoader
import fr.borismallach.conversations.BuildConfig
import fr.borismallach.conversations.data.model.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import okhttp3.ConnectionSpec
import okhttp3.CertificatePinner
import okhttp3.Headers
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.OutputStream
import java.net.URLEncoder
import java.util.concurrent.TimeUnit

class ApiException(
    val statusCode: Int,
    override val message: String,
) : IOException(message)

class ConversationsApiClient(
    private val baseUrlProvider: () -> String,
    private val tokenProvider: () -> String?,
    private val allowCleartextForTests: Boolean = false,
) {
    val json: Json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
        encodeDefaults = true
    }

    /**
     * A6 : épinglage de certificat optionnel (build dédié à une instance).
     * `CONVERSATIONS_PIN_SPKI` (Gradle) contient des hachages SPKI SHA-256
     * séparés par `|` (format OkHttp `sha256/...`). Les épingles s'appliquent à
     * l'hôte du serveur configuré au démarrage — prévu pour les déploiements
     * mono-instance avec autorité de certification privée.
     */
    private val certificatePinner: CertificatePinner? = buildCertificatePinner(baseUrlProvider)

    val httpClient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .pingInterval(25, TimeUnit.SECONDS)
        .apply { certificatePinner?.let { certificatePinner(it) } }
        .connectionSpecs(
            if (allowCleartextForTests) {
                listOf(ConnectionSpec.MODERN_TLS, ConnectionSpec.CLEARTEXT)
            } else {
                listOf(ConnectionSpec.MODERN_TLS)
            }
        )
        .addInterceptor { chain ->
            val reqBuilder = chain.request().newBuilder()
                .header("X-Client-Type", "mobile")
                .header("Accept", "application/json")
            val token = tokenProvider()
            if (!token.isNullOrBlank()) {
                reqBuilder.header("Authorization", "Bearer $token")
            }
            chain.proceed(reqBuilder.build())
        }
        .build()

    fun createAuthenticatedImageLoader(context: Context): ImageLoader =
        ImageLoader.Builder(context.applicationContext)
            .okHttpClient(httpClient)
            .build()

    fun resolveUrl(path: String): String {
        if (path.startsWith("https://") || path.startsWith("http://")) return path
        val base = normalizeBaseUrl(baseUrlProvider(), allowHttp = allowCleartextForTests)
        val suffix = if (path.startsWith("/")) path else "/$path"
        return "$base$suffix"
    }

    fun oidcLoginUrl(): String = "${resolveUrl("/api/auth/oidc/login")}?client=mobile"

    fun openWebSocket(listener: WebSocketListener): WebSocket {
        val httpBase = normalizeBaseUrl(baseUrlProvider(), allowHttp = allowCleartextForTests)
        val wsBase = when {
            httpBase.startsWith("https://") -> "wss://" + httpBase.removePrefix("https://")
            httpBase.startsWith("http://") -> "ws://" + httpBase.removePrefix("http://")
            else -> throw IllegalArgumentException("URL serveur invalide")
        }
        val req = Request.Builder().url("$wsBase/ws").build()
        return httpClient.newWebSocket(req, listener)
    }

    suspend fun getSetupStatus(): SetupStatusResponse = get("/api/setup-status")
    suspend fun getOidcConfig(): OidcConfigResponse = get("/api/auth/oidc/config")
    suspend fun login(payload: AuthRequest): AuthResponse = post("/api/auth/login", payload)
    suspend fun register(payload: AuthRequest): AuthResponse = post("/api/auth/register", payload)
    suspend fun exchangeOidcCode(code: String): OidcExchangeResponse = post("/api/auth/oidc/exchange", OidcExchangeRequest(code))
    suspend fun logout(): OkResponse = postEmpty("/api/auth/logout")
    suspend fun getMe(): UserProfile = get("/api/auth/me")

    suspend fun getSpaces(): List<SpaceDto> = get("/api/spaces")
    suspend fun getChannels(spaceId: Int): List<ChannelDto> = get("/api/channels?space_id=$spaceId")
    suspend fun getUsers(spaceId: Int): List<UserSummaryDto> = get("/api/users?space_id=$spaceId")
    suspend fun createChannel(payload: ChannelCreateRequest): ChannelDto = post("/api/channels", payload)
    suspend fun getOrCreateDm(targetUserId: Int, spaceId: Int): ChannelDto = postEmpty("/api/dm/$targetUserId?space_id=$spaceId")
    suspend fun markChannelRead(channelId: Int, lastReadMsgId: Int? = null): OkResponse = post("/api/channels/$channelId/read", ReadReceiptRequest(lastReadMsgId))
    suspend fun toggleMuteChannel(channelId: Int, muted: Boolean): MuteChannelResponse = post("/api/channels/$channelId/mute", MuteChannelRequest(muted))
    suspend fun startJitsi(channelId: Int): JitsiResponse = postEmpty("/api/channels/$channelId/jitsi")
    suspend fun syncMessages(afterId: Int, limit: Int = 100): SyncResponse = get("/api/sync?after_id=$afterId&limit=$limit")

    suspend fun getMessages(channelId: Int, limit: Int = 50): List<MessageDto> =
        getMessagesPage(channelId, limit = limit, beforeId = null).items

    suspend fun getMessagesPage(
        channelId: Int,
        limit: Int = 50,
        beforeId: Int? = null,
    ): PaginatedResult<MessageDto> {
        val query = buildString {
            append("/api/channels/$channelId/messages?limit=$limit")
            if (beforeId != null && beforeId > 0) append("&before_id=$beforeId")
        }
        val (items, headers) = getWithHeaders<List<MessageDto>>(query)
        val hasMore = headers["X-Has-More"].equals("true", ignoreCase = true)
        return PaginatedResult(items = items, hasMore = hasMore)
    }

    suspend fun sendMessageRest(
        channelId: Int,
        content: String,
        replyToId: Int? = null,
        clientMsgId: String? = null,
    ): MessageDto = post(
        "/api/channels/$channelId/messages",
        MessageCreateRequest(content = content, replyToId = replyToId, clientMsgId = clientMsgId),
    )

    suspend fun getPinnedMessages(channelId: Int): List<MessageDto> = get("/api/channels/$channelId/pins")
    suspend fun editMessage(messageId: Int, content: String): MessageEditResponse = patch("/api/messages/$messageId", MessageEditRequest(content))
    suspend fun deleteMessage(messageId: Int): OkResponse = delete("/api/messages/$messageId")
    suspend fun togglePin(messageId: Int): PinResponse = postEmpty("/api/messages/$messageId/pin")
    suspend fun toggleReaction(messageId: Int, emoji: String): ReactionResponse = post("/api/messages/$messageId/reactions", ReactionRequest(emoji))

    suspend fun searchMessages(
        query: String,
        spaceId: Int? = null,
        channelId: Int? = null,
        limit: Int = 25,
        offset: Int = 0,
    ): PaginatedResult<SearchResultDto> {
        val encodedQ = URLEncoder.encode(query.trim(), "UTF-8")
        val path = buildString {
            append("/api/search?q=$encodedQ&limit=$limit&offset=$offset")
            if (spaceId != null && spaceId > 0) append("&space_id=$spaceId")
            if (channelId != null && channelId > 0) append("&channel_id=$channelId")
        }
        val (items, headers) = getWithHeaders<List<SearchResultDto>>(path)
        val hasMore = headers["X-Has-More"].equals("true", ignoreCase = true)
        return PaginatedResult(items = items, hasMore = hasMore)
    }

    // --- Médias, Upload Multipart & Sondages (Lot 5A) ---
    suspend fun uploadChannelFile(
        channelId: Int,
        filename: String,
        mimeType: String,
        bytes: ByteArray,
        content: String = "",
        isVoice: Boolean = false,
    ): MessageDto {
        val mediaType = mimeType.toMediaTypeOrNull() ?: "application/octet-stream".toMediaType()
        val multipart = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("file", filename, bytes.toRequestBody(mediaType))
            .addFormDataPart("content", content)
            .addFormDataPart("is_voice", if (isVoice) "true" else "false")
            .build()
        return executeWithHeaders<MessageDto>(
            Request.Builder().url(resolveUrl("/api/channels/$channelId/upload")).post(multipart).build(),
        ).first
    }

    suspend fun getChannelMedia(
        channelId: Int,
        kind: String = "all",
        limit: Int = 60,
    ): List<ChannelMediaDto> = get("/api/channels/$channelId/media?kind=$kind&limit=$limit")

    /**
     * A1 : télécharge `path` en streaming vers `target` sans charger le corps en
     * mémoire (écriture atomique via un fichier `.part`). Lève une erreur si le
     * corps dépasse `maxBytes`. Retourne le nombre d'octets écrits.
     */
    suspend fun downloadToFile(
        path: String,
        target: File,
        maxBytes: Long,
    ): Long = withContext(Dispatchers.IO) {
        val parent = target.parentFile ?: error("Dossier de destination invalide.")
        parent.mkdirs()
        val tmp = File(parent, "${target.name}.part")
        try {
            val written = FileOutputStream(tmp).use { out ->
                downloadToStream(path, out, maxBytes)
            }
            if (written == 0L) error("Pièce jointe vide.")
            if (!tmp.renameTo(target)) {
                tmp.copyTo(target, overwrite = true)
                tmp.delete()
            }
            written
        } catch (t: Throwable) {
            tmp.delete()
            throw t
        }
    }

    private suspend fun downloadToStream(
        path: String,
        output: OutputStream,
        maxBytes: Long,
    ): Long = withContext(Dispatchers.IO) {
        val req = Request.Builder().url(resolveUrl(path)).get().build()
        httpClient.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) {
                val raw = resp.body?.string().orEmpty()
                val detail = runCatching { json.decodeFromString<ApiErrorResponse>(raw).detail }
                    .getOrNull()
                    ?.takeIf { it.isNotBlank() }
                    ?: "Erreur HTTP ${resp.code}"
                throw ApiException(resp.code, detail)
            }
            val input = resp.body?.byteStream() ?: error("Réponse vide.")
            var total = 0L
            val buf = ByteArray(64 * 1024)
            input.use { stream ->
                while (true) {
                    val n = stream.read(buf)
                    if (n == -1) break
                    total += n
                    if (total > maxBytes) {
                        error("Pièce jointe trop volumineuse (max ${maxBytes / (1024 * 1024)} Mo).")
                    }
                    output.write(buf, 0, n)
                }
            }
            total
        }
    }

    suspend fun downloadBytes(path: String): ByteArray = withContext(Dispatchers.IO) {
        val req = Request.Builder().url(resolveUrl(path)).get().build()
        httpClient.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) {
                val raw = resp.body?.string().orEmpty()
                val detail = runCatching { json.decodeFromString<ApiErrorResponse>(raw).detail }
                    .getOrNull()
                    ?.takeIf { it.isNotBlank() }
                    ?: "Erreur HTTP ${resp.code}"
                throw ApiException(resp.code, detail)
            }
            resp.body?.bytes() ?: ByteArray(0)
        }
    }

    suspend fun createPoll(channelId: Int, payload: PollCreateRequest): MessageDto =
        post("/api/channels/$channelId/polls", payload)

    suspend fun votePoll(pollId: Int, optionId: Int): PollActionResponse =
        post("/api/polls/$pollId/vote", PollVoteRequest(optionId))

    suspend fun closePoll(pollId: Int): PollActionResponse =
        postEmpty("/api/polls/$pollId/close")

    // --- Profil, Avatar & 2FA TOTP (Lot 5C) ---
    suspend fun updateProfile(payload: ProfileUpdateRequest): ProfileUpdateResponse =
        patch("/api/profile", payload)

    suspend fun uploadUserAvatar(filename: String, mimeType: String, bytes: ByteArray): UserProfile {
        val mediaType = mimeType.toMediaTypeOrNull() ?: "image/jpeg".toMediaType()
        val multipart = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("file", filename, bytes.toRequestBody(mediaType))
            .build()
        return executeWithHeaders<UserProfile>(
            Request.Builder().url(resolveUrl("/api/profile/avatar")).post(multipart).build(),
        ).first
    }

    suspend fun deleteUserAvatar(): UserProfile = delete("/api/profile/avatar")

    suspend fun setup2fa(): TotpSetupResponse = postEmpty("/api/profile/2fa/setup")

    suspend fun verify2fa(code: String, password: String): TotpVerifyResponse =
        post("/api/profile/2fa/verify", TotpVerifyRequest(code, password))

    suspend fun disable2fa(password: String): TotpDisableResponse =
        post("/api/profile/2fa/disable", TotpDisableRequest(password))

    // --- Espaces, Image d'Espace & Membres (Lot 5C) ---
    suspend fun createSpace(payload: SpaceCreateRequest): SpaceDto = post("/api/spaces", payload)

    suspend fun updateSpace(spaceId: Int, payload: SpaceUpdateRequest): SpaceDto =
        patch("/api/spaces/$spaceId", payload)

    suspend fun uploadSpaceAvatar(
        spaceId: Int,
        filename: String,
        mimeType: String,
        bytes: ByteArray,
    ): SpaceAvatarResponse {
        val mediaType = mimeType.toMediaTypeOrNull() ?: "image/jpeg".toMediaType()
        val multipart = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("file", filename, bytes.toRequestBody(mediaType))
            .build()
        return executeWithHeaders<SpaceAvatarResponse>(
            Request.Builder().url(resolveUrl("/api/spaces/$spaceId/avatar")).post(multipart).build(),
        ).first
    }

    suspend fun deleteSpaceAvatar(spaceId: Int): SpaceAvatarResponse =
        delete("/api/spaces/$spaceId/avatar")

    suspend fun deleteSpace(spaceId: Int): OkResponse = delete("/api/spaces/$spaceId")

    suspend fun getSpaceMembers(spaceId: Int): List<SpaceMemberDto> =
        get("/api/spaces/$spaceId/members")

    suspend fun addSpaceMember(spaceId: Int, username: String, role: String = "member"): OkResponse =
        post("/api/spaces/$spaceId/members", SpaceMemberAddRequest(username, role))

    suspend fun updateSpaceMemberRole(spaceId: Int, targetUserId: Int, role: String): OkResponse =
        patch("/api/spaces/$spaceId/members/$targetUserId", SpaceMemberRoleRequest(role))

    suspend fun removeSpaceMember(spaceId: Int, targetUserId: Int): OkResponse =
        delete("/api/spaces/$spaceId/members/$targetUserId")

    suspend fun joinSpaceByInvite(code: String): JoinSpaceResponse {
        val encoded = URLEncoder.encode(code.trim(), "UTF-8")
        return postEmpty("/api/invites/$encoded/join")
    }

    suspend fun registerUnifiedPush(
        endpoint: String,
        deviceLabel: String,
        p256dh: String = "",
        auth: String = "",
        discreet: Boolean = false,
    ): OkResponse =
        post(
            "/api/push/unifiedpush",
            UnifiedPushSubscribeRequest(
                endpoint = endpoint,
                deviceLabel = deviceLabel,
                p256dh = p256dh,
                auth = auth,
                discreet = discreet,
            ),
        )

    suspend fun unregisterUnifiedPush(endpoint: String): OkResponse =
        post("/api/push/unifiedpush/unsubscribe", UnifiedPushUnsubscribeRequest(endpoint))

    private suspend inline fun <reified T> get(path: String): T = getWithHeaders<T>(path).first
    private suspend inline fun <reified T> getWithHeaders(path: String): Pair<T, Headers> =
        executeWithHeaders(Request.Builder().url(resolveUrl(path)).get().build())

    private suspend inline fun <reified B, reified T> post(path: String, bodyObj: B): T {
        val body = json.encodeToString(bodyObj).toRequestBody(JSON_MEDIA)
        return executeWithHeaders<T>(Request.Builder().url(resolveUrl(path)).post(body).build()).first
    }

    private suspend inline fun <reified T> postEmpty(path: String): T {
        val body = ByteArray(0).toRequestBody(null)
        return executeWithHeaders<T>(Request.Builder().url(resolveUrl(path)).post(body).build()).first
    }

    private suspend inline fun <reified B, reified T> patch(path: String, bodyObj: B): T {
        val body = json.encodeToString(bodyObj).toRequestBody(JSON_MEDIA)
        return executeWithHeaders<T>(Request.Builder().url(resolveUrl(path)).patch(body).build()).first
    }

    private suspend inline fun <reified T> delete(path: String): T =
        executeWithHeaders<T>(Request.Builder().url(resolveUrl(path)).delete().build()).first

    private suspend inline fun <reified T> executeWithHeaders(request: Request): Pair<T, Headers> =
        withContext(Dispatchers.IO) {
            httpClient.newCall(request).execute().use { resp ->
                val raw = resp.body?.string().orEmpty()
                if (!resp.isSuccessful) {
                    val detail = runCatching { json.decodeFromString<ApiErrorResponse>(raw).detail }
                        .getOrNull()
                        ?.takeIf { it.isNotBlank() }
                        ?: "Erreur HTTP ${resp.code}"
                    throw ApiException(resp.code, detail)
                }
                json.decodeFromString<T>(raw) to resp.headers
            }
        }

    companion object {
        private val JSON_MEDIA = "application/json; charset=utf-8".toMediaType()

        /** A6 : construit le CertificatePinner si des épingles SPKI sont définies à la construction. */
        private fun buildCertificatePinner(baseUrlProvider: () -> String): CertificatePinner? {
            val pins = BuildConfig.PINNED_SPKI_SHA256.split("|")
                .map { it.trim() }
                .filter { it.isNotBlank() }
            if (pins.isEmpty()) return null
            val base = normalizeBaseUrl(baseUrlProvider(), allowHttp = false)
            val host = base.toHttpUrlOrNull()?.host
                ?: throw IllegalStateException(
                    "Épinglage de certificat activé : l'URL du serveur doit être connue au démarrage.",
                )
            return CertificatePinner.Builder().apply {
                pins.forEach { add(host, it) }
            }.build()
        }

        fun normalizeBaseUrl(raw: String, allowHttp: Boolean = false): String {
            val trimmed = raw.trim().trimEnd('/')
            require(trimmed.isNotEmpty()) { "Adresse du serveur requise." }
            val withScheme = if (trimmed.startsWith("https://") || trimmed.startsWith("http://")) {
                trimmed
            } else {
                "https://$trimmed"
            }
            val parsed = withScheme.toHttpUrlOrNull()
                ?: throw IllegalArgumentException("Adresse du serveur invalide.")
            if (!allowHttp && parsed.scheme != "https") {
                throw IllegalArgumentException("HTTPS requis pour se connecter au serveur.")
            }
            return parsed.toString().trimEnd('/')
        }
    }
}
