"""Zkouška jízdy za světlem na PC (auto, světlo, kompas, ovladač i čas jsou simulované).

Pouští celý program auta. Použití (ze složky wheelbit):  python -X utf8 tools/svetlo.py [../build]
Každý řádek musí začínat OK, na konci DONE. Skutečné čidlo a světlo neověří.
"""
import importlib.util
import io
import math
import os
import random
import sys
import types
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SMALL = len(sys.argv) > 1      # zkouší se zmenšený program, například ze složky build
CAR = os.path.join(sys.argv[1] if SMALL else os.path.join(HERE, ".."), "auto")
sys.path.insert(0, CAR)
OFF, DRIVE, BACK, LIGHT = range(4)
COMPASS = "-38.8,7.6,14.1"


class Stop(Exception):
    pass


class Image:
    def __init__(self, w=5, h=5):
        self.count = 0

    def set_pixel(self, x, y, v):
        assert 0 <= x < 5 and 0 <= y < 5
        self.count += 1


for _n in ("ALL_CLOCKS", "ARROW_N", "HAPPY", "SAD", "HOUSE", "YES", "NO", "ASLEEP", "ARROW_S", "ARROW_E", "ARROW_W"):
    setattr(Image, _n, _n)


class World:
    """Auto se zpožděnými koly, kompas a světla na podlaze. Světlo = funkce času (x, y, síla) nebo None."""

    def __init__(self, *lamps, seed=1, heading=0.0, drift=1.0, narrow=2, ambient=0.05, noise=3, sign=1,
                 compass=COMPASS, bias=0, jam=(0, 0)):
        self.lamps, self.drift, self.narrow = lamps, drift, narrow
        self.ambient, self.noise, self.sign = ambient, noise, sign
        self.rnd = random.Random(seed)
        self.files = {"kompas.txt": compass} if compass else {}
        self.bias, self.jam = bias, jam     # chyba nastavení kompasu v uT, čas silného rušení
        self.t = 0
        self.x = self.y = 0.0
        self.heading = heading
        self.duty = [0, 0]
        self.wheel = [0.0, 0.0]
        self.felt = ambient
        self.field = (0, 0)
        self.show = []
        self.moving = []
        self.track = []

    def lux(self):
        total = self.ambient
        for lamp in self.lamps:
            now = lamp(self.t)
            if now:
                dx, dy = now[0] - self.x, now[1] - self.y
                d = max(math.hypot(dx, dy), 0.05)
                angle = math.atan2(dx, dy) - math.radians(self.heading)
                total += now[2] * max(0.0, math.cos(angle)) ** self.narrow / (d * d)
        return total

    def step(self, ms):
        for _ in range(ms):
            self.t += 1
            for i, sign in ((0, 1), (1, -1)):
                pulse = (self.duty[i] * 20000 / 1023 - 1500) * sign if self.duty[i] else 0
                if i == 1 and pulse > 0:
                    pulse -= 70 * self.drift
                self.wheel[i] += (140 * math.tanh(pulse / 280) - self.wheel[i]) * 0.01
            self.heading += (self.wheel[0] - self.wheel[1]) / 1000
            go = math.radians(sum(self.wheel) / 2) * 0.11 / 1000
            self.x += go * math.sin(math.radians(self.heading))
            self.y += go * math.cos(math.radians(self.heading))
            self.felt += (self.lux() - self.felt) * 0.03      # fotorezistor reaguje asi za 30 ms
            if self.t % 100 == 0:       # kompas měří desetkrát za vteřinu, motory ho trochu ruší
                a = math.radians(-self.heading + 5 * sum(self.wheel) / 280)
                far = 60000 if self.jam[0] <= self.t < self.jam[1] else 0
                self.field = tuple(int(c + 14100 * f(a) + self.rnd.gauss(0, 450)) for c, f in
                                   ((-38800 + 1000 * self.bias + far, math.cos), (7600, math.sin)))
                self.track.append((self.t, self.x, self.y))

    def analog(self):
        r = 10 / max(self.felt, 1e-4) ** 0.7                  # odpor klesá se světlem
        v = 1023 * 10 / (10 + r) + self.rnd.gauss(0, self.noise)
        return max(0, min(1023, round(v if self.sign > 0 else 1023 - v)))

    def distance(self, lamp=0):
        now = self.lamps[lamp](self.t)
        return math.hypot(now[0] - self.x, now[1] - self.y)

    def home(self):
        return math.hypot(self.x, self.y)

    def far(self):
        return max(math.hypot(x, y) for _, x, y in self.track)


