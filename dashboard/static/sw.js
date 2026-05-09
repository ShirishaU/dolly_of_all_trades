// Minimal service worker — enables PWA install prompt on Android Chrome
// No caching (dashboard needs live data), just network-first for everything

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => e.respondWith(fetch(e.request)));
