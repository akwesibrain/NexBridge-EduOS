const name = "nexbridge-offline-v5";
const offlinePage = "/offline-tools.html?standalone=1";
const files = [offlinePage, "/assets/school-admin.css", "/assets/school-modules.css", "/assets/school-offline.js"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(name).then((cache) => cache.addAll(files)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(
    keys.filter((key) => key.startsWith("nexbridge-offline-") && key !== name).map((key) => caches.delete(key))
  )).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin) return;
  const cached = url.pathname === "/offline-tools.html" ? offlinePage : url.pathname + url.search;
  if (!files.includes(cached)) return;
  event.respondWith(fetch(event.request).catch(() => caches.open(name).then((cache) => cache.match(cached))));
});
