// Offline copy for the tablet (the GitHub Pages website). The two pages and their data files are kept in the
// browser, so the tools open without internet at the table. Every file is shown from that copy at once and fetched
// again in the background when there is internet, so a change on the website shows the next time the page is opened.
// The pages only start this on https (the website): the PC programs and a page opened from disk don't use it.
// It has to sit in the top folder: it can only work for pages in its own folder and below.
const CACHE = "dnd-tools-v1";
const FILES = [
  "encounter-builder.html", "combat-tracker.html",
  "EncounterBuilder/monsters.json", "EncounterBuilder/spells.json",
  "EncounterBuilder/builder.webmanifest", "EncounterBuilder/tracker.webmanifest",
  "EncounterBuilder/icons/builder-192.png", "EncounterBuilder/icons/builder-512.png",
  "EncounterBuilder/icons/tracker-192.png", "EncounterBuilder/icons/tracker-512.png",
];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE)
    .then(c => Promise.all(FILES.map(f => c.add(new Request(f, { cache: "reload" })).catch(() => {}))))
    .then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    // only this tool's old copies: other projects on the same github.io address keep theirs
    .then(ks => Promise.all(ks.filter(k => k.startsWith("dnd-tools-") && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;   // D&D Beyond links and the like: as normal
  const key = url.origin + url.pathname;   // the same file whatever comes after ? or #
  e.respondWith(caches.open(CACHE).then(async c => {
    const kept = await c.match(key);
    // waits until the new copy is stored, so the browser doesn't stop the worker half-way (a failed store keeps the old copy)
    const fresh = fetch(key, { cache: "no-cache" }).then(r => r.ok ? c.put(key, r.clone()).then(() => r, () => r) : r);
    if (kept) { e.waitUntil(fresh.catch(() => {})); return kept; }
    return fresh.catch(() => new Response("Offline, and this file was not saved for offline use.", { status: 503 }));
  }));
});
