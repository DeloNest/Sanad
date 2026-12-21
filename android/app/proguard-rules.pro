# Sanad v2 R8 / ProGuard rules
-keepattributes Signature,InnerClasses,EnclosingMethod
-keep class app.secretary.** { *; }
-dontwarn okhttp3.**
-dontwarn okio.**
-dontwarn javax.annotation.**
