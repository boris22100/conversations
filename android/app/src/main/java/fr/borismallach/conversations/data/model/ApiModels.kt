package fr.borismallach.conversations.data.model

import kotlinx.serialization.KSerializer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.descriptors.PrimitiveKind
import kotlinx.serialization.descriptors.PrimitiveSerialDescriptor
import kotlinx.serialization.descriptors.SerialDescriptor
import kotlinx.serialization.descriptors.buildClassSerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonDecoder
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

object FlexibleBooleanSerializer : KSerializer<Boolean> {
    override val descriptor: SerialDescriptor =
        PrimitiveSerialDescriptor("FlexibleBoolean", PrimitiveKind.BOOLEAN)

    override fun serialize(encoder: Encoder, value: Boolean) {
        encoder.encodeBoolean(value)
    }

    override fun deserialize(decoder: Decoder): Boolean {
        val jsonDecoder = decoder as? JsonDecoder ?: return decoder.decodeBoolean()
        val element = jsonDecoder.decodeJsonElement() as? JsonPrimitive ?: return false
        element.booleanOrNull?.let { return it }
        element.intOrNull?.let { return it != 0 }
        return element.content.equals("true", ignoreCase = true) || element.content == "1"
    }
}

object PollOptionSerializer : KSerializer<PollOptionDto> {
    override val descriptor: SerialDescriptor = buildClassSerialDescriptor("PollOptionDto")

    override fun serialize(encoder: Encoder, value: PollOptionDto) {
        throw UnsupportedOperationException("PollOptionDto est en lecture seule")
    }

    override fun deserialize(decoder: Decoder): PollOptionDto {
        val obj = (decoder as JsonDecoder).decodeJsonElement().jsonObject
        val id = obj["id"]?.jsonPrimitive?.intOrNull ?: 0
        val label = obj["label"]?.jsonPrimitive?.contentOrNull ?: ""

        val parsedVoterIds = buildList {
            for (key in listOf("voter_ids", "voters", "votes")) {
                val el = obj[key]
                if (el is JsonArray) {
                    el.forEach { item ->
                        when (item) {
                            is JsonPrimitive -> item.intOrNull?.let { add(it) }
                            is JsonObject -> {
                                val uid = item["user_id"]?.jsonPrimitive?.intOrNull
                                    ?: item["id"]?.jsonPrimitive?.intOrNull
                                if (uid != null) add(uid)
                            }
                            else -> Unit
                        }
                    }
                    if (isNotEmpty()) break
                }
            }
        }.distinct()

        val countFromField = (obj["votes"] as? JsonPrimitive)?.intOrNull
            ?: (obj["vote_count"] as? JsonPrimitive)?.intOrNull
            ?: (obj["count"] as? JsonPrimitive)?.intOrNull
        val voteCount = countFromField ?: parsedVoterIds.size

        val votedFlag = (obj["voted"] as? JsonPrimitive)?.let { p ->
            p.booleanOrNull ?: p.intOrNull?.let { it != 0 }
        } ?: false

        return PollOptionDto(
            id = id,
            label = label,
            votes = voteCount,
            voterIds = parsedVoterIds,
            voted = votedFlag,
        )
    }
}

@Serializable
data class ApiErrorResponse(
    val detail: String = "Erreur serveur",
)

@Serializable
data class SetupStatusResponse(
    @SerialName("needs_setup") val needsSetup: Boolean = false,
)

@Serializable
data class OidcConfigResponse(
    val enabled: Boolean = false,
    @SerialName("provider_name") val providerName: String = "SSO",
)

@Serializable
data class AuthRequest(
    val username: String,
    val password: String,
    @SerialName("invite_code") val inviteCode: String = "",
    @SerialName("totp_code") val totpCode: String = "",
)

@Serializable
data class AuthResponse(
    val id: Int? = null,
    val username: String = "",
    @SerialName("display_name") val displayName: String = "",
    val bio: String = "",
    @SerialName("avatar_url") val avatarUrl: String = "",
    val role: String = "member",
    val status: String = "online",
    @SerialName("auto_away_minutes") val autoAwayMinutes: Int = 10,
    @SerialName("vip_user_ids") val vipUserIds: List<Int> = emptyList(),
    @Serializable(with = FlexibleBooleanSerializer::class)
    @SerialName("totp_enabled") val totpEnabled: Boolean = false,
    @SerialName("requires_2fa") val requires2fa: Boolean = false,
    @SerialName("access_token") val accessToken: String? = null,
    @SerialName("token_type") val tokenType: String? = null,
)

