"""Vyhodnotí měření kompasu z programu kompas/main.py.

Použití (ze složky wheelbit):  python -X utf8 tools/kompas.py a.csv b.csv
a.csv = podložené auto (rušení od motorů), b.csv = jízda po podlaze.
Úhly jsou ve stupních. Znaménko jen odlišuje směr, vlevo / vpravo neurčuje.
"""
import math
import sys


def load(path):
    """Měření po fázích: {název: [(čas, x, y), ...]} v pořadí, jak šly za sebou."""
    phases = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            t, name, x, y, _ = line.strip().split(",")
            phases.setdefault(name, []).append((int(t), int(x), int(y)))
    return phases


def settled(rows, skip=500):
    """Bez rozjezdu a doběhu na začátku fáze."""
    return [r for r in rows if r[0] >= rows[0][0] + skip]


def solve3(m, v):
    """Řešení 3 rovnic o 3 neznámých (Gaussova eliminace)."""
    a = [list(row) + [b] for row, b in zip(m, v)]
    for i in range(3):
        p = max(range(i, 3), key=lambda r: abs(a[r][i]))
        a[i], a[p] = a[p], a[i]
        if abs(a[i][i]) < 1e-9:
            raise ValueError("body neleží na kružnici")
        for r in range(3):
            if r != i:
                k = a[r][i] / a[i][i]
                a[r] = [p - k * q for p, q in zip(a[r], a[i])]
    return [a[i][3] / a[i][i] for i in range(3)]


def circle(points):
    """Proloží kružnici: střed (stálé rušení v autě), poloměr a odchylka bodů."""
    mx = sum(x for x, _ in points) / len(points)
    my = sum(y for _, y in points) / len(points)
    scale = max(math.hypot(x - mx, y - my) for x, y in points) or 1
    pts = [((x - mx) / scale, (y - my) / scale) for x, y in points]
    rows = [(x, y, 1.0) for x, y in pts]
    m = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    v = [sum(r[i] * (r[0] ** 2 + r[1] ** 2) for r in rows) for i in range(3)]
    a, b, c = solve3(m, v)
    radius = math.sqrt(c + a * a / 4 + b * b / 4)
    error = math.sqrt(sum((math.hypot(x - a / 2, y - b / 2) - radius) ** 2 for x, y in pts) / len(pts))
    return mx + a / 2 * scale, my + b / 2 * scale, radius * scale, error * scale


def diff(a, b):
    return (a - b + 180) % 360 - 180


def headings(rows, center):
    return [(t, math.degrees(math.atan2(y - center[1], x - center[0]))) for t, x, y in rows]


def mean(angles):
    return math.degrees(math.atan2(sum(math.sin(math.radians(a)) for a in angles),
                                   sum(math.cos(math.radians(a)) for a in angles)))


def noise(angles):
    m = mean(angles)
    return math.sqrt(sum(diff(a, m) ** 2 for a in angles) / len(angles))


def turned(hs):
    """O kolik se směr celkem otočil."""
    return sum(diff(b[1], a[1]) for a, b in zip(hs, hs[1:]))


def analyse(a, b):
    out = {}
    spin = settled(b["otaceni"])
    cx, cy, radius, error = circle([(x, y) for _, x, y in spin])
    center = (cx, cy)
    out["pole_uT"] = radius / 1000
    out["kruh_chyba_%"] = 100 * error / radius
    out["otaceni"] = turned(headings(spin, center))

    still = [h for _, h in headings(settled(a["stoji"]), center)]
    out["sum"] = noise(still)
    base = mean(still)
    for name in a:
        if name != "stoji":
            hs = [h for _, h in headings(settled(a[name]), center)]
            out["ruseni_" + name] = diff(mean(hs), base)
            out["sum_" + name] = noise(hs)

    # Skutečné stočení auta: porovnává stání před jízdou a po ní, motory neběží
    rest = {n: mean([h for _, h in headings(settled(b[n]), center)]) for n in ("stoji2", "stoji3", "stoji4")}
    out["stoceni_vpred"] = diff(rest["stoji3"], rest["stoji2"])
    out["stoceni_vzad"] = diff(rest["stoji4"], rest["stoji3"])
    return out


if __name__ == "__main__":
    result = analyse(load(sys.argv[1]), load(sys.argv[2]))
    for key, value in result.items():
        print("{:18s} {:8.1f}".format(key, value))
    if abs(result["otaceni"]) < 330:
        print("POZOR: auto se neotočilo o celý kruh, úhly nemusí být přesné.")
