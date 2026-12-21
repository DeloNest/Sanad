const CACHE_NAME = 'sanad-pwa-v2';

self.addEventListener('install', (event) => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.pathname.startsWith('/v1/') || url.pathname.startsWith('/healthz')) return;
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request))
  );
});
