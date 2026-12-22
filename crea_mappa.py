"""Unisce modello.html e dati_ztl.json, e scrive l'app da pubblicare in questa cartella."""
import json, struct, zlib
from pathlib import Path

here = Path(__file__).parent
sito = here
dati = (here / "dati_ztl.json").read_text("utf-8").replace("</", "<\\/")
html = (here / "modello.html").read_text("utf-8").replace("__DATI__", dati)
(sito / "index.html").write_text(html, "utf-8")


def icona(n):
    """Cartello di divieto: cerchio bianco con bordo rosso su fondo blu."""
    righe = b""
    for y in range(n):
        riga = b"\0"
        for x in range(n):
            r = ((x + .5 - n / 2) ** 2 + (y + .5 - n / 2) ** 2) ** .5 / n
            def mix(a, b, bordo):           # sfuma un pixel sul bordo
                k = min(1, max(0, (r - bordo) * n + .5))
                return [round(p + (q - p) * k) for p, q in zip(a, b)]
            c = mix([255, 255, 255], [200, 16, 46], .235) if r < .3 else mix([200, 16, 46], [11, 78, 162], .36)
            riga += bytes(c)
        righe += riga
    pezzo = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + pezzo(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0))
            + pezzo(b"IDAT", zlib.compress(righe, 9)) + pezzo(b"IEND", b""))


for n in (192, 512):
    (sito / f"icona-{n}.png").write_bytes(icona(n))
(sito / "manifest.webmanifest").write_text(json.dumps({
    "name": "Strada senza ZTL", "short_name": "Senza ZTL", "lang": "it", "start_url": "./", "scope": "./",
    "display": "standalone", "background_color": "#eef2f6", "theme_color": "#0b4ea2",
    "icons": [{"src": f"icona-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": p}
              for n in (192, 512) for p in ("any", "maskable")]}, ensure_ascii=False, indent=1), "utf-8")
(sito / "sw.js").write_text("""// Tiene una copia dell'app per aprirla anche con poca rete. I percorsi richiedono comunque internet.
const COPIA = 'senza-ztl-1';
self.addEventListener('install', e => { self.skipWaiting(); e.waitUntil(caches.open(COPIA).then(c => c.addAll(['./', 'manifest.webmanifest', 'icona-192.png']))); });
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== COPIA).map(x => caches.delete(x)))).then(() => clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  const salva = r => { if (r.ok) { const c = r.clone(); caches.open(COPIA).then(k => k.put(e.request, c)); } return r; };
  if (u.origin === location.origin) e.respondWith(fetch(e.request).then(salva).catch(() => caches.match(e.request, { ignoreSearch: true })));
  else if (/^(unpkg\\.com|fonts\\.(googleapis|gstatic)\\.com)$/.test(u.hostname)) e.respondWith(caches.match(e.request).then(c => c || fetch(e.request).then(salva)));
});
""", "utf-8")
print("index.html pronto:", len(html) // 1024, "KB")
