package com.smileread.app

import android.annotation.SuppressLint
import android.graphics.Color
import android.os.Bundle
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.webkit.WebViewAssetLoader

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var audioCache: AudioDiskCache
    private lateinit var assetLoader: WebViewAssetLoader
    private var lastBackPressedAt = 0L

    companion object {
        private const val ENTRY_URL = "https://appassets.androidplatform.net/assets/index.html"
        private const val LIGHT_BG = "#F7F4ED"
        private const val DARK_BG = "#171716"
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        WindowCompat.setDecorFitsSystemWindows(window, true)
        applySystemBarTheme(isDark = false)

        audioCache = AudioDiskCache(cacheDir)
        assetLoader = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this))
            .build()

        webView = WebView(this).apply {
            setBackgroundColor(Color.parseColor(LIGHT_BG))
            overScrollMode = WebView.OVER_SCROLL_NEVER
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                databaseEnabled = true
                mediaPlaybackRequiresUserGesture = false
                allowFileAccess = false
                allowContentAccess = false
                cacheMode = WebSettings.LOAD_DEFAULT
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
                        return assetLoader.shouldInterceptRequest(uri)
                    }
                    return audioCache.serveOrPrefetch(request)
                }
            }
        }

        setContentView(webView)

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
    }
}
