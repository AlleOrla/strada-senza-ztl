"""Scarica le ZTL italiane da OpenStreetMap e ne ricava i varchi (strade che entrano).

Uso:  python aggiorna_dati.py          scarica tutto e scrive dati_ztl.json
      python aggiorna_dati.py --cache  riusa i file gia' scaricati in cache/
      python aggiorna_dati.py --cache --parziale  come sopra, senza scaricare quelli mancanti
"""
import json, math, re, sys, time, urllib.parse, urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
CACHE = HERE / "cache"
CACHE.mkdir(exist_ok=True)
USE_CACHE = "--cache" in sys.argv
SERVERS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
ITALY = 'area["ISO3166-1"="IT"][admin_level=2]->.a;'
ROADS = ("motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|"
         "service|pedestrian|road|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link")


def overpass(name, query):
    f = CACHE / f"{name}.json"
    if USE_CACHE and f.exists():
        return json.loads(f.read_text("utf-8"))
    if "--parziale" in sys.argv:   # niente rete: solo quello che c'e' gia'
        print("  manca", name)
        return {"elements": []}
    for attempt in range(40):
        try:
            req = urllib.request.Request(
                SERVERS[attempt % len(SERVERS)],
                data=urllib.parse.urlencode({"data": query}).encode(),
                headers={"User-Agent": "ztl-route-prototype/0.1"})
            with urllib.request.urlopen(req, timeout=200) as r:
                d = json.loads(r.read().decode("utf-8"))
            if "error" in d.get("remark", ""):
                raise RuntimeError(d["remark"])
            if not d.get("elements"):
                raise RuntimeError("risposta vuota")
            f.write_text(json.dumps(d), "utf-8")
            time.sleep(2)
            return d
        except Exception as e:
            print(f"  {name}: tentativo {attempt + 1} fallito ({e})", flush=True)
            time.sleep(min(45, 8 * (attempt + 1)))
    raise SystemExit(f"Impossibile scaricare {name}")


# ---------- geometria (coordinate [lat, lon], distanze in metri) ----------
def dist(a, b):
    k = 111320 * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * k)


def seg_dist(p, a, b):
    k = 111320 * math.cos(math.radians(p[0]))
    ax, ay = (a[1] - p[1]) * k, (a[0] - p[0]) * 111320
    bx, by = (b[1] - p[1]) * k, (b[0] - p[0]) * 111320
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0 if l2 == 0 else max(0, min(1, -(ax * dx + ay * dy) / l2))
    return math.hypot(ax + t * dx, ay + t * dy)


def in_ring(p, ring):
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        a, b = ring[i], ring[j]
        if (a[0] > p[0]) != (b[0] > p[0]) and p[1] < (b[1] - a[1]) * (p[0] - a[0]) / (b[0] - a[0]) + a[1]:
            inside = not inside
        j = i
    return inside


def depth(p, z):
    """Metri dentro la zona; negativo se fuori."""
    (s, w, n, e) = z["bbox"]
    if not (s <= p[0] <= n and w <= p[1] <= e):
        return -1
    ins = any(in_ring(p, r) for r in z["outer"]) and not any(in_ring(p, r) for r in z["inner"])
    if not ins:
        return -1
    return min(seg_dist(p, r[i], r[i + 1]) for r in z["outer"] + z["inner"] for i in range(len(r) - 1))


def join_rings(parts):
    parts = [list(p) for p in parts if len(p) > 1]
    rings = []
    while parts:
        cur = parts.pop(0)
        while cur[0] != cur[-1]:
            for i, p in enumerate(parts):
                if p[0] == cur[-1]: cur += p[1:]
                elif p[-1] == cur[-1]: cur += p[-2::-1]
                elif p[-1] == cur[0]: cur = p[:-1] + cur
                elif p[0] == cur[0]: cur = p[:0:-1] + cur
                else: continue
                parts.pop(i)
                break
            else:
                break
        if len(cur) > 3 and cur[0] == cur[-1]:
            rings.append(cur)
    return rings


def simplify(line, tol):
    if len(line) < 3:
        return line
    if line[0] == line[-1]:
        far = max(range(len(line)), key=lambda i: dist(line[0], line[i]))
        if 0 < far < len(line) - 1:
            return simplify(line[:far + 1], tol)[:-1] + simplify(line[far:], tol)
        return line
    i, d = max(((i, seg_dist(line[i], line[0], line[-1])) for i in range(1, len(line) - 1)), key=lambda x: x[1])
    if d <= tol:
        return [line[0], line[-1]]
    return simplify(line[:i + 1], tol)[:-1] + simplify(line[i:], tol)


