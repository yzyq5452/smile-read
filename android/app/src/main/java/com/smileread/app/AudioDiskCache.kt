package com.smileread.app

import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import java.io.File
import java.io.FileInputStream
import java.io.FilterInputStream
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class AudioDiskCache(cacheRoot: File) {
    private val audioDir = File(cacheRoot, "audio").apply { mkdirs() }
    private val inFlight = ConcurrentHashMap.newKeySet<String>()
    private val executor: ExecutorService = Executors.newFixedThreadPool(2)

    companion object {
        private const val MAX_CACHE_BYTES = 150L * 1024L * 1024L
        private const val MIN_VALID_AUDIO_BYTES = 512L
        private val SAFE_MP3_NAME = Regex("^[A-Za-z0-9._-]+\\.mp3$")
    }

    fun serveOrPrefetch(request: WebResourceRequest): WebResourceResponse? {
        if (!request.method.equals("GET", ignoreCase = true)) return null
        val uri = request.url ?: return null
        val scheme = uri.scheme?.lowercase() ?: return null
        if (scheme != "http" && scheme != "https") return null
        val host = uri.host?.lowercase() ?: return null
        if (host == "appassets.androidplatform.net") return null

        val lastSegment = uri.lastPathSegment ?: return null
        if (!SAFE_MP3_NAME.matches(lastSegment)) return null

        val cachedFile = File(audioDir, lastSegment)
        if (cachedFile.exists() && cachedFile.length() >= MIN_VALID_AUDIO_BYTES) {
            cachedFile.setLastModified(System.currentTimeMillis())
            return buildCachedResponse(cachedFile, request.requestHeaders)
        }

        prefetchInBackground(uri.toString(), lastSegment, cachedFile)
        return null
    }

    private fun buildCachedResponse(
        file: File,
        headers: Map<String, String>?
    ): WebResourceResponse? {
        val total = file.length()
        if (total <= 0L) return null

        val rangeHeader = headers?.entries
            ?.firstOrNull { it.key.equals("Range", ignoreCase = true) }
            ?.value
            ?.trim()

        val commonHeaders = hashMapOf(
            "Accept-Ranges" to "bytes",
            "Access-Control-Allow-Origin" to "*",
            "Cache-Control" to "public, max-age=31536000"
        )

        if (rangeHeader != null && rangeHeader.startsWith("bytes=", ignoreCase = true)) {
            val spec = rangeHeader.substring(6).substringBefore(',').trim()
            val dashIdx = spec.indexOf('-')
            if (dashIdx >= 0) {
                val startPart = spec.substring(0, dashIdx).trim()
                val endPart = spec.substring(dashIdx + 1).trim()
                val start: Long
                val end: Long

                if (startPart.isEmpty()) {
                    val suffix = endPart.toLongOrNull() ?: return null
                    if (suffix <= 0L) return null
                    start = maxOf(0L, total - suffix)
                    end = total - 1L
                } else {
                    start = startPart.toLongOrNull() ?: return null
                    val parsedEnd = if (endPart.isEmpty()) total - 1L else endPart.toLongOrNull() ?: return null
                    end = minOf(total - 1L, parsedEnd)
                }

                if (start < 0L || start > end || start >= total) {
                    val invalidHeaders = HashMap(commonHeaders)
                    invalidHeaders["Content-Range"] = "bytes */$total"
                    return WebResourceResponse("audio/mpeg", null, 416, "Range Not Satisfiable", invalidHeaders, null)
                }

                val contentLength = end - start + 1L
                val fis = FileInputStream(file)
                skipFully(fis, start)
                val bounded = BoundedInputStream(fis, contentLength)
                val partialHeaders = HashMap(commonHeaders)
                partialHeaders["Content-Range"] = "bytes $start-$end/$total"
                partialHeaders["Content-Length"] = contentLength.toString()
                return WebResourceResponse("audio/mpeg", null, 206, "Partial Content", partialHeaders, bounded)
            }
        }

        val fullHeaders = HashMap(commonHeaders)
        fullHeaders["Content-Length"] = total.toString()
        return WebResourceResponse("audio/mpeg", null, 200, "OK", fullHeaders, FileInputStream(file))
    }

    private fun skipFully(stream: InputStream, bytesToSkip: Long) {
        var remaining = bytesToSkip
        while (remaining > 0L) {
            val skipped = stream.skip(remaining)
            if (skipped > 0L) {
                remaining -= skipped
            } else {
                if (stream.read() == -1) break
                remaining--
            }
        }
    }

    private fun prefetchInBackground(urlStr: String, key: String, targetFile: File) {
        if (!inFlight.add(key)) return
        executor.execute {
            val tmpFile = File(audioDir, "$key.tmp")
            var conn: HttpURLConnection? = null
            try {
                conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
                    connectTimeout = 10_000
                    readTimeout = 20_000
                    instanceFollowRedirects = true
                }
                val code = conn.responseCode
                if (code !in 200..299) return@execute

                conn.inputStream.use { input ->
                    tmpFile.outputStream().use { output ->
                        input.copyTo(output, bufferSize = 16_384)
                    }
                }
                if (tmpFile.length() >= MIN_VALID_AUDIO_BYTES) {
                    if (targetFile.exists()) targetFile.delete()
                    tmpFile.renameTo(targetFile)
                    trimLruIfNeeded()
                }
            } catch (_: Exception) {
                // Best-effort cache: ignore failures cleanly
            } finally {
                if (tmpFile.exists()) tmpFile.delete()
                conn?.disconnect()
                inFlight.remove(key)
            }
        }
    }

    private fun trimLruIfNeeded() {
        val files = audioDir.listFiles { f -> f.isFile && f.name.endsWith(".mp3") } ?: return
        var totalBytes = files.sumOf { it.length() }
        if (totalBytes <= MAX_CACHE_BYTES) return

        val sortedOldestFirst = files.sortedBy { it.lastModified() }
        for (f in sortedOldestFirst) {
            if (totalBytes <= MAX_CACHE_BYTES * 85 / 100) break
            val len = f.length()
            if (f.delete()) {
                totalBytes -= len
            }
        }
    }

    fun shutdown() {
        executor.shutdownNow()
    }

    private class BoundedInputStream(
        input: InputStream,
        private var remaining: Long
    ) : FilterInputStream(input) {
        override fun read(): Int {
            if (remaining <= 0L) return -1
            val b = super.read()
            if (b != -1) remaining--
            return b
        }

        override fun read(b: ByteArray, off: Int, len: Int): Int {
            if (remaining <= 0L) return -1
            val toRead = minOf(len.toLong(), remaining).toInt()
            val count = super.read(b, off, toRead)
            if (count > 0) remaining -= count
            return count
        }
    }
}
