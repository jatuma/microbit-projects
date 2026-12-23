"""Test mazlíčka na PC, bez micro:bitu (hardware i čas jsou simulované).

Použití (ze složky vanocni-darek):  python -X utf8 tools/pettest.py main.py
Každý řádek musí začínat OK, na konci DONE. S parametrem --ukaz vypíše i obličeje.
Nenahrazuje zkoušku na desce: zvuk, citlivost mikrofonu a náklon neověří.
"""
import random
import sys

NAMES = {
    "HAPPY": "00000:09090:00000:90009:09990", "HEART": "09090:99999:99999:09990:00900",
    "HEART_SMALL": "00000:09090:09990:00900:00000", "ASLEEP": "00000:99099:00000:09990:00000",
    "CONFUSED": "00000:09090:00000:09090:90909", "SURPRISED": "09090:00000:00900:09090:00900",
    "NO": "90009:09090:00900:09090:90009",
}


class Image:
    def __init__(self, a="00000:00000:00000:00000:00000", h=None):
        if h is not None:
            a = "00000:00000:00000:00000:00000"
        self.p = [[int(c) for c in r] for r in a.split(":")]
        assert len(self.p) == 5 and all(len(r) == 5 for r in self.p), a

    def text(self):
        return ":".join("".join(str(c) for c in r) for r in self.p)

    def copy(self):
        return Image(self.text())

    def get_pixel(self, x, y):
        return self.p[y][x]

    def set_pixel(self, x, y, v):
        assert 0 <= x < 5 and 0 <= y < 5 and 0 <= v <= 9
        self.p[y][x] = v

    def _shift(self, dx, dy):
        o = Image()
        for y in range(5):
            for x in range(5):
                if 0 <= x - dx < 5 and 0 <= y - dy < 5:
                    o.p[y][x] = self.p[y - dy][x - dx]
        return o

    def shift_left(self, n):
        return self._shift(-n, 0)

    def shift_right(self, n):
        return self._shift(n, 0)

    def shift_up(self, n):
        return self._shift(0, -n)

    def shift_down(self, n):
        return self._shift(0, n)


for _k in NAMES:
    setattr(Image, _k, Image(NAMES[_k]))
Image.ALL_CLOCKS = []


class Stop(Exception):
    pass


class World:
    """Čas a vstupy. events = [(od_ms, do_ms, co)], co: a b logo down shake loud"""

    def __init__(self, events, limit):
        self.now = 0
        self.events = events
        self.limit = limit
        self.seen = {}
        self.frames = []

    def active(self, what):
        return any(s <= self.now < e and w == what for s, e, w in self.events)

    def happened(self, what):
        """Začala událost od posledního dotazu?"""
        last = self.seen.get(what, -1)
        self.seen[what] = self.now
        return any(last < s <= self.now and w == what for s, e, w in self.events)


class Button:
    def __init__(self, w, name):
        self.w, self.name = w, name

    def is_pressed(self):
        return self.w.active(self.name)

    def was_pressed(self):
        return self.w.happened(self.name)

    def is_touched(self):
        return self.w.active(self.name)


class Display:
    def __init__(self, w):
        self.w = w

    def show(self, img, delay=0):
        self.w.frames.append((self.w.now, img.text()))

    def clear(self):
        self.show(Image())


class Accel:
    def __init__(self, w):
        self.w = w

    def current_gesture(self):
        return "face down" if self.w.active("down") else "face up"

    def get_z(self):
        return 1000 if self.w.active("down") else -1000

    def was_gesture(self, g):
        return self.w.happened(g)

    def get_gestures(self):
        self.w.happened("shake")
        return ()


class Mic:
    def __init__(self, w):
        self.w = w

    def was_event(self, e):
        return self.w.happened("loud")


class Mute:
    def set_tempo(self, **k):
        pass

    def play(self, *a, **k):
        pass

    pitch = stop = play


class Sound:
    TWINKLE = GIGGLE = SLIDE = SPRING = YAWN = SAD = MYSTERIOUS = HAPPY = 0