@Serializable
data class OidcExchangeRequest(
    val code: String,
)

@Serializable
data class OidcExchangeResponse(
    @SerialName("access_token") val accessToken: String,
    @SerialName("token_type") val tokenType: String = "bearer",
    val user: UserProfile,
)

@Serializable
data class UserProfile(
    val id: Int,
    val username: String,
    @SerialName("display_name") val displayName: String = "",
    val bio: String = "",
    @SerialName("avatar_url") val avatarUrl: String = "",
    val role: String = "member",
    val status: String = "online",
    @SerialName("auto_away_minutes") val autoAwayMinutes: Int = 10,
    @SerialName("vip_user_ids") val vipUserIds: List<Int> = emptyList(),
    @Serializable(with = FlexibleBooleanSerializer::class)
    @SerialName("totp_enabled") val totpEnabled: Boolean = false,
)

@Serializable
data class UserSummaryDto(
    val id: Int,
    val username: String,
    @SerialName("display_name") val displayName: String = "",
    val bio: String = "",
    @SerialName("avatar_url") val avatarUrl: String = "",
    val role: String = "member",
    val status: String = "offline",
    @SerialName("effective_status") val effectiveStatus: String? = null,
) {
    val label: String get() = displayName.ifBlank { username }
}

@Serializable
data class SpaceDto(
    val id: Int,
    val name: String,
    val slug: String = "",
    val description: String = "",
    val icon: String = "",
    @SerialName("avatar_url") val avatarUrl: String = "",
    @SerialName("my_role") val myRole: String = "member",
    @SerialName("member_count") val memberCount: Int = 1,
    @SerialName("unread_count") val unreadCount: Int = 0,
)

@Serializable
data class ChannelDto(
    val id: Int,
    @SerialName("space_id") val spaceId: Int = 1,
    val name: String,
    val type: String = "public",
    @Serializable(with = FlexibleBooleanSerializer::class)
    val muted: Boolean = false,
    @SerialName("unread_count") val unreadCount: Int = 0,
    @SerialName("dm_user_id") val dmUserId: Int? = null,
)

@Serializable
data class ChannelCreateRequest(
    val name: String,
    val type: String = "public",
    @SerialName("member_ids") val memberIds: List<Int> = emptyList(),
    @SerialName("space_id") val spaceId: Int = 1,
)

@Serializable
data class ReadReceiptRequest(
    @SerialName("last_read_msg_id") val lastReadMsgId: Int? = null,
)

@Serializable
data class MuteChannelRequest(
    val muted: Boolean,
)

@Serializable
data class MuteChannelResponse(
    val ok: Boolean = true,
    @SerialName("channel_id") val channelId: Int = 0,
    val muted: Boolean = false,
)

@Serializable
data class JitsiResponse(
    val url: String,
)

@Serializable
data class AttachmentDto(
    val id: Int,
    val filename: String,
    @SerialName("mime_type") val mimeType: String = "",
    val size: Long = 0L,
    @Serializable(with = FlexibleBooleanSerializer::class)
    @SerialName("is_voice") val isVoice: Boolean = false,
)

@Serializable
data class ChannelMediaDto(
    val id: Int,
    @SerialName("message_id") val messageId: Int = 0,
    val filename: String,
    @SerialName("mime_type") val mimeType: String = "",
    val size: Long = 0L,
    @Serializable(with = FlexibleBooleanSerializer::class)
    @SerialName("is_voice") val isVoice: Boolean = false,
    @SerialName("created_at") val createdAt: String = "",
    val username: String = "",
) {
    fun toAttachment(): AttachmentDto = AttachmentDto(
        id = id,
        filename = filename,
        mimeType = mimeType,
        size = size,
        isVoice = isVoice,
    )
}

@Serializable
data class ReplyToDto(
    val id: Int,
    val username: String = "",
    val content: String = "",
    @Serializable(with = FlexibleBooleanSerializer::class)
    val deleted: Boolean = false,
)

