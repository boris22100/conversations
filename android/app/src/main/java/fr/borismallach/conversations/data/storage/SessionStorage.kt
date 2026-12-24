package fr.borismallach.conversations.data.storage

interface SessionStorage {
    var serverUrl: String
    var darkTheme: Boolean
    var unifiedPushEndpoint: String
    var lastSpaceId: Int
    var lastChannelId: Int
    var outboxJson: String
    var cachedUserJson: String
        get() = ""
        set(_) {}

    fun getSavedServers(): List<String>
    fun rememberServer(url: String)
    fun forgetServer(url: String)
    fun saveAccessToken(token: String)
    fun getAccessToken(): String?
    fun clearAccessToken()
}