class Loader:
    """Načte soubory pro jízdu za světlem se simulovaným ukládáním. sources None = chybí."""

    def __init__(self, sources, fake_open):
        self.sources, self.open = sources, fake_open

    def find_spec(self, name, path, target=None):
        if name not in ("hledani", "rozhled"):
            return None
        if self.sources is None:
            raise ImportError(name)
        return importlib.util.spec_from_loader(name, self)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        module.open = self.open
        exec(compile(self.sources[module.__name__], module.__name__, "exec"), module.__dict__)


class Memory(dict):
    """Registry čipu, řeč se tady nezkouší."""

    def __missing__(self, key):
        return 0


def run(world, end, modes=(), until=None, sign=1, missing=False, speed=0):
    """modes = [(od kdy, režim ovladače)], None = ovladač mlčí. Bez modes se světlo zapne v 500 ms."""
    modes = list(modes) or [(0, OFF), (500, LIGHT)]
    inbox = []
    for (start, mode), (stop, _) in zip(modes, modes[1:] + [(end, None)]):
        if mode is not None:
            inbox += [(t, "WB,{},0,0,{}".format(speed if mode == DRIVE else 0, mode)) for t in range(start, stop, 55)]

    class Writer(io.StringIO):
        def close(self):
            world.files[self.name] = self.getvalue()
            super().close()

    def fake_open(name, mode="r"):
        if mode == "w":
            w = Writer()
            w.name = name
            return w
        if name not in world.files:
            raise OSError(2)
        return io.StringIO(world.files[name])

    def sleep(ms):
        world.step(ms)
        if world.t >= end or until and world.show and world.show[-1][1] == until and world.show[-1][0] > 600 and world.t > world.show[-1][0] + 1000:
            raise Stop

    nothing = types.SimpleNamespace(was_pressed=lambda: False)

    def pin(i):
        def write_analog(v):
            assert isinstance(v, int) and 0 <= v <= 1023
            assert v == 0 or 1000 < v * 20000 / 1023 < 2000, v
            world.duty[i] = v
            world.moving.append((world.t, any(world.duty)))
        return types.SimpleNamespace(write_analog=write_analog, set_analog_period=lambda ms: None)

    def receive_into(buf):
        if not inbox or inbox[0][0] > world.t:
            return None
        data = b"\x01\x00\x01" + inbox.pop(0)[1].encode()
        buf[:len(data)] = data
        return len(data)

    m = types.ModuleType("microbit")
    m.__dict__.update(
        Image=Image, sleep=sleep, running_time=lambda: world.t, button_a=nothing, button_b=nothing,
        pin_logo=types.SimpleNamespace(is_touched=lambda: False),
        accelerometer=types.SimpleNamespace(get_values=lambda: (0, 0, -1000)),
        pin0=types.SimpleNamespace(read_analog=world.analog), pin1=pin(0), pin2=pin(1),
        compass=types.SimpleNamespace(get_x=lambda: world.field[0], get_y=lambda: world.field[1]),
        display=types.SimpleNamespace(show=lambda i, **k: world.show.append((world.t, i))))
    def module(name, **parts):
        sys.modules[name] = types.ModuleType(name)
        sys.modules[name].__dict__.update(parts)

    sys.modules["microbit"] = m
    module("radio", config=lambda **k: None, on=lambda: None, send_bytes=lambda data: None, receive_bytes_into=receive_into)
    module("music", pitch=lambda *a, **k: None, stop=lambda pin: None)
    module("machine", mem32=Memory())
    module("micropython", asm_thumb=lambda f: lambda *a: 0)
    for name in ("vysilacka", "hledani", "rozhled"):
        sys.modules.pop(name, None)
    sources = {}
    for name in ("hledani", "rozhled"):
        with open(os.path.join(CAR, name + ".py"), encoding="utf-8") as f:
            sources[name] = f.read()
    if sign < 0:
        assert sources["hledani"].count("LIGHT_DIR = 1 ") == 1
        sources["hledani"] = sources["hledani"].replace("LIGHT_DIR = 1 ", "LIGHT_DIR = -1 ")
    sys.meta_path.insert(0, Loader(None if missing else sources, fake_open))
    try:
        with open(os.path.join(CAR, "main.py"), encoding="utf-8") as f:
            exec(compile(f.read(), "main.py", "exec"), {"__name__": "__main__", "open": fake_open})
    except Stop:
        pass
    finally:
        sys.meta_path[:] = [x for x in sys.meta_path if not isinstance(x, Loader)]
    return world