@Serializable(with = PollOptionSerializer::class)
data class PollOptionDto(
    val id: Int,
    val label: String,
    val votes: Int = 0,
    val voterIds: List<Int> = emptyList(),
    val voted: Boolean = false,
) {
    fun isVotedBy(userId: Int): Boolean = voted || userId in voterIds
}

@Serializable
data class PollDto(
    val id: Int,
    @SerialName("created_by") val createdBy: Int = 0,
    val question: String,
    @Serializable(with = FlexibleBooleanSerializer::class)
    val multiple: Boolean = false,
    @Serializable(with = FlexibleBooleanSerializer::class)
    val closed: Boolean = false,
    @SerialName("total_votes") val totalVotes: Int? = null,
    val options: List<PollOptionDto> = emptyList(),
) {
    val computedTotalVotes: Int get() = totalVotes ?: options.sumOf { it.votes }
}

@Serializable
data class PollCreateRequest(
    val question: String,
    val options: List<String>,
    val multiple: Boolean = false,
)

@Serializable
data class PollVoteRequest(
    @SerialName("option_id") val optionId: Int,
)

@Serializable
data class PollActionResponse(
    val ok: Boolean = true,
    val poll: PollDto? = null,
)

@Serializable
data class ReactionUserDto(
    @SerialName("user_id") val userId: Int,
    val username: String = "",
)

@Serializable
data class MessageDto(
    val id: Int,
    @SerialName("channel_id") val channelId: Int,
    @SerialName("user_id") val userId: Int,
    val username: String,
    @SerialName("avatar_url") val avatarUrl: String = "",
    @Serializable(with = FlexibleBooleanSerializer::class)
    @SerialName("is_webhook") val isWebhook: Boolean = false,
    val content: String = "",
    @SerialName("created_at") val createdAt: String = "",
    @SerialName("edited_at") val editedAt: String? = null,
    @Serializable(with = FlexibleBooleanSerializer::class)
    val pinned: Boolean = false,
    @SerialName("reply_to_id") val replyToId: Int? = null,
    @SerialName("reply_to") val replyTo: ReplyToDto? = null,
    val attachments: List<AttachmentDto> = emptyList(),
    val reactions: Map<String, List<ReactionUserDto>> = emptyMap(),
    val poll: PollDto? = null,
)

@Serializable
data class MessageEditRequest(
    val content: String,
)

@Serializable
data class MessageEditResponse(
    val ok: Boolean = true,
    val id: Int = 0,
    val content: String = "",
    @SerialName("edited_at") val editedAt: String? = null,
)

@Serializable
data class PinResponse(
    val ok: Boolean = true,
    @SerialName("message_id") val messageId: Int = 0,
    val pinned: Boolean = false,
)

@Serializable
data class ReactionRequest(
    val emoji: String,
)

@Serializable
data class ReactionResponse(
    val ok: Boolean = true,
    val reactions: Map<String, List<ReactionUserDto>> = emptyMap(),
)

@Serializable
data class SearchResultDto(
    val id: Int,
    @SerialName("channel_id") val channelId: Int,
    @SerialName("channel_name") val channelName: String = "",
    @SerialName("channel_type") val channelType: String = "public",
    val username: String = "",
    val content: String = "",
    @SerialName("created_at") val createdAt: String = "",
)

@Serializable
data class SyncResponse(
    val messages: List<MessageDto> = emptyList(),
    @SerialName("has_more") val hasMore: Boolean = false,
    @SerialName("latest_id") val latestId: Int = 0,
    val statuses: Map<String, String> = emptyMap(),
)

@Serializable
data class OutboxMessage(
    val id: String,
    @SerialName("channel_id") val channelId: Int,
    val content: String,
    @SerialName("reply_to_id") val replyToId: Int? = null,
    @SerialName("created_ms") val createdMs: Long = 0L,
)

@Serializable
data class UnifiedPushSubscribeRequest(
    val endpoint: String,
    @SerialName("device_label") val deviceLabel: String = "",
    val p256dh: String = "",
    val auth: String = "",
    val discreet: Boolean = false,
)

@Serializable
data class UnifiedPushUnsubscribeRequest(
    val endpoint: String,
)

