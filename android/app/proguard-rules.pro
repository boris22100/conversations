# kotlinx.serialization
-keepattributes *Annotation*, InnerClasses, Signature
-dontnote kotlinx.serialization.AnnotationsKt
-keepclassmembers class kotlinx.serialization.json.** {
    *** Companion;
}
-keepclasseswithmembers class kotlinx.serialization.json.** {
    kotlinx.serialization.KSerializer serializer(...);
}
-keep,includedescriptorclasses class fr.borismallach.conversations.data.model.**$$serializer { *; }
-keepclassmembers class fr.borismallach.conversations.data.model.** {
    *** Companion;
}
-keepclasseswithmembers class fr.borismallach.conversations.data.model.** {
    kotlinx.serialization.KSerializer serializer(...);
}
-keep class fr.borismallach.conversations.data.model.FlexibleBooleanSerializer { *; }
-keep class fr.borismallach.conversations.data.model.PollOptionSerializer { *; }

# UnifiedPush connector & service
-keep class fr.borismallach.conversations.push.ConversationsPushService { *; }
-keep class fr.borismallach.conversations.push.NotificationActionReceiver { *; }
-keep class org.unifiedpush.** { *; }
-dontwarn org.unifiedpush.**

# OkHttp / Coil
-dontwarn okhttp3.**
-dontwarn okio.**
-dontwarn org.conscrypt.**
-dontwarn org.bouncycastle.**
-dontwarn org.openjsse.**

# WorkManager
-keep class fr.borismallach.conversations.sync.OutboxFlushWorker { *; }
