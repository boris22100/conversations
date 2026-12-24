package fr.borismallach.conversations.data.storage

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.GeneralSecurityException
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class SecureTokenStore(context: Context) : SessionStorage {
    private val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    override var serverUrl: String
        get() = prefs.getString(KEY_SERVER_URL, "") ?: ""
        set(value) = prefs.edit().putString(KEY_SERVER_URL, value.trim().trimEnd('/')).apply()

    override var darkTheme: Boolean
        get() = prefs.getBoolean(KEY_DARK_THEME, true)
        set(value) = prefs.edit().putBoolean(KEY_DARK_THEME, value).apply()

    override var unifiedPushEndpoint: String
        get() = prefs.getString(KEY_UP_ENDPOINT, "") ?: ""
        set(value) = prefs.edit().putString(KEY_UP_ENDPOINT, value.trim()).apply()

    override var lastSpaceId: Int
        get() = prefs.getInt(KEY_LAST_SPACE_ID, 1)
        set(value) = prefs.edit().putInt(KEY_LAST_SPACE_ID, value).apply()

    override var lastChannelId: Int
        get() = prefs.getInt(KEY_LAST_CHANNEL_ID, -1)
        set(value) = prefs.edit().putInt(KEY_LAST_CHANNEL_ID, value).apply()

    override var outboxJson: String
        get() = prefs.getString(KEY_OUTBOX_JSON, "[]") ?: "[]"
        set(value) = prefs.edit().putString(KEY_OUTBOX_JSON, value).apply()

    override var cachedUserJson: String
        get() {
            val blob = prefs.getString(KEY_CACHED_USER_ENC, null) ?: return ""
            return try {
                decrypt(blob)
            } catch (_: GeneralSecurityException) {
                prefs.edit().remove(KEY_CACHED_USER_ENC).apply()
                ""
            } catch (_: IllegalArgumentException) {
                prefs.edit().remove(KEY_CACHED_USER_ENC).apply()
                ""
            }
        }
        set(value) {
            if (value.isBlank()) {
                prefs.edit().remove(KEY_CACHED_USER_ENC).apply()
            } else {
                prefs.edit().putString(KEY_CACHED_USER_ENC, encrypt(value)).apply()
            }
        }

    override fun getSavedServers(): List<String> =
        prefs.getStringSet(KEY_SAVED_SERVERS, emptySet())
            .orEmpty()
            .filter { it.isNotBlank() }
            .sorted()

    override fun rememberServer(url: String) {
        val cleaned = url.trim().trimEnd('/')
        if (cleaned.isEmpty()) return
        val updated = getSavedServers().toMutableSet().apply { add(cleaned) }
        prefs.edit()
            .putString(KEY_SERVER_URL, cleaned)
            .putStringSet(KEY_SAVED_SERVERS, updated)
            .apply()
    }

    override fun forgetServer(url: String) {
        val cleaned = url.trim().trimEnd('/')
        val updated = getSavedServers().filterNot { it == cleaned }.toSet()
        val editor = prefs.edit().putStringSet(KEY_SAVED_SERVERS, updated)
        if (serverUrl == cleaned) {
            editor.remove(KEY_SERVER_URL)
            editor.remove(KEY_ACCESS_TOKEN_ENC)
            editor.remove(KEY_CACHED_USER_ENC)
            editor.remove(KEY_UP_ENDPOINT)
            editor.remove(KEY_OUTBOX_JSON)
        }
        editor.apply()
    }

    override fun saveAccessToken(token: String) {
        val encrypted = encrypt(token)
        prefs.edit().putString(KEY_ACCESS_TOKEN_ENC, encrypted).apply()
    }

    override fun getAccessToken(): String? {
        val blob = prefs.getString(KEY_ACCESS_TOKEN_ENC, null) ?: return null
        return try {
            decrypt(blob)
        } catch (_: GeneralSecurityException) {
            clearAccessToken()
            null
        } catch (_: IllegalArgumentException) {
            clearAccessToken()
            null
        }
    }

    override fun clearAccessToken() {
        prefs.edit().remove(KEY_ACCESS_TOKEN_ENC).apply()
    }

    private fun getOrCreateKey(): SecretKey {
        val ks = KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }
        val existing = ks.getEntry(KEY_ALIAS, null) as? KeyStore.SecretKeyEntry
        if (existing != null) return existing.secretKey

        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE_PROVIDER)
        val spec = KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .build()
        gen.init(spec)
        return gen.generateKey()
    }

    private fun encrypt(plaintext: String): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val iv = cipher.iv
        val ciphertext = cipher.doFinal(plaintext.toByteArray(Charsets.UTF_8))
        val combined = ByteArray(iv.size + ciphertext.size)
        System.arraycopy(iv, 0, combined, 0, iv.size)
        System.arraycopy(ciphertext, 0, combined, iv.size, ciphertext.size)
        return Base64.encodeToString(combined, Base64.NO_WRAP)
    }

    private fun decrypt(encoded: String): String {
        val combined = Base64.decode(encoded, Base64.NO_WRAP)
        require(combined.size > GCM_IV_LENGTH) { "Payload chiffré invalide" }
        val iv = combined.copyOfRange(0, GCM_IV_LENGTH)
        val ciphertext = combined.copyOfRange(GCM_IV_LENGTH, combined.size)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), GCMParameterSpec(GCM_TAG_BITS, iv))
        return String(cipher.doFinal(ciphertext), Charsets.UTF_8)
    }

    companion object {
        private const val PREFS_NAME = "conversations_secure_store"
        private const val KEYSTORE_PROVIDER = "AndroidKeyStore"
        private const val KEY_ALIAS = "conversations_session_aes_gcm"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"
        private const val GCM_IV_LENGTH = 12
        private const val GCM_TAG_BITS = 128

        private const val KEY_SERVER_URL = "server_url"
        private const val KEY_SAVED_SERVERS = "saved_servers"
        private const val KEY_ACCESS_TOKEN_ENC = "access_token_enc"
        private const val KEY_CACHED_USER_ENC = "cached_user_enc"
        private const val KEY_DARK_THEME = "dark_theme"
        private const val KEY_UP_ENDPOINT = "up_endpoint"
        private const val KEY_LAST_SPACE_ID = "last_space_id"
        private const val KEY_LAST_CHANNEL_ID = "last_channel_id"
        private const val KEY_OUTBOX_JSON = "offline_outbox_json"
    }
}