@Serializable
data class OkResponse(
    val ok: Boolean = true,
)

data class PaginatedResult<T>(
    val items: List<T>,
    val hasMore: Boolean,
)
@Serializable
data class ProfileUpdateRequest(
    @SerialName("display_name") val displayName: String = "",
    val bio: String = "",
    val status: String = "online",
    @SerialName("auto_away_minutes") val autoAwayMinutes: Int = 10,
    @SerialName("vip_user_ids") val vipUserIds: List<Int> = emptyList(),
    @SerialName("current_password") val currentPassword: String? = null,
    @SerialName("new_password") val newPassword: String? = null,
)

@Serializable
data class ProfileUpdateResponse(
    val id: Int = 0,
    val username: String = "",
    @SerialName("display_name") val displayName: String = "",
    val bio: String = "",
    val role: String = "member",
    val status: String = "online",
    @SerialName("auto_away_minutes") val autoAwayMinutes: Int = 10,
    @SerialName("vip_user_ids") val vipUserIds: List<Int> = emptyList(),
    @SerialName("access_token") val accessToken: String? = null,
    @SerialName("token_type") val tokenType: String? = null,
)

@Serializable
data class TotpSetupResponse(
    val secret: String = "",
    @SerialName("otpauth_url") val otpauthUrl: String = "",
    @SerialName("qr_svg") val qrSvg: String = "",
)

@Serializable
data class TotpVerifyRequest(
    val code: String,
    val password: String,
)

@Serializable
data class TotpVerifyResponse(
    val ok: Boolean = true,
    @Serializable(with = FlexibleBooleanSerializer::class)
    @SerialName("totp_enabled") val totpEnabled: Boolean = true,
    @SerialName("backup_codes") val backupCodes: List<String> = emptyList(),
    @SerialName("access_token") val accessToken: String? = null,
    @SerialName("token_type") val tokenType: String? = null,
)

@Serializable
data class TotpDisableRequest(
    val password: String,
)

@Serializable
data class TotpDisableResponse(
    val ok: Boolean = true,
    @Serializable(with = FlexibleBooleanSerializer::class)
    @SerialName("totp_enabled") val totpEnabled: Boolean = false,
    @SerialName("access_token") val accessToken: String? = null,
    @SerialName("token_type") val tokenType: String? = null,
)

@Serializable
data class SpaceCreateRequest(
    val name: String,
    val description: String = "",
    val icon: String = "",
)

@Serializable
data class SpaceUpdateRequest(
    val name: String? = null,
    val description: String? = null,
    val icon: String? = null,
)

@Serializable
data class SpaceAvatarResponse(
    val ok: Boolean = true,
    @SerialName("avatar_url") val avatarUrl: String = "",
)

@Serializable
data class SpaceMemberDto(
    val id: Int,
    val username: String,
    @SerialName("display_name") val displayName: String = "",
    @SerialName("avatar_url") val avatarUrl: String = "",
    @SerialName("space_role") val spaceRole: String = "member",
    @SerialName("joined_at") val joinedAt: String = "",
    @SerialName("effective_status") val effectiveStatus: String = "offline",
) {
    val label: String get() = displayName.ifBlank { username }
}

@Serializable
data class SpaceMemberAddRequest(
    val username: String,
    val role: String = "member",
)

@Serializable
data class SpaceMemberRoleRequest(
    val role: String,
)

@Serializable
data class JoinSpaceResponse(
    val ok: Boolean = true,
    val space: SpaceDto? = null,
)
@Serializable
data class UnifiedPushPayload(
    val title: String = "Conversations",
    val body: String = "",
    @SerialName("channel_id") val channelId: Int = 0,
    @SerialName("space_id") val spaceId: Int = 1,
    @SerialName("channel_name") val channelName: String = "",
    val sender: String = "",
    @Serializable(with = FlexibleBooleanSerializer::class)
    val mention: Boolean = false,
    @Serializable(with = FlexibleBooleanSerializer::class)
    val discreet: Boolean = false,
)
@Serializable
data class MessageCreateRequest(
    val content: String,
    @SerialName("reply_to_id") val replyToId: Int? = null,
    @SerialName("client_msg_id") val clientMsgId: String? = null,
)
