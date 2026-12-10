const CACHE_NAME = "trademun-static-v1";
const MAX_CACHE_ENTRIES = 100;

self.addEventListener("install", (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key.startsWith("trademun-static-") && key !== CACHE_NAME)
          .map((key) => caches.delete(key)),
      ),
    ).then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  const isHashedNextAsset = url.pathname.startsWith("/_next/static/");
  const isAppIcon = [
    "/icon-148.png",
    "/icon-192.png",
    "/icon-512-pwa.png",
    "/favicon.ico",
    "/manifest.json",
  ].includes(url.pathname);

  // Never cache HTML, API responses, authenticated data, quotes, or WebSockets.
  if (!isHashedNextAsset && !isAppIcon) return;

  event.respondWith(
    caches.open(CACHE_NAME).then(async (cache) => {
      const cached = await cache.match(request);
      if (cached) return cached;

      const response = await fetch(request);
      if (response.ok && response.type === "basic") {
        await cache.put(request, response.clone());
        const keys = await cache.keys();
        if (keys.length > MAX_CACHE_ENTRIES) {
          await cache.delete(keys[0]);
        }
      }
      return response;
    }),
  );
});
