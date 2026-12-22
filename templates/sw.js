{% load static %}const CACHE_NAME = 'awesome-electronics-pwa-v2';
const SW_URL = '{% url "sw.js" %}';
const MANIFEST_URL = '{% url "manifest" %}';
const OFFLINE_URL = '{% url "offline" %}';
const PRECACHE_ASSETS = [
  MANIFEST_URL,
  '{% static "images/icons/icon-192x192.png" %}',
  '{% static "images/icons/icon-512x512.png" %}',
];

async function cacheIfValid(cache, url, options) {
  const response = await fetch(url, options);
  if (response.ok && response.type === 'basic') {
    await cache.put(url, response.clone());
  }
  return response;
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(async (cache) => {
      // Ensure the offline fallback page is cached fresh before activating.
      const offlineResponse = await cacheIfValid(cache, OFFLINE_URL, {
        cache: 'reload',
      });
      if (!offlineResponse.ok) {
        throw new Error(`Failed to precache offline page: ${offlineResponse.status}`);
      }

      // Precache manifest and icons without failing install on transient errors.
      await Promise.allSettled(
        PRECACHE_ASSETS.map((url) => cacheIfValid(cache, url, { cache: 'reload' }))
      );
    }).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key !== CACHE_NAME)
          .map((key) => caches.delete(key))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;

  const url = new URL(event.request.url);
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return;
  if (url.origin !== self.location.origin) return;
  if (url.pathname === SW_URL) return;

  // Navigation requests always go to the network so live inventory, sales,
  // authenticated pages, and CSRF tokens are never served stale from cache.
  if (event.request.mode === 'navigate') {
    event.respondWith(
      fetch(event.request).catch(async () => {
        const cachedOffline = await caches.match(OFFLINE_URL);
        return cachedOffline || new Response('You are offline.', {
          status: 503,
          headers: { 'Content-Type': 'text/plain; charset=utf-8' },
        });
      })
    );
    return;
  }

  // Manifest uses network-first so updates propagate promptly while staying available offline.
  if (url.pathname === MANIFEST_URL) {
    event.respondWith(
      fetch(event.request)
        .then((response) => {
          if (response.ok && response.type === 'basic') {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
          }
          return response;
        })
        .catch(() => caches.match(event.request))
    );
    return;
  }

  // Static app assets use cache-first (Django/WhiteNoise hashes filenames in production).
  if (url.pathname.startsWith('/static/') && !url.pathname.startsWith('/static/admin/')) {
    event.respondWith(
      caches.match(event.request).then((cached) => {
        if (cached) return cached;
        return fetch(event.request).then((response) => {
          if (response.ok && response.type === 'basic') {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
          }
          return response;
        });
      })
    );
  }
});
