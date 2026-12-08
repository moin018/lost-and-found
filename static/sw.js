// Network first, so users always get the newest app; cached shell if offline. API data is never cached.
const CACHE = "lf-v2";
const SHELL = ["/", "/app.js", "/penguin.js", "/styles.css", "/manifest.webmanifest", "/icon-192.png"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL))));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || !SHELL.includes(url.pathname)) return;
  e.respondWith(fetch(e.request).then((response) => {
    if (response.ok) { const copy = response.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); }
    return response;
  }).catch(() => caches.match(e.request)));
});
