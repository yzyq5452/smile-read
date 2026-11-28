package com.smileread.app

import android.annotation.SuppressLint
import android.content.Context
import android.content.res.Configuration
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.webkit.WebViewAssetLoader
import org.json.JSONObject

class MainActivity : AppCompatActivity() {

    private lateinit var rootContainer: FrameLayout
    private lateinit var webView: WebView
    private lateinit var audioCache: AudioDiskCache
    private lateinit var assetLoader: WebViewAssetLoader
    private val prefs by lazy {
        applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    }
    private var lastBackPressedAt = 0L

    companion object {
        private const val ENTRY_URL = "https://appassets.androidplatform.net/assets/index.html"
        private const val PREFS_NAME = "smileread_prefs"
        private const val LIGHT_BG = "#F7F4ED"
        private const val DARK_BG = "#171716"
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        WindowCompat.setDecorFitsSystemWindows(window, false)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            window.attributes = window.attributes.apply {
                layoutInDisplayCutoutMode =
                    WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            }
        }
        applySystemBarTheme(isDark = false)

        audioCache = AudioDiskCache(cacheDir)
        assetLoader = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this))
            .build()

        rootContainer = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor(LIGHT_BG))
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        }

        webView = WebView(this).apply {
            setBackgroundColor(Color.parseColor(LIGHT_BG))
            overScrollMode = WebView.OVER_SCROLL_NEVER
            layoutParams = FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT
            )
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                databaseEnabled = true
                mediaPlaybackRequiresUserGesture = false
                allowFileAccess = false
                allowContentAccess = false
                cacheMode = WebSettings.LOAD_DEFAULT
                mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
                textZoom = 100
                useWideViewPort = true
                loadWithOverviewMode = true
            }
            addJavascriptInterface(JsBridge(), "SmileReadAndroid")
            webChromeClient = WebChromeClient()
            webViewClient = object : WebViewClient() {
                override fun shouldInterceptRequest(
                    view: WebView?,
                    request: WebResourceRequest
                ): WebResourceResponse? {
                    val uri = request.url
                    if (uri.host.equals("appassets.androidplatform.net", ignoreCase = true)) {
                        val res = assetLoader.shouldInterceptRequest(uri)
                        if (res != null && uri.path?.endsWith(".woff2", ignoreCase = true) == true) {
                            res.mimeType = "font/woff2"
                            val mergedHeaders = HashMap<String, String>()
                            res.responseHeaders?.let { mergedHeaders.putAll(it) }
                            mergedHeaders["Access-Control-Allow-Origin"] = "*"
                            res.responseHeaders = mergedHeaders
                        }
                        return res
                    }
                    return audioCache.serveOrPrefetch(request)
                }
            }
        }

        CookieManager.getInstance().apply {
            setAcceptCookie(true)
            setAcceptThirdPartyCookies(webView, true)
        }

        rootContainer.addView(webView)
        setContentView(rootContainer)

        ViewCompat.setOnApplyWindowInsetsListener(rootContainer) { view, windowInsets ->
            val safeInsets = windowInsets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()
            )
            val imeInsets = windowInsets.getInsets(WindowInsetsCompat.Type.ime())
            view.setPadding(
                safeInsets.left,
                safeInsets.top,
                safeInsets.right,
                maxOf(safeInsets.bottom, imeInsets.bottom)
            )
            WindowInsetsCompat.CONSUMED
        }
        ViewCompat.requestApplyInsets(rootContainer)

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                webView.evaluateJavascript(
                    "(function(){return !!(window.__smileReadHandleBack && window.__smileReadHandleBack());})();"
                ) { result ->
                    if (result != "true") {
                        val now = System.currentTimeMillis()
                        if (now - lastBackPressedAt < 2000L) {
                            finish()
                        } else {
                            lastBackPressedAt = now
                            Toast.makeText(
                                this@MainActivity,
                                getString(R.string.press_again_to_exit),
                                Toast.LENGTH_SHORT
                            ).show()
                        }
                    }
                }
            }
        })

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState)
        } else {
            webView.loadUrl(ENTRY_URL)
        }
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        if (::rootContainer.isInitialized) {
            ViewCompat.requestApplyInsets(rootContainer)
            rootContainer.post {
                if (::webView.isInitialized) {
                    webView.requestLayout()
                }
            }
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        webView.saveState(outState)
    }

    override fun onResume() {
        super.onResume()
        webView.onResume()
    }

    override fun onDestroy() {
        window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        audioCache.shutdown()
        webView.destroy()
        super.onDestroy()
    }

    @Suppress("DEPRECATION")
    private fun applySystemBarTheme(isDark: Boolean) {
        val barColor = Color.parseColor(if (isDark) DARK_BG else LIGHT_BG)
        window.statusBarColor = barColor
        window.navigationBarColor = barColor
        if (::rootContainer.isInitialized) {
            rootContainer.setBackgroundColor(barColor)
        }
        if (::webView.isInitialized) {
            webView.setBackgroundColor(barColor)
        }
        val controller = WindowInsetsControllerCompat(window, window.decorView)
        controller.isAppearanceLightStatusBars = !isDark
        controller.isAppearanceLightNavigationBars = !isDark
    }

    inner class JsBridge {
        @JavascriptInterface
        fun onThemeChanged(isDark: Boolean) {
            runOnUiThread {
                applySystemBarTheme(isDark)
            }
        }

        @JavascriptInterface
        fun onAudioPlayingChanged(isPlaying: Boolean) {
            runOnUiThread {
                if (isPlaying) {
                    window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                } else {
                    window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                }
            }
        }

        @JavascriptInterface
        fun savePref(key: String?, value: String?) {
            if (key.isNullOrEmpty()) return
            val editor = prefs.edit()
            if (value == null) {
                editor.remove(key)
            } else {
                editor.putString(key, value)
            }
            editor.apply()
        }

        @JavascriptInterface
        fun getAllPrefs(): String {
            return try {
                val json = JSONObject()
                for ((k, v) in prefs.all) {
                    if (v != null) {
                        json.put(k, v.toString())
                    }
                }
                json.toString()
            } catch (_: Exception) {
                "{}"
            }
        }
    }
}