class SoundEvent:
    LOUD = 1


def load(src, world, hearts):
    """Spustí main.py bez úvodu a menu; vrátí jeho jmenný prostor."""
    for line in ("from microbit import *", "import music", "import audio", "import random"):
        assert line in src
        src = src.replace(line + "\n", "\n")
    src = src[:src.rindex("intro()\n")]

    def sleep(ms):
        assert ms >= 0
        world.now += max(1, ms)
        if world.now > world.limit:
            raise Stop()
    ns = {"__name__": "main", "Image": Image, "Sound": Sound, "SoundEvent": SoundEvent,
          "random": random, "sleep": sleep, "running_time": lambda: world.now,
          "display": Display(world), "button_a": Button(world, "a"),
          "button_b": Button(world, "b"), "pin_logo": Button(world, "logo"),
          "accelerometer": Accel(world), "microphone": Mic(world),
          "music": Mute(), "audio": Mute()}
    exec(src, ns)
    world.saved = hearts
    ns["load_pet"] = lambda: world.saved

    def save(n):
        world.saved = n
    ns["save_pet"] = save
    return ns


def run(src, hearts, events, limit):
    """Vrátí (svět, čas odchodu logem nebo None, jmenný prostor)."""
    w = World(events, limit)
    ns = load(src, w, hearts)
    try:
        ns["mode_mazlicek"]()
        return w, w.now, ns
    except Stop:
        return w, None, ns


def shown(w, img, since=0):
    return any(t >= since and f == img.text() for t, f in w.frames)


