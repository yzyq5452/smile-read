// 微笑伴读（SmileRead）持久化静态资源缓存 Service Worker
const CACHE_NAME = 'smileread-static-v20261214';

const CACHE_FIRST_RE = /\/starread_data\/(?:covers\/[^/]+\.webp|strokes_core\.js|strokes_ext\.js|vendor\/smile-kaiti\.woff2|vendor\/tailwind\.css|pinyin-pro\.js|opencc-t2cn\.js)(?:\?.*)?$/i;
const NETWORK_FIRST_RE = /(?:\/$|\/index\.html|\/starread_data\/(?:corpus|segments|quotes|config|audio_manifest)\.js)(?:\?.*)?$/i;

self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key.startsWith('smileread-') && key !== CACHE_NAME)
          .map((key) => caches.delete(key))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (!req || req.method !== 'GET') return;
  if (req.headers && req.headers.has('range')) return;

  let url;
  try {
    url = new URL(req.url);
  } catch (_) {
    return;
  }
  if (url.origin !== self.location.origin) return;
  if (/\.mp3(?:\?.*)?$/i.test(url.pathname)) return;

  const pathWithQuery = url.pathname + url.search;

  if (CACHE_FIRST_RE.test(pathWithQuery)) {
    event.respondWith(
      caches.open(CACHE_NAME).then((cache) =>
        cache.match(req).then((cached) => {
          if (cached) return cached;
          return fetch(req).then((resp) => {
            if (resp && resp.ok && resp.type === 'basic') {
              cache.put(req, resp.clone()).catch(() => {});
            }
            return resp;
          });
        })
      )
    );
    return;
  }

  if (req.mode === 'navigate' || NETWORK_FIRST_RE.test(pathWithQuery)) {
    event.respondWith(
      caches.open(CACHE_NAME).then((cache) =>
        fetch(req)
          .then((resp) => {
            if (resp && resp.ok && resp.type === 'basic') {
              cache.put(req, resp.clone()).catch(() => {});
            }
            return resp;
          })
          .catch(() => cache.match(req))
      )
    );
  }
});
