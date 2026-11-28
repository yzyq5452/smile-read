package com.smileread.app

import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import java.io.ByteArrayInputStream
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.RandomAccessFile
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException

class AudioDiskCache(cacheRoot: File) {
    private val audioDir = File(cacheRoot, "audio").apply { mkdirs() }
    private val inFlight = ConcurrentHashMap.newKeySet<String>()
    private val executor: ExecutorService = Executors.newFixedThreadPool(2)

    companion object {
        private const val MAX_CACHE_BYTES = 150L * 1024L * 1024L
        private const val MIN_VALID_AUDIO_BYTES = 512L
        private const val CONNECT_TIMEOUT_MS = 10_000
        private const val READ_TIMEOUT_MS = 25_000
        private const val MAX_REDIRECTS = 6
        private const val USER_AGENT = "SmileRead-Android/1.0"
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
            "Access-Control-Expose-Headers" to "Accept-Ranges, Content-Length, Content-Range",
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
                    invalidHeaders["Content-Length"] = "0"
                    return WebResourceResponse(
                        "audio/mpeg",
                        null,
                        416,
                        "Range Not Satisfiable",
                        invalidHeaders,
                        ByteArrayInputStream(ByteArray(0))
                    )
                }

                val contentLength = end - start + 1L
                val stream = try {
                    RangeFileInputStream(file, start, contentLength)
                } catch (_: IOException) {
                    return null
                }
                val partialHeaders = HashMap(commonHeaders)
                partialHeaders["Content-Range"] = "bytes $start-$end/$total"
                partialHeaders["Content-Length"] = contentLength.toString()
                return WebResourceResponse("audio/mpeg", null, 206, "Partial Content", partialHeaders, stream)
            }
        }

        val fullStream = try {
            RangeFileInputStream(file, 0L, total)
        } catch (_: IOException) {
            return null
        }
        val fullHeaders = HashMap(commonHeaders)
        fullHeaders["Content-Length"] = total.toString()
        return WebResourceResponse("audio/mpeg", null, 200, "OK", fullHeaders, fullStream)
    }

    private fun prefetchInBackground(urlStr: String, key: String, targetFile: File) {
        if (!inFlight.add(key)) return
        try {
            executor.execute {
                val tmpFile = File(audioDir, "$key.tmp")
                var conn: HttpURLConnection? = null
                try {
                    conn = openFollowingRedirects(urlStr) ?: return@execute
                    if (conn.responseCode != HttpURLConnection.HTTP_OK) return@execute

                    val contentType = conn.contentType?.lowercase()?.substringBefore(';')?.trim()
                    if (!contentType.isNullOrEmpty() &&
                        !contentType.startsWith("audio/") &&
                        contentType != "application/octet-stream" &&
                        contentType != "binary/octet-stream"
                    ) {
                        return@execute
                    }

                    val expectedLength = conn.contentLengthLong
                    if (expectedLength in 0L until MIN_VALID_AUDIO_BYTES) return@execute

                    var bytesWritten = 0L
                    val buffer = ByteArray(16_384)
                    conn.inputStream.use { input ->
                        tmpFile.outputStream().use { output ->
                            while (true) {
                                val read = input.read(buffer)
                                if (read == -1) break
                                output.write(buffer, 0, read)
                                bytesWritten += read
                            }
                            output.flush()
                        }
                    }

                    val lengthMatches = expectedLength <= 0L || bytesWritten == expectedLength
                    if (lengthMatches && bytesWritten >= MIN_VALID_AUDIO_BYTES && tmpFile.length() == bytesWritten) {
                        val renamed = tmpFile.renameTo(targetFile) || run {
                            if (targetFile.exists()) targetFile.delete()
                            tmpFile.renameTo(targetFile)
                        }
                        if (renamed) {
                            trimLruIfNeeded()
                        }
                    }
                } catch (_: Exception) {
                    // Best-effort cache: ignore failures cleanly
                } finally {
                    if (tmpFile.exists()) tmpFile.delete()
                    conn?.disconnect()
                    inFlight.remove(key)
                }
            }
        } catch (_: RejectedExecutionException) {
            inFlight.remove(key)
        }
    }

    private fun openFollowingRedirects(initialUrl: String): HttpURLConnection? {
        var currentUrl = initialUrl
        for (hop in 0..MAX_REDIRECTS) {
            val url = URL(currentUrl)
            val protocol = url.protocol.lowercase()
            if (protocol != "http" && protocol != "https") return null
            val conn = (url.openConnection() as HttpURLConnection).apply {
                connectTimeout = CONNECT_TIMEOUT_MS
                readTimeout = READ_TIMEOUT_MS
                instanceFollowRedirects = false
                setRequestProperty("Accept-Encoding", "identity")
                setRequestProperty("User-Agent", USER_AGENT)
            }
            try {
                val code = conn.responseCode
                if (code == HttpURLConnection.HTTP_MOVED_PERM ||
                    code == HttpURLConnection.HTTP_MOVED_TEMP ||
                    code == HttpURLConnection.HTTP_SEE_OTHER ||
                    code == 307 ||
                    code == 308
                ) {
                    val location = conn.getHeaderField("Location")
                    conn.disconnect()
                    if (location.isNullOrBlank()) return null
                    currentUrl = URL(url, location).toString()
                    continue
                }
                return conn
            } catch (e: Exception) {
                conn.disconnect()
                throw e
            }
        }
        return null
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

    private class RangeFileInputStream(
        file: File,
        start: Long,
        private var remaining: Long
    ) : InputStream() {
        private val raf = RandomAccessFile(file, "r").apply {
            seek(start)
        }

        override fun read(): Int {
            if (remaining <= 0L) return -1
            val b = raf.read()
            if (b != -1) remaining--
            return b
        }

        override fun read(b: ByteArray, off: Int, len: Int): Int {
            if (remaining <= 0L) return -1
            if (len == 0) return 0
            val toRead = minOf(len.toLong(), remaining).toInt()
            val count = raf.read(b, off, toRead)
            if (count > 0) remaining -= count
            return count
        }

        override fun skip(n: Long): Long {
            if (n <= 0L || remaining <= 0L) return 0L
            val toSkip = minOf(n, remaining)
            raf.seek(raf.filePointer + toSkip)
            remaining -= toSkip
            return toSkip
        }

        override fun available(): Int {
            return minOf(remaining, Int.MAX_VALUE.toLong()).toInt()
        }

        override fun close() {
            raf.close()
        }
    }
}