# ---------- nucleo: poligono semplice tutto dentro la zona, per bloccare chi la attraversa ----------
def nucleo(z):
    s, w, n, e = z["bbox"]
    ky, kx = 111320, 111320 * math.cos(math.radians(s))
    H, W = (n - s) * ky, (e - w) * kx
    c = max(4, max(H, W) / 120)
    R, C = int(H / c) + 1, int(W / c) + 1
    prof = {(i, j): depth([s + (i + .5) * c / ky, w + (j + .5) * c / kx], z) for i in range(R) for j in range(C)}
    base = 12 + .7 * c
    for extra in (3, 6, 10, 15, 25, 40, 60, 90, 140, 200):
        d, tol = base + extra, extra
        cells = {k for k, v in prof.items() if v > d}
        if not cells:
            return []
        nxt = {}
        for i, j in cells:                       # lati esterni, in senso orario coerente
            if (i - 1, j) not in cells: nxt.setdefault((i, j), []).append((i, j + 1))
            if (i, j + 1) not in cells: nxt.setdefault((i, j + 1), []).append((i + 1, j + 1))
            if (i + 1, j) not in cells: nxt.setdefault((i + 1, j + 1), []).append((i + 1, j))
            if (i, j - 1) not in cells: nxt.setdefault((i + 1, j), []).append((i, j))
        rings = []
        while nxt:
            start = next(iter(nxt)); cur = [start]
            while True:
                opts = nxt[cur[-1]]; q = opts.pop()
                if not opts: del nxt[cur[-1]]
                cur.append(q)
                if q == start: break
            area = sum(a[1] * b[0] - b[1] * a[0] for a, b in zip(cur, cur[1:])) / 2
            if area > 0:                         # scarta i buchi interni
                rings.append((area * c * c, simplify([[s + i * c / ky, w + j * c / kx] for i, j in cur], tol)))
        rings = [r for a, r in sorted(rings, key=lambda x: -x[0]) if a > 900 and len(r) > 3][:3]
        per = sum(dist(a, b) for r in rings for a, b in zip(r, r[1:]))
        if sum(map(len, rings)) <= 26 and per < 7500:
            return [[[round(a, 6), round(b, 6)] for a, b in r] for r in rings]
    return []

# ---------- orari leggibili ----------
WORDS = {"Mo": "lun", "Tu": "mar", "We": "mer", "Th": "gio", "Fr": "ven", "Lu": "lun", "Sa": "sab", "Su": "dom",
         "PH": "festivi", "off": "esclusi", "Jan": "gen", "Feb": "feb", "Mar": "mar", "Apr": "apr", "May": "mag",
         "Jun": "giu", "Jul": "lug", "Aug": "ago", "Sep": "set", "Oct": "ott", "Nov": "nov", "Dec": "dic"}


def hours(tags):
    for k in ("motorcar:conditional", "motor_vehicle:conditional", "vehicle:conditional", "access:conditional",
              "toll:motorcar:conditional"):
        v = tags.get(k)
        if not v or re.search(r"fuel|emission", v):
            continue
        m = re.match(r"\s*(\w+)\s*@\s*(.+)", v)
        if not m or m.group(1) not in ("yes", "no", "permit", "private"):
            continue
        txt = re.sub(r"[A-Z][a-zH]\b|[A-Z][a-z]{2}\b|\boff\b", lambda x: WORDS.get(x.group(), x.group()), m.group(2))
        txt = re.sub(r"[()\[\]]", "", txt).replace(",", ", ").replace("  ", " ")
        txt = re.sub(r"; (private|permit|no|yes) @ ", "; ", txt)
        libera = m.group(1) == "yes" and not k.startswith("toll")
        return ("Libera: " if libera else "Attiva: ") + txt
    return ""


# ---------- 1. zone ----------
print("Zone...", flush=True)
raw = overpass("zone", f'[out:json][timeout:180];{ITALY}wr["boundary"~"^(limited_traffic_zone|low_emission_zone)$"](area.a);out geom;')
zones = []
for el in raw["elements"]:
    t = el.get("tags", {})
    pts = lambda g: [[round(q["lat"], 6), round(q["lon"], 6)] for q in g if q]
    if el["type"] == "way":
        outer, inner = join_rings([pts(el["geometry"])]), []
    else:
        ms = [m for m in el["members"] if m["type"] == "way" and m.get("geometry")]
        outer = join_rings([pts(m["geometry"]) for m in ms if m.get("role") != "inner"])
        inner = join_rings([pts(m["geometry"]) for m in ms if m.get("role") == "inner"])
    if not outer or t.get("motorhome") == "no":
        continue
    allp = [p for r in outer for p in r]
    zones.append({
        "id": f'{el["type"][0]}{el["id"]}', "name": t.get("name", ""), "hours": hours(t),
        # Area C si paga e ha i varchi: va trattata come una ZTL. Le altre zone ambientali dipendono dall'auto.
        "kind": "lez" if t["boundary"] == "low_emission_zone" and t.get("name") != "Area C" else "ztl",
        "outer": outer, "inner": inner,
        "bbox": [min(p[0] for p in allp), min(p[1] for p in allp), max(p[0] for p in allp), max(p[1] for p in allp)]})

# contorni senza nome che ripetono una zona con nome
named = [z for z in zones if z["name"]]
zones = [z for z in zones if z["name"] or not any(
    all(abs(a - b) < 2e-4 for a, b in zip(z["bbox"], n["bbox"])) for n in named)]
print(f"  {len(zones)} zone", flush=True)

