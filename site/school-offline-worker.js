const name = "nexbridge-offline-v4";
const files = ["/offline-tools.html", "/assets/school-admin.css", "/assets/school-modules.css", "/assets/school-offline.js",
  "/assets/school-admin.css?v=finance1", "/assets/school-v18.css?v=office1",
  "/assets/school-shell.js?v=office1", "/assets/school-modules.js?v=shared1"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(name).then((cache) => cache.addAll(files)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin || !files.includes(url.pathname + url.search)) return;
  event.respondWith(fetch(event.request).catch(() => caches.open(name).then((cache) => cache.match(event.request))));
});
