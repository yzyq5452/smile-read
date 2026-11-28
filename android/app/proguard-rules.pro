-keepattributes *Annotation*

-keep class com.smileread.app.MainActivity$JsBridge {
    @android.webkit.JavascriptInterface <methods>;
}

-keepclassmembers class com.smileread.app.MainActivity$JsBridge {
    @android.webkit.JavascriptInterface <methods>;
}