# ---------- 2. citta' ----------
print("Citta'...", flush=True)
raw = overpass("citta", f'[out:json][timeout:120];{ITALY}node["place"~"^(city|town)$"](area.a);out;')
towns = []
for el in raw["elements"]:
    t = el["tags"]
    try: pop = int(re.sub(r"\D", "", t.get("population", "0")) or 0)
    except ValueError: pop = 0
    towns.append({"name": t.get("name:it") or t.get("name", ""), "p": [round(el["lat"], 5), round(el["lon"], 5)],
                  "pop": pop, "city": t["place"] == "city"})
for z in zones:
    c = [(z["bbox"][0] + z["bbox"][2]) / 2, (z["bbox"][1] + z["bbox"][3]) / 2]
    near = min(towns, key=lambda t: dist(c, t["p"]) / (3 if t["city"] else 1))
    z["town"] = near["name"] if dist(c, near["p"]) < 9000 else ""
    z["name"] = z["name"] or "Zona a traffico limitato"

# ---------- 3. varchi ----------
print("Varchi...", flush=True)
ztl = [z for z in zones if z["kind"] == "ztl"]
B = 8
for i in range(0, len(ztl), B):
    group = ztl[i:i + B]
    q = "".join(f'way["highway"~"^({ROADS})$"]({z["bbox"][0]-.0004},{z["bbox"][1]-.0005},{z["bbox"][2]+.0004},{z["bbox"][3]+.0005});'
                for z in group)
    key = re.sub(r"\W", "", group[0]["id"]) + f"_{len(group)}"
    ways = overpass(f"strade_{key}", f"[out:json][timeout:180];({q});out geom;")["elements"]
    print(f"  {i + len(group)}/{len(ztl)}", flush=True)
    for z in group:
        s, w, n, e = z["bbox"]
        lines = []
        for way in ways:
            b = way["bounds"]
            if b["maxlat"] < s or b["minlat"] > n or b["maxlon"] < w or b["minlon"] > e:
                continue
            lines.append([[q["lat"], q["lon"]] for q in way["geometry"]])
        for soglia in (12, 5, 1.5):   # le strade sul bordo restano percorribili
            gates = []
            for ln in lines:
                prev = None
                for a, b in zip(ln, ln[1:]):
                    steps = max(1, int(dist(a, b) / 4))
                    for k in range(steps + 1):
                        p = [a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps]
                        deep = depth(p, z) > soglia
                        if prev is not None and deep != prev:
                            if not any(dist(p, g) < 5 for g in gates):
                                gates.append([round(p[0], 6), round(p[1], 6)])
                        prev = deep
            if gates:
                break
        z["gates"], z["soglia"], z["core"] = gates, soglia, nucleo(z)

# ---------- 4. strade ZTL singole e telecamere fuori dalle zone disegnate ----------
print("Strade singole...", flush=True)
raw = overpass("vie", f'[out:json][timeout:180];{ITALY}(way["highway"]["zone:traffic"~"ZTL"](area.a);'
                      f'way["highway"]["motor_vehicle"="permit"](area.a);way["highway"]["access"="permit"](area.a););out geom;')
streets = []
for el in raw["elements"]:
    t = el["tags"]
    if t["highway"] not in ROADS.split("|"):
        continue
    ln = [[q["lat"], q["lon"]] for q in el["geometry"]]
    mid = ln[len(ln) // 2]
    if any(depth(mid, z) >= 0 for z in ztl):
        continue
    ln = [[round(a, 6), round(b, 6)] for a, b in simplify(ln, .5)]   # precise: vanno confrontate con il percorso
    streets.append({"n": t.get("name", ""), "l": ln, "z": 1 if "zone:traffic" in t else 0})

# ---------- 5. buchi ----------
gaps = []
for t in towns:
    if not (t["city"] or t["pop"] >= 25000):
        continue
    if any(z["bbox"][0] - .03 < t["p"][0] < z["bbox"][2] + .03 and z["bbox"][1] - .04 < t["p"][1] < z["bbox"][3] + .04 for z in ztl):
        continue
    gaps.append([t["name"], *t["p"]])

for z in zones:
    z["outer"] = [simplify(r, 1.5) for r in z["outer"]]
    z["inner"] = [simplify(r, 1.5) for r in z["inner"]]
out = {"date": date.today().isoformat(), "zones": zones, "streets": streets, "gaps": gaps}
(HERE / "dati_ztl.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")

print(f"\nzone {len(zones)} (ztl {len(ztl)}), vie singole {len(streets)}, citta' senza dati {len(gaps)}")
print("file KB:", (HERE / "dati_ztl.json").stat().st_size // 1024)
print("piu' varchi:", sorted(((len(z["gates"]), z["town"], z["name"]) for z in ztl), reverse=True)[:12])
print("senza varchi:", [(z["town"], z["name"], z["id"]) for z in ztl if not z["gates"]])
print("senza nucleo:", sum(1 for z in ztl if not z["core"]))
print("orari:", [(z["town"], z["name"], z["hours"]) for z in ztl if z["hours"]][:25])
print("citta' senza dati:", ", ".join(g[0] for g in gaps))

