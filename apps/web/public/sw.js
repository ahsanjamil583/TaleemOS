// Bump the version to discard everything an earlier worker saved.
const STATIC_CACHE = "taleemos-static-v2";

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(STATIC_CACHE).then((cache) => cache.addAll(["/"])));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => k !== STATIC_CACHE).map((k) => caches.delete(k)))
      )
      .then(() => self.clients.claim())
  );
});

async function save(key, response) {
  if (response.ok) {
    const copy = response.clone();
    const cache = await caches.open(STATIC_CACHE);
    await cache.put(key, copy);
  }
  return response;
}

// Pages: always the current version when online, the saved shell when offline.
// Serving a saved page first would pair it with files from a different build.
async function pageResponse(request) {
  try {
    return await save("/", await fetch(request));
  } catch (error) {
    const cached = await caches.match("/");
    if (cached) return cached;
    throw error;
  }
}

// Built files carry a content hash in their name, so a saved copy is never stale.
async function assetResponse(request) {
  return (await caches.match(request)) ?? save(request, await fetch(request));
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return; // Never cache API responses.

  if (request.mode === "navigate") {
    event.respondWith(pageResponse(request));
  } else if (url.pathname.startsWith("/assets/")) {
    event.respondWith(assetResponse(request));
  }
  // Anything else goes straight to the network.
});
