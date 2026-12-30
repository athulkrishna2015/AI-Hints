# Keep Chaquopy/Python entry points reachable from the JNI bridge.
-keep class com.chaquo.python.** { *; }
-keep class dev.aihints.companion.python.** { *; }

# Keep NanoHTTPD and silence optional dependency warnings under R8.
-keep class fi.iki.elonen.** { *; }
-dontwarn fi.iki.elonen.**
-dontwarn org.nanohttpd.**
-dontwarn okhttp3.**
-dontwarn okio.**
