/* Offline copy for the website (build_site.py saves it as sw.js next to the pages).
   Always asks the network first, so a visitor with a connection never sees an old scan. The saved copy is only used when
   the network can't be reached. It only touches this site's own pages, data, pictures and fonts: never other sites. */
const CACHE = "acreage-site-1";
const PAGES = /\/(index|search|saved|insights|tools|how|compare)\.html$/;
const KEEP = /(\/|\.html|\.js|\.jpg|\.webp|\.woff2)$/;

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith("acreage-site-") && k !== CACHE) await caches.delete(k);
  await self.clients.claim();
  // the page that turned this on loaded its files before we were listening: keep them now (from the browser's own store)
  const c = await caches.open(CACHE);
  await Promise.all(["index.html", "acreage-list.js", "acreage-data.js", "history-data.js", "aus-map.js"].map(async f => {
    try { const r = await fetch(f, {cache: "force-cache"}); if (r.ok) await c.put(f, r) } catch (err) {}
  }));
})()));

self.addEventListener("fetch", e => {
  const q = e.request, u = new URL(q.url);
  if (q.method !== "GET" || u.origin !== location.origin || !u.href.startsWith(self.registration.scope) || !KEEP.test(u.pathname)) return;
  u.search = ""; u.hash = "";
  const key = u.pathname.endsWith("/") ? u.href + "index.html" : u.href;
  e.respondWith((async () => {
    try {
      const r = await fetch(q);
      if (r.status === 200) { const copy = r.clone(); e.waitUntil(caches.open(CACHE).then(c => c.put(key, copy)).catch(() => {})) }
      return r;
    } catch (err) {
      const hit = await caches.match(key);
      if (hit) return hit;
      // all seven pages are the same file showing a different screen, so the saved Home page can stand in for any of them
      if (PAGES.test(u.pathname)) { const any = await caches.match(new URL("index.html", self.registration.scope).href); if (any) return any }
      throw err;
    }
  })());
});