def still(world, t):
    return not [m for when, m in world.moving if when <= t][-1]


def when(world, picture, after=600):
    return [t for t, i in world.show if i == picture and t >= after]


def lamp(x, y, power, on=0, off=1e9):
    return lambda t: (x, y, power) if on <= t < off else None


def tries(name, power=1.0, **kw):
    """Různé směry a šumy, vždy musí dojet blízko ke světlu."""
    worst, times = 0, []
    for seed in range(8):
        angle = seed * math.pi / 4
        w = run(World(lamp(1.5 * math.sin(angle), 1.5 * math.cos(angle), power), seed=seed, **kw),
                60000, until="HAPPY", sign=kw.get("sign", 1))
        worst = max(worst, w.distance())
        times += when(w, "HAPPY")[:1] or [60000]
    return name, worst < 0.4 and max(times) < 60000, "nejhůř {:.2f} m, {} až {} s".format(
        worst, min(times) // 1000, max(times) // 1000)


def heads(name, power, near=0.7, **kw):
    """Slabé světlo nemusí stačit na zastavení, ale auto se k němu musí dostat."""
    good, info = 0, []
    for seed in range(8):
        angle = seed * math.pi / 4 + 0.2
        x, y = 1.5 * math.sin(angle), 1.5 * math.cos(angle)
        w = run(World(lamp(x, y, power), seed=seed, **kw), 25000, until="HAPPY")
        close = min(math.hypot(x - a, y - b) for _, a, b in w.track)
        info.append(round(close, 2))
        good += close < near
    return name, good == 8, info


def dark(name, **kw):
    seen = 0
    for seed in range(8):
        w = run(World(seed=seed, **kw), 14000)
        seen += bool(when(w, "ARROW_N")) or not when(w, "SAD")
    return name, seen == 0, "omylů {} z 8".format(seen)


def stronger(name, **kw):
    """Dvě světla ve stejné vzdálenosti, auto musí k silnějšímu."""
    good = 0
    for seed in range(8):
        a = seed * math.pi / 4
        b = a + math.radians(110 if seed % 2 else -140)
        w = run(World(lamp(1.5 * math.sin(a), 1.5 * math.cos(a), 1.0), lamp(1.5 * math.sin(b), 1.5 * math.cos(b), 0.5),
                      seed=seed, **kw), 60000, until="HAPPY")
        good += w.distance() < 0.4
    return name, good == 8, "{} z 8".format(good)


def back(name, press, near=0.35, lamps=None, end=110000, **kw):
    """Po B se vrátí na start. press = čas stisku, None = až po dojetí ke světlu."""
    info, good = [], 0
    for seed in range(8):
        a = seed * math.pi / 4 + 0.1
        args = lamps or (lamp(1.5 * math.sin(a), 1.5 * math.cos(a), 1.0),)
        t = press or when(run(World(*args, seed=seed, **kw), 60000, until="HAPPY"), "HAPPY")[0] + 2000
        w = run(World(*args, seed=seed, **kw), end, [(0, OFF), (500, LIGHT), (t, BACK)], until="YES")
        info.append(round(w.home(), 2))
        good += bool(when(w, "YES")) and bool(when(w, "HOUSE")) and w.home() < near and w.far() > 0.4 and still(w, w.t)
    return name, good == 8, info


def basics():
    front = lamp(0, 1.5, 1.0)
    out = []

    def check(name, ok, info=""):
        out.append((name, ok, info))

    def dots(world):
        return [i.count for _, i in world.show if isinstance(i, Image)]

    w = run(World(front), 6000, [(0, OFF)])
    check("bez zapnutí stojí", still(w, 5900))
    w = run(World(front), 6000)
    check("při rozhlížení ukazuje světlo", len(set(dots(w))) > 3 and max(dots(w)) >= 9, sorted(set(dots(w))))
    w = run(World(), 16000)
    check("bez světla zastaví", when(w, "SAD") and still(w, when(w, "SAD")[0] + 400))
    w = run(World(front), 17000, [(0, OFF), (500, LIGHT), (14000, OFF)])
    check("A zastaví bez návratu", not still(w, 13900) and still(w, 14400) and still(w, 16900) and not when(w, "HOUSE"))
    w = run(World(front), 21000, [(0, OFF), (500, LIGHT), (14000, BACK), (18000, OFF)])
    check("A zastaví návrat", when(w, "HOUSE") and not still(w, 17900) and still(w, 18400) and still(w, 20900))
    w = run(World(front), 9000, [(0, OFF), (500, LIGHT), (4000, BACK)])
    check("B při rozhlížení: zůstane na startu", when(w, "YES") and w.home() < 0.05 and still(w, 8900), round(w.home(), 2))
    w = run(World(front), 45000, [(0, OFF), (500, LIGHT), (14000, BACK), (32000, OFF), (33000, LIGHT)])
    check("po návratu jde hledat znovu", when(w, "YES") and not still(w, 34000) and when(w, "ARROW_N", 33000))
    notes = w.files.get("svetlo.txt", "").split("\n")
    check("uloží naměřené světlo", len(notes) == 2 and len(notes[0].split()) == 26, notes[0][:40])
    w = run(World(lamp(0, 1.5, 1.0, off=14000)), 25000)
    check("zhasnuté světlo znovu hledá", when(w, "ARROW_N") and [t for t, i in w.show if t > 14000 and isinstance(i, Image)])
    return out


def together():
    """Přepínání mezi řízením a světlem, výpadky ovladače."""
    front = lamp(0, 1.5, 1.0)
    out = []

    def check(name, ok, info=""):
        out.append((name, ok, info))

    w = run(World(front), 70000, [(0, OFF), (500, LIGHT), (14000, None), (17000, LIGHT), (23000, BACK), (26000, None),
                                  (29000, BACK)], until="YES")
    check("výpadky ovladače: stojí a pak pokračuje", not still(w, 13900) and still(w, 15000) and still(w, 16900)
          and not still(w, 18500) and still(w, 27000) and still(w, 28900) and when(w, "YES") and w.home() < 0.35, round(w.home(), 2))
    w = run(World(front), 40000, [(0, OFF), (500, LIGHT), (3000, None), (6000, LIGHT)], until="HAPPY")
    check("výpadek při rozhlížení", still(w, 4000) and still(w, 5900) and when(w, "HAPPY"))
    w = run(World(front), 60000, [(0, OFF), (500, DRIVE), (4500, OFF), (5500, LIGHT), (19000, BACK)], until="YES", speed=-60)
    x, y = [p[1:] for p in w.track if p[0] <= 5500][-1]
    far = math.hypot(w.x - x, w.y - y)
    check("start je tam, kde se zapnulo světlo", when(w, "YES") and far < 0.35 and w.home() > 0.4, round(far, 2))
    w = run(World(front), 60000, [(0, OFF), (500, LIGHT), (14000, OFF), (15000, DRIVE), (18000, BACK)], until="YES", speed=60)
    x, y = [p[1:] for p in w.track if p[0] <= 15000][-1]
    far = math.hypot(w.x - x, w.y - y)
    check("po světle jde řídit a vrátit se", when(w, "YES") and far < 0.3 and w.home() > 0.4, round(far, 2))
    w = run(World(front), 6000, missing=True)
    check("bez hledani.py stojí a ukáže křížek", still(w, 5900) and when(w, "NO", 0))
    return out


def walk(t):
    """Baterka se po 25 s pomalu odnáší pryč."""
    s = max(0, min(t - 25000, 25000)) / 1000
    return 0.05 * s, 1.2 + 0.03 * s, 1.0


def moving():
    w = run(World(walk), 90000)
    first = "jede za světlem, které se pohybuje", w.distance() < 0.45 and len(when(w, "HAPPY")) > 1, round(w.distance(), 2)
    w = run(World(walk), 170000, [(0, OFF), (500, LIGHT), (90000, BACK)], until="YES")
    return [first, ("vrátí se i po novém hledání", when(w, "YES") and w.home() < 0.5, round(w.home(), 2))]


BLIND = dict(compass=None)
TESTS = [
    (tries, "dojede ke světlu 1,5 m daleko", {}),
    (tries, "dojede s trubičkou na čidle", dict(narrow=6)),
    (tries, "dojede i při větším šumu", dict(noise=8)),
    (tries, "dojede, když kola neuhýbají", dict(drift=0.0)),
    (tries, "dojede, když kola uhýbají víc", dict(drift=1.6)),
    (tries, "dojede v osvětlené místnosti", dict(ambient=0.3)),
    (tries, "dojede s nepřesným kompasem", dict(bias=4)),
    (tries, "dojede s úplně špatným kompasem", dict(compass="-20,20,14")),
    (tries, "dojede bez kompasu", BLIND),
    (tries, "dojede, i když je kompas chvíli rušený", dict(jam=(9000, 13000))),
    (heads, "5x slabší světlo v šeru", dict(power=0.2)),
    (heads, "10x slabší světlo v šeru", dict(power=0.1)),
    (heads, "5x slabší světlo v osvětlené místnosti", dict(power=0.2, ambient=0.3)),
    (heads, "10x slabší světlo v osvětlené místnosti", dict(power=0.1, ambient=0.3)),
    (heads, "10x slabší světlo s trubičkou", dict(power=0.1, narrow=6)),
    (dark, "šum není světlo", {}),
    (dark, "velký šum není světlo", dict(noise=8, ambient=0.3)),
    (dark, "šum není světlo ani bez kompasu", dict(compass=None, noise=8)),
    (stronger, "ze dvou světel vybere silnější", {}),
    (stronger, "ze dvou světel vybere silnější s trubičkou", dict(narrow=6)),
    (back, "návrat od světla", dict(press=None)),
    (back, "návrat z půlky cesty", dict(press=15000)),
    (back, "návrat, když kola uhýbají víc", dict(press=None, drift=1.6)),
    (back, "návrat s nepřesným kompasem", dict(press=None, bias=4)),
    (back, "návrat s úplně špatným kompasem", dict(press=None, compass="-20,20,14")),
    (back, "návrat s dvojnásobným poloměrem", dict(press=None, compass="-37.7,7.1,27")),
    (back, "návrat bez kompasu", dict(press=12000, compass=None, near=0.6)),
    (basics, None, {}),
    (together, None, {}),
    (moving, None, {}),
]
if not SMALL:       # ve zmenšeném programu se směr čidla nedá najít podle názvu
    TESTS.append((tries, "dojede s obráceným čidlem", dict(sign=-1)))


def work(i):
    test, name, kw = TESTS[i]
    return [test(name, **kw)] if name else test()


if __name__ == "__main__":
    bad = 0
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        for rows in pool.map(work, range(len(TESTS))):
            for name, ok, info in rows:
                bad += not ok
                print("OK   " if ok else "CHYBA", name, info)
    print("DONE" if not bad else "CHYB: {}".format(bad))
    sys.exit(bad > 0)
