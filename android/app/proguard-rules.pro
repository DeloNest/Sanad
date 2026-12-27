# Sanad v4 R8 / ProGuard Hardened Rules (prevents Release APK crashes)
-keepattributes Signature,InnerClasses,EnclosingMethod,SourceFile,LineNumberTable
-keep class app.secretary.** { *; }

# Google Tink & EncryptedSharedPreferences (CRITICAL: prevents runtime crash on startup)
-keep class com.google.crypto.tink.** { *; }
-keep class androidx.security.crypto.** { *; }
-keep class com.google.protobuf.** { *; }
-dontwarn com.google.crypto.tink.**
-dontwarn com.google.errorprone.annotations.**

# Biometric, WorkManager & Lifecycle
-keep class androidx.biometric.** { *; }
-keep class androidx.work.** { *; }
-keep class * extends androidx.work.ListenableWorker {
    public <init>(android.content.Context, androidx.work.WorkerParameters);
}

# ML Kit Barcode Scanner & ZXing
-keep class com.google.mlkit.** { *; }
-keep class com.google.android.gms.** { *; }
-keep class com.google.zxing.** { *; }
-dontwarn com.google.mlkit.**
-dontwarn com.google.android.gms.**

# OkHttp, Okio & Coroutines
-keep class okhttp3.** { *; }
-keep class okio.** { *; }
-keepnames class kotlinx.coroutines.internal.MainDispatcherFactory {}
-keepnames class kotlinx.coroutines.CoroutineExceptionHandler {}
-dontwarn okhttp3.**
-dontwarn okio.**
-dontwarn javax.annotation.**
-dontwarn org.conscrypt.**
-dontwarn org.bouncycastle.**
-dontwarn org.openjsse.**