def main(src, show=False):
    bad = []

    def check(name, ok):
        print("OK  " if ok else "FAIL", name)
        if not ok:
            bad.append(name)

    w, _, ns = run(src, -1, [], 30000)
    check("vajíčko se vylíhne i samo", w.saved == 0)
    w, _, ns = run(src, -1, [(1000, 1100, "a"), (3500, 3600, "b"), (6000, 6100, "shake")], 9000)
    check("vajíčko praská od tlačítek a zatřesení", w.saved == 0)

    # první přání (mrkev) přijde po 3 s
    w, _, ns = run(src, 0, [], 60000)
    check("bez péče se nic neztratí", w.saved == 0)
    check("nesplněné přání zesmutní", shown(w, ns["pet_face"](1, "sad")))
    carrot = [f for t, f in w.frames if 3000 < t < 4500]
    check("světýlko běží k tlačítku A", any(f.split(":")[2][0] == "9" for f in carrot))
    w, _, ns = run(src, 0, [(5000, 5100, "a")], 8000)
    check("mrkev + A = srdíčko", w.saved == 1 and shown(w, Image.HEART))
    w, _, ns = run(src, 0, [(5000, 5100, "b")], 8000)
    check("mrkev + B = nic, přání trvá", w.saved == 0 and not shown(w, Image.HEART)
          and shown(w, ns["CARROT"], 5500))
    w, _, ns = run(src, 1, [(5000, 5100, "a")], 8000)
    check("míček + A = nic", w.saved == 1)
    w, _, ns = run(src, 1, [(5000, 5100, "b")], 8000)
    check("míček + B = srdíčko", w.saved == 2)
    ball = [f for t, f in run(src, 1, [], 4500)[0].frames if t > 3000]
    check("světýlko běží k tlačítku B", any(f.split(":")[2][4] == "9" for f in ball))
    w, _, ns = run(src, 2, [(5000, 9000, "down")], 12000)
    check("měsíc + otočit na 4 s = srdíčko", w.saved == 3)
    w, _, ns = run(src, 2, [(5000, 6000, "down")], 9000)
    check("měsíc + otočit jen na 1 s = nic", w.saved == 2)
    w, _, ns = run(src, 2, [(5000, 6500, "down"), (6600, 9000, "down")], 12000)
    check("krátký zákmit spánek nepřeruší", w.saved == 3)
    w, _, ns = run(src, 0, [(500, 600, "a")], 2900)
    check("A bez přání = žvýká, bez srdíčka", w.saved == 0 and shown(w, ns["pet_face"](1, "chew")))
    w, _, ns = run(src, 0, [(500, 1500, "down")], 2900)
    check("schovávaná", shown(w, Image.SURPRISED) and w.saved == 0)
    w, _, ns = run(src, 3, [(1500, 1600, "shake")], 2900)
    check("zatřesení bez trestu", shown(w, Image.CONFUSED) and w.saved == 3)
    w, _, ns = run(src, 3, [(1500, 1600, "loud")], 2900)
    check("tlesknutí bez trestu", shown(w, Image.SURPRISED) and w.saved == 3)

    # růst
    face = ns["pet_face"]
    w, _, ns = run(src, 4, [(t, t + 50, k) for t in range(5000, 40000, 7000) for k in ("a",)]
                   + [(t + 3500, t + 3550, "b") for t in range(5000, 40000, 7000)]
                   + [(40000, 44000, "down")], 60000)
    check("5. srdíčko: narostou krátké uši", w.saved >= 5 and shown(w, face(2, "laugh")))
    check("růst: 0-4 / 5-19 / 20+", [ns["pet_stage"](n) for n in (0, 4, 5, 19, 20, 99)]
          == [1, 1, 2, 2, 3, 3])
    faces = [face(s, m).text() for s in (1, 2, 3) for m in ("calm", "laugh", "sad", "chew", "blink")]
    check("všech 15 obličejů je různých", len(set(faces)) == 15)

    # logo
    for name, at in (("v klidu", 1000), ("při přání", 4000), ("během krmení", 5300)):
        _, left, _ = run(src, 0, [(5000, 5100, "a"), (at, at + 60, "logo")], 20000)
        check("logo %s: ven do 0,1 s" % name, left is not None and left - at <= 100)
    _, left, _ = run(src, 2, [(5000, 9000, "down"), (5500, 9000, "logo")], 12000)
    check("logo zakryté dlaní při spánku nevyhodí do menu", left is None)

    # nové vajíčko
    both = [(1000, 5000, "a"), (1000, 5000, "b")]
    check("A+B 3 s = nové vajíčko", run(src, 7, both, 5000)[0].saved == -1)
    both = [(1000, 2000, "a"), (1000, 2000, "b")]
    check("A+B jen 1 s = nic", run(src, 7, both, 2900)[0].saved == 7)

    # hodina náhodného mačkání: nic nespadne, srdíčka neubývají
    ev = []
    t = 0
    while t < 1800000:
        t += random.randint(200, 9000)
        k = random.choice(("a", "b", "down", "shake", "loud"))
        ev.append((t, t + (4000 if k == "down" else 80), k))
    # události po blocích, aby hledání nebylo pomalé
    h = 0
    ok = True
    for i in range(0, len(ev), 40):
        part = ev[i:i + 40]
        t0 = part[0][0] - 100
        w, _, _ = run(src, h, [(s - t0, e - t0, k) for s, e, k in part], part[-1][0] - t0)
        ok = ok and w.saved >= h
        h = w.saved
    check("půl hodiny náhodného hraní (%d srdíček)" % h, ok and h > 20)

    if show:
        table = [("%d %s" % (s, m), face(s, m)) for s in (1, 2, 3) for m in ("calm", "laugh", "sad")]
        table += [("mrkev", ns["CARROT"]), ("míček", ns["TOY"]), ("měsíc", ns["MOON"]), ("vajíčko", ns["EGG"])]
        for name, img in table:
            print("\n" + name)
            for r in img.p:
                print(" ".join("#" if c > 6 else "+" if c else "." for c in r))
    print("CHYBY: %s" % bad if bad else "DONE")
    return not bad


if __name__ == "__main__" and len(sys.argv) > 1:
    with open(sys.argv[1], encoding="utf-8") as f:
        source = f.read()
    sys.exit(0 if main(source, "--ukaz" in sys.argv) else 1)
