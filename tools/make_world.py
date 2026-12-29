"""Makes agent/anim/world.json: the borders and names of all countries, small enough to keep here.

From Natural Earth (public domain, naturalearthdata.com), 1:10 million. Every country's outline is simplified
in proportion to its size, so that Bangladesh is as fine on the screen as Brazil.

  python tools/make_world.py ne_10m_admin_0_countries.geojson agent/anim/world.json
"""
import json
import math
import sys


def thin(pts: list, tol: float) -> list:
    """Douglas-Peucker: drop the points that lie closer than tol to the line without them."""
    keep, todo = [False] * len(pts), [(0, len(pts) - 1)]
    keep[0] = keep[-1] = True
    while todo:
        a, b = todo.pop()
        (x0, y0), (x1, y1) = pts[a], pts[b]
        dx, dy = x1 - x0, y1 - y0
        long, far, at = math.hypot(dx, dy), 0.0, None
        for i in range(a + 1, b):
            x, y = pts[i]
            d = abs(dx * (y - y0) - dy * (x - x0)) / long if long > 1e-9 else math.hypot(x - x0, y - y0)
            if d > far:
                far, at = d, i
        if at is not None and far > tol:
            keep[at] = True
            todo += [(a, at), (at, b)]
    return [p for p, k in zip(pts, keep) if k]


def area(ring: list) -> float:
    lat = math.radians(sum(y for _, y in ring) / len(ring))
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))) / 2 * math.cos(lat)


def unit(lon: float, lat: float) -> tuple:
    a, b = math.radians(lon), math.radians(lat)
    return math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b)


def angle(p: tuple, q: tuple) -> float:
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(p, q))))))


def main(source: str, dest: str) -> None:
    out = {}
    for f in json.load(open(source, encoding="utf-8"))["features"]:
        p, g = f["properties"], f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        rings, holes = [r[0] for r in polys], [[(x, y) for x, y, *_ in h] for r in polys for h in r[1:]]
        rings = sorted(([(x, y) for x, y, *_ in r] for r in rings), key=area, reverse=True)
        big = area(rings[0])
        home = unit(*[sum(c) / len(rings[0]) for c in zip(*rings[0])])
        # what has to be on the screen: the mainland, large parts not on the other side of the world, near islands
        main_ = [r for r in rings if r is rings[0] or angle(home, unit(*r[0])) < (50 if area(r) > 0.05 * big else 14 if area(r) > 0.004 * big else 0)]
        far = max(angle(home, unit(*q)) for r in main_ for q in r[::3])
        tol = max(0.0008, min(0.04, far / 450))
        tol = min(tol, math.sqrt(big) / 6)  # a country of tiny islands
        q = tol / 1.5  # the grid the points are put on
        small = (tol * 2.5) ** 2
        others = [r for r in rings if not any(r is m for m in main_)]
        kept = []
        for r in [*main_, *others, *holes]:
            if r is not rings[0] and area(r) < small:
                continue
            t = [(round(x / q), round(y / q)) for x, y in thin(r, tol)]
            t = [a for i, a in enumerate(t) if not i or a != t[i - 1]]
            if len(t) > 3:
                flat, last = [], (0, 0)
                for x, y in t:
                    flat += [x - last[0], y - last[1]]
                    last = (x, y)
                kept.append(flat)
        two = p.get("ISO_A2_EH") or p.get("ISO_A2") or ""
        out[p["ADM0_A3"]] = {"en": p["NAME_EN"] or p["NAME"], "short": p["NAME"], "long": p["NAME_LONG"], "bn": p.get("NAME_BN") or "", "iso": two if len(two) == 2 and two.isalpha() else "",
                             "q": round(q, 6), "main": sum(1 for r in main_ if r is rings[0] or area(r) >= small), "rings": kept, "type": p["TYPE"]}
    text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    open(dest, "w", encoding="utf-8").write(text)
    print(len(out), "countries,", sum(len(r) // 2 for c in out.values() for r in c["rings"]), "points,", len(text) // 1000, "kB")


if __name__ == "__main__":
    main(*sys.argv[1:3])
