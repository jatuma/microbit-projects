"""Zkouška auta a ovladače na PC, bez micro:bitů (hardware i čas jsou simulované).

Použití (ze složky wheelbit):  python -X utf8 tools/jizda.py
Ovladač dostane předem dané náklony a tlačítka, jeho zprávy se přehrají autu.
Mikrofon a AD převodník jsou jen napodobené, skutečný zvuk neověří.
Rovnou jízdu a návrat zkouší na modelu auta, které uhýbá podobně, jako ukázalo měření kompasu.
Odhad polohy, který auto posílá, porovná se skutečnou polohou modelu.
Každý řádek musí začínat OK, na konci DONE. Směr kol a dosah rádia neověří.
"""
import io
import math
import os
import random
import re
import struct
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..")     # složka s auto a ovladac
sys.path.insert(0, os.path.join(PROGRAMS, "auto"))
sys.dont_write_bytecode = True


ADC, PPI, PWM = 0x40007000, 0x4001F000, 0x4002D000


class Chip:
    """Napodobený převodník SAADC a PWM reproduktoru, oba pracují přímo s pamětí programu."""

    def __init__(self, now, sound):
        self.now, self.sound = now, sound
        self.regs, self.places = {}, []
        self.start = self.target = self.next = None
        self.done = 0
        self.taken = []         # časy všech nahraných vzorků
        self.voice = []         # (čas, přehrané vzorky) pro každou řeč
        self.began = None       # od kdy PWM hraje

    def address(self, block):
        if len(block) > 2000:       # paměť přehrávače v autě
            self.ring = memoryview(block).cast("H")
            return 0x20010000
        self.places.append(block)
        return 0x20000000 + len(self.places) - 1

    def play(self):
        """Dopočítá, co reproduktor od minula zahrál."""
        if self.began is not None:
            out = self.voice[-1][1]
            for i in range(len(out), int((self.now[0] - self.began) * 31.25)):
                out.append(self.ring[i % len(self.ring)])

    def shift(self, past, data, at):
        past[:] = past[32:40] + data[at:at + 32]
        assert len(past) == 40

    def expand(self, place, past, taps):
        self.play()
        at = (place - 0x20010000) // 2
        for i in range(128):
            v = sum(taps[i % 4 + 4 * j] * (past[8 + i // 4 - j] - 128) for j in range(8))
            self.ring[at + i] = max(0, min(512, (v >> 10) + 256))

    def pack(self, place, block, gain, step):
        packet = self.places[place - 5 - 0x20000000]
        for i in range(224):
            packet[5 + i] = max(0, min(255, (block[i] * gain >> 16) + 128))
            gain += step
        assert gain > -300

    def sharpen(self, place, count, last):
        block = self.places[place - 0x20000000]
        for i in range(count):
            block[i], last = block[i] - last, block[i]
        return last

    def fill(self):
        """Dopočítá bloky, které se od minula stihly nahrát."""
        size = self.regs.get(ADC + 0x630, 0)
        rate = 16e6 / (self.regs.get(ADC + 0x5F8, 0) & 0x7FF or 2047) / (1 << self.regs.get(ADC + 0x5F4, 0))
        while self.start is not None and self.now[0] >= self.start + (self.done + 1) * size * 1000 / rate:
            assert self.regs.get(ADC + 0x104) == 0, "program nestihl předchozí blok"
            for i in range(size):
                t = self.start / 1000 + (self.done * size + i) / rate
                self.taken.append(t)
                self.target[i] = self.sound(t)
            self.done += 1
            self.regs[ADC + 0x104] = 1
            assert self.regs.get(PPI + 0x500) and self.regs[PPI + 0x510] == ADC + 0x104 and self.regs[PPI + 0x514] == ADC
            self.target = self.places[self.regs[ADC + 0x62C] - 0x20000000]

    def __getitem__(self, a):
        self.fill()
        return self.regs.get(a, 0)

    def __setitem__(self, a, v):
        self.fill()
        self.regs[a] = v
        if a == PWM + 8:
            assert self.regs[PWM + 0x500] == 1 and self.regs[PWM + 0x560] == 0 and self.regs[PWM + 0x508] == 512
            assert not self.regs.get(0x40021500), "na pinu jsou dvě PWM"
            assert self.regs[PWM + 0x540] - self.regs[PWM + 0x520] == len(self.ring) == 2 * self.regs[PWM + 0x524]
            self.began = self.now[0]
            self.voice.append((self.now[0], []))
        elif a == PWM + 0x500 and v == 0:
            self.play()
            self.began = None
        elif a == PPI + 0x504:
            self.regs[PPI + 0x500] = v
        elif a == PPI + 0x508:
            self.regs[PPI + 0x500] = 0
        elif a == ADC:
            assert self.regs[ADC + 0x500] == 1 and self.regs[ADC + 0x510] == 4
            self.target = self.places[self.regs[ADC + 0x62C] - 0x20000000]
            self.regs[ADC + 0x100] = 1
        elif a == ADC + 4:
            assert self.regs[ADC + 0x5F8] & 0x1000
            self.start, self.done = self.now[0], 0
        elif a == ADC + 8:
            self.start = None
            self.regs[ADC + 0x114] = 1


class Stop(Exception):
    pass


class Image:
    def __init__(self, a):
        self.p = [[int(c) for c in r] for r in a.split(":")]

    def set_pixel(self, x, y, v):
        assert 0 <= x < 5 and 0 <= y < 5 and 0 <= v <= 9
        self.p[y][x] = v


class Car:
    """Model auta: kola se zpožděním, uhýbání a kompas s hlukem a rušením od motorů."""

    def __init__(self, drift=1.0, disturb=5, seed=1):
        self.rnd = random.Random(seed)
        self.drift = drift
        self.disturb = disturb      # posun kompasu ve stupních při plné rychlosti
        self.heading = 40.0         # stupně, roste doprava
        self.wheel = [0.0, 0.0]
        self.field = (0, 0)
        self.sampled = -100
        self.track = []
        self.x = self.y = self.length = 0.0     # poloha a ujetá dráha v metrech
        self.places = []

    def step(self, now, duties):
        for i, sign in ((0, 1), (1, -1)):
            pulse = (duties[i] * 20000 / 1023 - 1500) * sign if duties[i] else 0
            if i == 1 and pulse > 0:            # pravé kolo je dopředu slabší
                pulse -= 70 * self.drift
            want = 140 * math.tanh(pulse / 280)   # stupně/s na jedno kolo
            self.wheel[i] += (want - self.wheel[i]) * 0.2
        self.heading += (self.wheel[0] - self.wheel[1]) * 0.02
        self.track.append((now, self.heading))
        go = math.radians(sum(self.wheel) / 2) * 0.11 * 0.02    # kola jsou 11 cm od sebe
        self.x += go * math.sin(math.radians(self.heading))
        self.y += go * math.cos(math.radians(self.heading))
        self.length += abs(go)
        self.places.append((now, self.x, self.y, self.length))
        if now - self.sampled >= 100:           # kompas měří desetkrát za vteřinu
            self.sampled = now
            a = math.radians(-self.heading + self.disturb * sum(self.wheel) / 280)
            self.field = (int(-38800 + 14100 * math.cos(a) + self.rnd.gauss(0, 450)),
                          int(7600 + 14100 * math.sin(a) + self.rnd.gauss(0, 450)))

    def shake(self):
        """Akcelerometr v tisícinách g: za jízdy se chvěje, vodorovně leží."""
        rough = 5 + sum(abs(w) for w in self.wheel) / 2
        return tuple(int(v + self.rnd.gauss(0, rough)) for v in (0, 0, -1000))

    def place(self, t):
        return [p[1:] for p in self.places if p[0] <= t][-1]

    def at(self, t):
        return [h for when, h in self.track if when <= t][-1]


for _n in ("HAPPY", "ASLEEP", "NO", "ARROW_N", "ARROW_S", "ARROW_E", "ARROW_W", "YES", "HOUSE", "ALL_CLOCKS", "MUSIC_QUAVER"):
    setattr(Image, _n, _n)


def run(path, end, events=(), inbox=(), car=None, files=None, sound=lambda t: 0, memory=60000, here=False):
    """Spustí program do času end. events = [(od, do, co, hodnota)], inbox = [(čas, zpráva)].

    here = přehraje řeč ovladač sám, místo aby ji poslal autu?
    """
    now = [0]
    log = {"out": [], "sent": [], "P1": [], "P2": [], "show": [], "horn": []}
    inbox = list(inbox)
    seen = set()
    files = {} if files is None else files

    class Writer(io.StringIO):
        def close(self):
            files[self.name] = self.getvalue()
            super().close()

    def fake_open(name, mode="r"):
        if "w" in mode:
            w = Writer()
            w.name = name
            return w
        if name not in files:
            raise OSError(2)
        return io.StringIO(files[name])

    def active(what):
        for e in events:
            if e[2] == what and e[0] <= now[0] < e[1]:
                return e
        return None

    def sleep(ms):
        for t in range(now[0] + 20, now[0] + ms + 1, 20):
            if car:
                car.step(t, (log["P1"][-1][1], log["P2"][-1][1]))
        now[0] += ms
        if now[0] >= end:
            raise Stop

    def button(name):
        def was_pressed():
            hit = False
            for e in events:
                if e[2] == name and e[0] <= now[0] and e not in seen:
                    seen.add(e)
                    hit = True
            return hit
        return types.SimpleNamespace(was_pressed=was_pressed,
                                     is_pressed=lambda: active(name) is not None)

    def axis(name):
        return lambda: (active(name) or (0, 0, name, 0))[3]

    def pin(name):
        def write_analog(v):
            assert isinstance(v, int) and 0 <= v <= 1023, v
            log[name].append((now[0], v))

        def set_analog_period(ms):
            assert ms == 20 and log[name], "perioda až po write_analog"
        return types.SimpleNamespace(write_analog=write_analog, set_analog_period=set_analog_period)

    def receive_into(buf):
        if not inbox or inbox[0][0] > now[0]:
            return None
        msg = inbox.pop(0)[1]
        buf[:len(msg)] = msg
        return len(msg)

    def send_bytes(data):
        if data[:2] == b"WV":
            now[0] += 8         # přepočet a odeslání jednoho paketu řeči
        log["sent"].append((now[0], bytes(data)))

    def receive_full():
        if not inbox or inbox[0][0] > now[0]:
            return None
        return inbox.pop(0)[1], -50, now[0] * 1000

    chip = Chip(now, sound)
    chip.regs[0x40021500] = 1       # MicroPython už reproduktor někdy použil
    blocks = []

    def mem_free():
        blocks.append(1)
        return memory - 470 * (len(blocks) - 1)

    m = types.ModuleType("microbit")
    m.__dict__.update(
        Image=Image, sleep=sleep, running_time=lambda: now[0],
        button_a=button("a"), button_b=button("b"), pin1=pin("P1"), pin2=pin("P2"),
        accelerometer=types.SimpleNamespace(get_x=axis("x"), get_y=axis("y"),
                                            get_values=lambda: active("accel")[3] if active("accel") else car.shake() if car else (0, 0, -1000)),
        pin_logo=types.SimpleNamespace(is_touched=lambda: active("logo") is not None),
        compass=types.SimpleNamespace(get_x=lambda: car.field[0], get_y=lambda: car.field[1]),
        display=types.SimpleNamespace(show=lambda i, **k: log["show"].append((now[0], i))))
    radio = types.ModuleType("radio")
    radio.__dict__.update(config=lambda **k: log.update(group=k["group"]), on=lambda: None,
                          send=lambda s: log["sent"].append((now[0], text(s))), send_bytes=send_bytes,
                          receive_bytes_into=receive_into, receive_full=receive_full)
    machine = types.ModuleType("machine")
    machine.mem32 = chip
    micropython = types.ModuleType("micropython")
    micropython.asm_thumb = lambda f: getattr(chip, f.__name__)
    fake_gc = types.ModuleType("gc")
    fake_gc.__dict__.update(collect=lambda: None, mem_free=mem_free)
    log["mic"] = chip
    log["voice"] = chip.voice
    music = types.ModuleType("music")

    def pitch(f, ms, pin, wait):
        assert chip.regs[0x40021500] and not chip.regs.get(PWM + 0x500), "reproduktor není vrácený"
        log["horn"].append((now[0], 1))

    music.pitch = pitch
    music.stop = lambda pin: log["horn"].append((now[0], 0))
    sys.modules.update(microbit=m, radio=radio, music=music, machine=machine,
                       micropython=micropython, gc=fake_gc)
    sys.modules.pop("vysilacka", None)      # druhá část programu se načte znovu
    folder = os.path.dirname(os.path.join(PROGRAMS, path))      # zmenšené programy mají každý svou
    sys.path.insert(0, folder)
    try:
        with open(os.path.join(PROGRAMS, path), encoding="utf-8") as f:
            source = f.read()
        if "ovladac" in path:
            source, found = re.subn(r"^PLAY_HERE ?= ?\w+", "PLAY_HERE={}".format(here), source, flags=re.M)
            assert found == 1
        exec(compile(source, path, "exec"), {"__name__": "__main__", "open": fake_open,
                                                      "print": lambda *a, sep=" ": log["out"].append((now[0], sep.join(map(str, a))))})
    except Stop:
        pass
    finally:
        sys.path.remove(folder)
    return log


def text(s):
    """Text tak, jak ho posílá radio.send."""
    return b"\x01\x00\x01" + s.encode()


def at(rows, t):
    return [v for when, v in rows if when <= t][-1]


bad = 0


def check(name, ok, info=""):
    global bad
    bad += not ok
    print("OK   " if ok else "CHYBA", name, info)


# Ovladač: každý úsek trvá 1 s
o = run("ovladac/main.py", 9000, [
    (0, 1000, "y", -600),                               # vypnuto, náklon se nesmí projevit
    (1000, 1100, "a", 1),
    (1000, 2000, "y", -600),                            # vpřed
    (2000, 3000, "y", 600),                             # vzad
    (3000, 4000, "x", 600),                             # vpravo na místě
    (4000, 5000, "x", -600),                            # vlevo na místě
    (5000, 6000, "y", -2000), (5000, 6000, "b", 1),     # turbo, prudký náklon
    (6000, 7000, "y", -100), (6000, 7000, "x", 100),    # mrtvá zóna
    (7000, 8000, "logo", 1),
    (8000, 9000, "y", -600), (8000, 8100, "a", 1),      # vypnuto
])
want = {500: "WB,0,0,0,0", 1500: "WB,60,0,0,1", 2500: "WB,-60,0,0,1", 3500: "WB,0,50,0,1",
        4500: "WB,0,-50,0,1", 5300: "WB,60,0,0,1", 5500: "WB,100,0,0,1", 6500: "WB,0,0,0,1",
        7500: "WB,0,0,1,1", 8500: "WB,0,0,0,0"}
for t, msg in want.items():
    got = at(o["sent"], t)
    check("ovladač {} ms".format(t), got == text(msg), got)

# Auto se zprávami z ovladače, v 9 s signál zmizí
inbox = sorted(o["sent"] + [(1510, text("ahoj")), (1520, text("WB,x,1,0,1")), (1530, b"\x01\x00\x01\xff\xfe"),
                             (1540, b""), (1550, b"WV"), (1560, b"WV\x01\x05\x09abc")],
               key=lambda r: r[0])
c = run("auto/main.py", 11000, [(500, 600, "a", 1)], inbox)
check("stejná skupina rádia", c["group"] == o["group"], c["group"])


def wheels(log, t):
    """Směr levého a pravého kola; vpřed je na P1 delší a na P2 kratší pulz než 1500 us (77)."""
    a, b = at(log["P1"], t), at(log["P2"], t)
    return ((a > 77) - (0 < a < 77), (0 < b < 77) - (b > 77))


for t, name, w in ((800, "vypnuto stojí", (0, 0)), (1900, "vpřed", (1, 1)), (2900, "vzad", (-1, -1)),
                   (3900, "vpravo", (1, -1)), (4900, "vlevo", (-1, 1)), (5900, "turbo", (1, 1)),
                   (6900, "mrtvá zóna stojí", (0, 0)), (8900, "vypnutí zastaví", (0, 0))):
    check("auto " + name, wheels(c, t) == w, (at(c["P1"], t), at(c["P2"], t)))
check("turbo je rychlejší", at(c["P1"], 5900) > at(c["P1"], 1900))
pulses = [v * 20000 / 1023 for p in ("P1", "P2") for _, v in c[p] if v]
check("pulzy v mezích 1000-2000 us", min(pulses) > 1000 and max(pulses) < 2000,
      (round(min(pulses)), round(max(pulses))))
check("houkačka zapne a vypne", [v for _, v in c["horn"]] == [1, 0], c["horn"])

# Ztráta signálu za jízdy a s houkačkou
s = run("auto/main.py", 3000, [], [(t, text("WB,100,0,1,1")) for t in range(0, 1000, 50)])
stop = [t for t, v in s["P1"] if v == 0][-1]
check("ztráta signálu zastaví do 600 ms", 950 < stop <= 1550 and wheels(s, 2900) == (0, 0),
      "{} ms po poslední zprávě".format(stop - 950))
check("ztráta signálu vypne houkačku", s["horn"][-1][1] == 0)

# Zkouška kol tlačítky bez ovladače
z = run("auto/main.py", 5000, [(1000, 1100, "a", 1), (3000, 3100, "b", 1)])
check("zkouška A = jen levé kolo vpřed", wheels(z, 1500) == (1, 0))
check("zkouška B = jen pravé kolo vpřed", wheels(z, 3500) == (0, 1))
check("po zkoušce stojí", wheels(z, 2500) == (0, 0) and wheels(z, 4900) == (0, 0))

# Rovná jízda na modelu auta
GOOD = "-38.8,7.6,14.1"


def drive(end, *parts):
    """Zprávy ovladače: parts = (od, do, rychlost, zatáčení[, režim])."""
    out = []
    for t in range(0, end, 50):
        now = [p for p in parts if p[0] <= t < p[1]]
        speed, turn, mode = (now[0][2:] + (1,))[:3] if now else (0, 0, 1)
        out.append((t, text("WB,{},{},0,{}".format(speed, turn, mode))))
    return out


def straight(speed, files, seed=1, **kw):
    car = Car(seed=seed, **kw)
    log = run("auto/main.py", 6000, [], drive(6000, (500, 5500, speed, 0)), car, dict(files))
    return car, log, max((abs(h - car.at(500)) for t, h in car.track if 500 < t < 5500))


# Naměřeno za 2 s bez opravy: 30 % 50 stupňů, 60 % 37, 100 % 11, vše doprava
# (při 30 % model uhýbání trochu přehání, oprava to musí zvládnout i tak)
for duties, low, high in (((83, 71), 35, 75), ((89, 64), 27, 47), ((97, 56), 5, 20)):
    raw = Car()
    for t in range(0, 2000, 20):
        raw.step(t, duties)
    check("model bez opravy uhýbá jako auto", low < raw.at(2000) - 40 < high, round(raw.at(2000) - 40))
for speed in (30, 60, 100, -30, -60, -100):
    worst = max(straight(speed, {"kompas.txt": GOOD}, seed)[2] for seed in range(5))
    check("rovně {} % do 10 stupňů".format(speed), worst < 10, round(worst, 1))
for drift in (-1.0, 0.0, 2.0):
    worst = max(straight(60, {"kompas.txt": GOOD}, seed, drift=drift)[2] for seed in range(5))
    check("rovně i s uhýbáním x{}".format(drift), worst < 20, round(worst, 1))
car, log, _ = straight(60, {"kompas.txt": GOOD})
late = [h for t, h in car.track if 3000 < t < 5500]
check("nekmitá", max(late) - min(late) < 8, round(max(late) - min(late), 1))
check("po zastavení stojí", wheels(log, 5990) == (0, 0))

# Bez nastavení nebo s poškozeným souborem jede dál, jen bez kompasu
for name, files in (("bez nastavení", {}), ("poškozený soubor", {"kompas.txt": "x,1"}), ("prázdný soubor", {"kompas.txt": ""})):
    car, log, _ = straight(60, files)
    check("kompas {}: jede".format(name), wheels(log, 2000) == (1, 1))

# Po zatáčce drží nový směr a při zatáčení nepřekáží
car = Car()
log = run("auto/main.py", 8000, [], drive(8000, (500, 2500, 60, 0), (2500, 3500, 60, 25), (3500, 7500, 60, 0)),
          car, {"kompas.txt": GOOD})
check("zatáčka doprava projde", car.at(3500) - car.at(2500) > 30, round(car.at(3500) - car.at(2500)))
check("po zatáčce drží nový směr", abs(car.at(7400) - car.at(4100)) < 10, round(car.at(7400) - car.at(4100), 1))

# Silné rušení opravu jen omezí
car = Car()
car.step = (lambda step: lambda t, d: (step(t, d), setattr(car, "field", (90000, 90000)) if t > 2000 else None))(car.step)
log = run("auto/main.py", 5000, [], drive(5000, (500, 4500, 60, 0)), car, {"kompas.txt": GOOD})
check("silné rušení: jede dál rovně", wheels(log, 4000) == (1, 1) and abs(car.at(4400) - car.at(2000)) < 30,
      round(car.at(4400) - car.at(2000), 1))

# Nastavení kompasu dotykem loga
files = {}
car = Car(disturb=0)
log = run("auto/main.py", 14000, [(500, 700, "logo", 1)], [], car, files)
got = [float(v) for v in files.get("kompas.txt", "0,0,0").split(",")]
check("nastavení kompasu najde střed", abs(got[0] + 38.8) < 1 and abs(got[1] - 7.6) < 1 and abs(got[2] - 14.1) < 1, got)
check("po nastavení stojí", wheels(log, 13900) == (0, 0))
files = {"kompas.txt": GOOD}
log = run("auto/main.py", 9000, [(500, 700, "logo", 1), (4500, 4600, "b", 1)], [], Car(), files)
check("přerušené nastavení nic nezmění", files["kompas.txt"] == GOOD and wheels(log, 5000) == (0, 0)
      and any(i == "NO" for _, i in log["show"]))
stuck = Car()
stuck.step = lambda t, d: setattr(stuck, "field", (-25000 + t % 7 * 100, 9000 + t % 11 * 100))
files = {}
log = run("auto/main.py", 14000, [(500, 700, "logo", 1)], [], stuck, files)
check("auto se neotočí: nic neuloží", not files and any(i == "NO" for _, i in log["show"]))
log = run("auto/main.py", 6000, [(2000, 2500, "logo", 1)], drive(6000, (500, 5500, 60, 0)), Car(), {"kompas.txt": GOOD})
check("logo za jízdy nic nedělá", wheels(log, 4500) == (1, 1))

# Zvuk pro mikrofon: tón 400 Hz s posunem a cvaknutím tlačítka, projde ovladačem i autem


def tone(t):
    return int(5000 + (3000 if 1.2 < t < 1.21 else 300) * math.sin(2 * math.pi * 400 * t))


# Ovladač: krátké a dlouhé B


def modes(events, end=5000):
    """Jak šly za sebou režimy a nejvyšší rychlost v každém z nich."""
    out = []
    log = run("ovladac/main.py", end, events, sound=tone)
    for _, m in log["sent"]:
        if m[:3] == b"\x01\x00\x01":
            _, speed, _, _, mode = m[3:].decode().split(",")
            if not out or out[-1][0] != int(mode):
                out.append([int(mode), 0])
            out[-1][1] = max(out[-1][1], int(speed))
    return out, log


ON, TILT = (500, 600, "a", 1), (0, 9000, "y", -600)
for name, press in (("150 ms", (2000, 2150)), ("20 ms mezi kroky", (2010, 2030)), ("300 ms", (2000, 2300))):
    got = modes([ON, TILT, press + ("b", 1)])[0]
    check("B krátce ({}) = návrat bez turba".format(name), got == [[0, 0], [1, 60], [2, 0]], got)
got = modes([ON, TILT, (2000, 3000, "b", 1)])[0]
check("B dlouze = turbo, žádný návrat", got == [[0, 0], [1, 100]], got)
got = modes([ON, TILT, (2000, 2100, "b", 1), (3000, 3100, "a", 1)])[0]
check("A zastaví návrat", got == [[0, 0], [1, 60], [2, 0], [0, 0]], got)
got = modes([ON, TILT, (2000, 2100, "b", 1), (2500, 2600, "b", 1), (3000, 3900, "b", 1)])[0]
check("B při návratu nic nedělá", got == [[0, 0], [1, 60], [2, 0]], got)
got, log = modes([ON, TILT, (2000, 4000, "b", 1), (3000, 3100, "a", 1)])
check("vypnutí jízdy s drženým B nenahrává ani nevrací", got[-1] == [0, 0] and len(got) == 3
      and not any(m[:2] == b"WV" for _, m in log["sent"]), got)
got, log = modes([ON, (1000, 1100, "a", 1), (2000, 3000, "b", 1)])
check("po vypnutí jízdy B zase nahrává", any(m[:2] == b"WV" for _, m in log["sent"]))

# Ovladač: dvojité A = za světlem

TWICE = (750, 850, "a", 1)
got = modes([ON, TILT, TWICE])[0]
check("dvakrát A = za světlem, jízda se nezapne", got == [[0, 0], [3, 0]], got)
got = modes([ON, TILT, (650, 700, "a", 1)])[0]
check("dvakrát A rychle po sobě", got == [[0, 0], [3, 0]], got)
got = modes([ON, TILT, (1500, 1600, "a", 1)])[0]
check("dvě pomalá A = zapnout a vypnout jízdu", got == [[0, 0], [1, 60], [0, 0]], got)
got = modes([ON, TILT, TWICE, (3000, 3100, "a", 1)])[0]
check("A zastaví jízdu za světlem", got == [[0, 0], [3, 0], [0, 0]], got)
got = modes([ON, TILT, TWICE, (3000, 3100, "a", 1), (3200, 3300, "a", 1)])[0]
check("dvojité A jízdu za světlem jen zastaví", got == [[0, 0], [3, 0], [0, 0]], got)
got, log = modes([ON, TILT, TWICE, (3000, 3900, "b", 1), (4200, 4300, "a", 1)])
check("B při jízdě za světlem = návrat, i když se drží", got == [[0, 0], [3, 0], [2, 0], [0, 0]]
      and not any(m[:2] == b"WV" for _, m in log["sent"]), got)
got = modes([ON, TILT, TWICE, (2000, 2100, "a", 1), (3000, 3100, "a", 1)])[0]
check("po světle jde zase řídit", got == [[0, 0], [3, 0], [0, 0], [1, 60]], got)

# Návrat na modelu auta


def home(*parts, end=None, seed=1, files=None, events=(), lose=None, car=None, stop=None):
    """Projede trasu od 0,5 s a pak se vrací. Vrátí (chyba v m, délka cesty tam, auto, záznam, začátek návratu)."""
    t = 500
    route = [(0, 500, 0, 0, 1)]
    for length, speed, turn in parts:
        route.append((t, t + length, speed, turn, 1))
        t += length
    end = end or 2 * t + 4000
    route.append((t, stop or end, 0, 0, 2))
    if stop:
        route.append((stop, end, 0, 0, 0))
    messages = [r for r in drive(end, *route) if not (lose and lose[0] <= r[0] < lose[1])]
    car = car or Car(seed=seed)
    log = run("auto/main.py", end, events, messages, car, {"kompas.txt": GOOD} if files is None else files)
    return math.hypot(car.x, car.y), car.place(t)[2], car, log, t


ROUTES = (
    ("rovně", ((5000, 60, 0),)),
    ("turbo", ((4000, 100, 0),)),
    ("pomalu", ((5000, 30, 0),)),
    ("zatáčka za jízdy", ((2500, 60, 0), (900, 60, 30), (2500, 60, 0))),
    ("otočka na místě", ((2500, 60, 0), (900, 0, 50), (2500, 60, 0))),
    ("esíčko", ((1500, 60, 0), (1200, 60, 20), (1200, 60, -20), (1500, 60, 0), (900, 0, -50), (2000, 60, 0))),
    ("s couváním", ((3000, 60, 0), (1500, -60, 0), (900, 0, 50), (2000, 60, 0))),
    ("se zastávkou", ((2000, 60, 0), (3000, 0, 0), (2000, 60, 25))),
)
for name, parts in ROUTES:
    runs = [home(*parts, seed=seed) for seed in range(5)]
    worst = max(r[0] / r[1] for r in runs)
    check("návrat {} do 20 % délky".format(name), worst < 0.2,
          "{} % z {} m".format(round(100 * worst), round(runs[0][1], 2)))
    check("návrat {}: v cíli stojí a ukáže fajfku".format(name),
          all(wheels(r[3], 10 ** 6) == (0, 0) and r[3]["show"][-1][1] == "YES" for r in runs))

ROUTE = ROUTES[3][1]
error, length, car, log, t = home(*ROUTE, files={})
check("návrat bez kompasu couvá", wheels(log, t + 300) == (0, 0) and wheels(log, t + 1000) == (-1, -1)
      and abs(car.heading - 40) < 45)
check("návrat bez kompasu taky dojede", error < 0.35 * length and log["show"][-1][1] == "YES", "{} % z {} m".format(round(100 * error / length), round(length, 2)))
error, length, car, log, t = home(*ROUTE)
check("návrat začíná stáním a otočkou", wheels(log, t + 300) == (0, 0) and wheels(log, t + 1000) == (1, -1))
check("návrat jede popředu a míří proti startu", wheels(log, t + 5500) == (1, 1) and abs((car.heading - 40) % 360 - 180) < 25,
      round((car.heading - 40) % 360))
check("návrat ukazuje domeček", at(log["show"], t + 1000) == "HOUSE")
error, length, car, log, t = home(*ROUTE, lose=(t + 2000, t + 5000), end=22000)
check("výpadek signálu návrat zastaví a pak pokračuje", wheels(log, t + 4000) == (0, 0)
      and log["show"][-1][1] == "YES" and error < 0.25 * length, round(error / length, 2))
error, length, car, log, t = home(*ROUTE, stop=t + 2000)
error, length, car, log, t = home(*ROUTE, lose=(t + 1000, t + 12000), end=34000)
check("výpadek při otočce: potom ji dokončí", wheels(log, t + 9000) == (0, 0)
      and log["show"][-1][1] == "YES" and error < 0.25 * length, round(error / length, 2))
rough = [home(*ROUTE, seed=seed, files={"kompas.txt": "-37.8,7.6,14.1"}) for seed in range(5)]
check("návrat s nepřesným kompasem do 30 %", max(r[0] / r[1] for r in rough) < 0.3, round(max(r[0] / r[1] for r in rough), 2))
stuck = Car()
stuck.step = (lambda step: lambda t, d: step(t, d if t < 6500 else (0, 0)))(stuck.step)
error, length, car, log, t = home(*ROUTE, car=stuck, end=24000)
check("když se neotočí, vzdá to a ukáže křížek", log["show"][-1][1] == "NO" and wheels(log, t + 9500) == (0, 0))
error, length, car, log, t = home(*ROUTE, stop=t + 1000)
check("vypnutí otočku zastaví", wheels(log, t + 900) == (1, -1) and wheels(log, t + 1300) == (0, 0) and wheels(log, 10 ** 6) == (0, 0))
error, length, car, log, t = home(*ROUTE, stop=t + 5500)
check("vypnutí návrat zastaví", wheels(log, t + 5800) == (0, 0) and wheels(log, 10 ** 6) == (0, 0) and error > 0.2 * length)
error, length, car, log, t = home((2000, 0, 0))
check("návrat bez jízdy hned skončí", car.length < 0.01 and log["show"][-1][1] == "YES")

# Nový start po vypnutí a zapnutí jízdy, výpadek spojení při jízdě start nemění
for name, gap, mode, base in (("nový start po A", (2500, 3500), 0, 3000), ("výpadek při jízdě start nemění", (2500, 3500), None, 100)):
    messages = [r for r in drive(16000, (500, 2500, 60, 0), (2500, 3500, 0, 0, mode or 0), (3500, 5500, 60, 0), (5500, 16000, 0, 0, 2))
                if mode is not None or not gap[0] <= r[0] < gap[1]]
    car = Car()
    run("auto/main.py", 16000, [], messages, car, {"kompas.txt": GOOD})
    x, y, _ = car.place(base)
    check(name, math.hypot(car.x - x, car.y - y) < 0.15, round(math.hypot(car.x - x, car.y - y), 2))

# Delší jízda, než se vejde do paměti: vrátí se jen o poslední 3 minuty
car = Car()
end = 420000
log = run("auto/main.py", end, [], drive(end, (500, 200500, 0, 50), (200500, end, 0, 0, 2)), car, {})
done = [t for t, i in log["show"] if i == "YES"]
check("dlouhá trasa: vrací se 3 minuty", done and 178000 < done[0] - 200500 < 184000, done and (done[0] - 200500) / 1000)

# Odhad polohy a jeho cesta přes ovladač do počítače
REPORT = "<2sBBIhhhIIbbHHHhhhBBB"
SEEN, SET, STANDS, _, STUCK, LIFTED = (1 << i for i in range(6))


def reports(log):
    """Zprávy auta: (čas, režim, x, y, směr, dopředu, dozadu, příznaky), v metrech a stupních."""
    out = []
    for t, m in log["sent"]:
        if m[:2] == b"WT":
            v = struct.unpack(REPORT, m)
            out.append((t, v[2], v[4] / 1000, v[5] / 1000, v[6] / 10, v[7] / 1000, v[8] / 1000, v[17]))
    return out


def lost(car, log, start=500):
    """Největší chyba odhadu polohy v m a směru ve stupních, model začíná se směrem 40."""
    far = turned = 0
    for t, _, x, y, heading, *_ in reports(log):
        if t > start:
            a = math.radians(car.at(start))
            cx, cy, _ = car.place(t)
            far = max(far, math.hypot(x - cx * math.cos(a) + cy * math.sin(a), y - cx * math.sin(a) - cy * math.cos(a)))
            turned = max(turned, abs((heading - car.at(t) + car.at(start) + 180) % 360 - 180))
    return far, turned


for name, parts in ROUTES:
    parts, end, legs = parts + ((500, 0, 0),), 500, []
    for length, speed, turn in parts:
        legs.append((end, end + length, speed, turn))
        end += length
    worst = [0, 0, 0]
    for seed in range(5):
        car = Car(seed=seed)
        log = run("auto/main.py", end, [], drive(end, (0, 500, 0, 0, 0), *legs), car, {"kompas.txt": GOOD})
        far, turned = lost(car, log)
        worst = [max(worst[0], far / car.length), max(worst[1], turned), car.length]
    check("poloha {}: do 12 % délky a 25 stupňů".format(name), worst[0] < 0.12 and worst[1] < 25,
          "{} % z {} m, {} stupňů".format(round(100 * worst[0]), round(worst[2], 1), round(worst[1])))
sent = reports(log)
gaps = [b[0] - a[0] for a, b in zip(sent, sent[1:])]
check("poloha: pět zpráv za vteřinu", 180 <= min(gaps) and max(gaps) <= 240, (min(gaps), max(gaps)))

car = Car()
log = run("auto/main.py", 6000, [], drive(6000, (500, 5500, 60, 0)), car, {})
last = reports(log)[-1]
check("poloha bez kompasu: jen podle kol", not last[7] & (SEEN | SET) and lost(car, log)[0] < 0.15 * car.length,
      (round(lost(car, log)[0], 2), round(car.length, 2)))
car = Car()
log = run("auto/main.py", 9000, [], drive(9000, (500, 3500, 60, 0), (4500, 7500, -60, 0)), car, {"kompas.txt": GOOD})
last = reports(log)[-1]
half = car.place(4400)[2]
check("dráha dopředu a dozadu zvlášť", abs(last[5] - half) < 0.05 and abs(last[6] - car.length + half) < 0.05,
      (last[5], last[6], round(half, 2)))
car = Car()
log = run("auto/main.py", 9000, [], drive(9000, (500, 3000, 60, 20), (3000, 4000, 0, 0, 0), (4000, 9000, 0, 0)), car, {"kompas.txt": GOOD})
check("zapnutí jízdy polohu vynuluje", reports(log)[-1][2:7] == (0, 0, reports(log)[-1][4], 0, 0) and abs(reports(log)[-1][4]) < 5,
      reports(log)[-1])
log = run("auto/main.py", 3000, [], drive(1000, (0, 1000, 60, 0)), Car(), {"kompas.txt": GOOD})
check("bez ovladače auto nevysílá", reports(log) and reports(log)[-1][0] < 1700, reports(log)[-1][0])
car = Car()
log = run("auto/main.py", 9000, [(3000, 3040, "accel", (2500, 0, -1000)), (5000, 6000, "accel", (0, 0, -1000)),
                                 (7000, 9000, "accel", (800, 0, -600))],
          drive(9000, (1000, 6500, 60, 0)), car, {"kompas.txt": GOOD})
seen = lambda flag: [t for t, *_, f in reports(log) if f & flag]
check("příznak stojí", all(t < 1300 or 5000 <= t < 6300 or t > 6500 for t in seen(STANDS)) and any(t < 900 for t in seen(STANDS)))
hits = [t for t, m in log["sent"] if m[:2] == b"WT" and struct.unpack(REPORT, m)[13] > 1700]     # práh z dashboardu
check("náraz je vidět na špičce", len(hits) in (1, 2) and 3000 <= hits[0] < 3300, hits)
check("příznak zadrhnutí", seen(STUCK) and 5100 < seen(STUCK)[0] and seen(STUCK)[-1] < 6300, seen(STUCK))
check("příznak zvednuté", seen(LIFTED) and seen(LIFTED)[0] >= 7000 and len(seen(LIFTED)) >= 8, seen(LIFTED)[:1])

got = run("ovladac/main.py", 9000, [], [(5, b"\x01\x00\x01ahoj"), (6, b"WT\x01")] + log["sent"])
lines = [v for _, v in got["out"]]
wt = [v.split(",") for v in lines if v[:3] == "WT,"]
check("ovladač předá každou zprávu", len(wt) == len(reports(log)) and all(len(v) == 21 for v in wt), (len(wt), wt[-1]))
check("ovladač předá správná čísla", all((int(v[5]) / 1000, int(v[6]) / 1000, int(v[18])) == (q[2], q[3], q[7])
                                        for v, q in zip(wt, reports(log))))
check("ovladač se hlásí každou vteřinu", 7 <= lines.count("WO,0") <= 9, lines.count("WO,0"))
if "--zaznam" in sys.argv:          # ukázková data pro dashboard
    print("\n".join(",".join(v) for v in wt))

# Vysílačka


def like_tone(data):
    """Je v přehraných vzorcích hlasitý tón 400 Hz bez přerušení? Vrátí shodu 0 až 1."""
    a = [v - 256 for v in data]
    s = sum(v * math.sin(2 * math.pi * 400 * i / 31250) for i, v in enumerate(a))
    c = sum(v * math.cos(2 * math.pi * 400 * i / 31250) for i, v in enumerate(a))
    return math.sqrt((s * s + c * c) * 2 / len(a) / (sum(v * v for v in a) or 1))


def strong(data):
    """Průměrná hlasitost 0 až 128."""
    return math.sqrt(sum((v - 128) ** 2 for v in data) / len(data))


def voice_of(log):
    return [(t, m) for t, m in log["sent"] if m[:2] == b"WV"]


v = run("ovladac/main.py", 6000, [(1000, 2500, "b", 1)], sound=tone)
packets = voice_of(v)
count = packets[0][1][3]
check("řeč: délka nahrávky", 45 <= count <= 52, "{} bloků, {} ms".format(count, round(count * 28.7)))
check("řeč: všechno dvakrát", [m[4] for _, m in packets] == list(range(count)) * 2)
check("řeč: paket se vejde do rádia", all(len(m) == 229 for _, m in packets))
gaps = [b - a for a, b in zip(v["mic"].taken, v["mic"].taken[1:])]
check("řeč: nahrávka bez mezer", max(gaps) < 0.00013)
check("řeč: mikrofon vypnutý", v["mic"].regs[0x5000050C] == 1 << 20 and v["mic"].regs[ADC + 0x500] == 0)
check("řeč: potom zase řídí", v["sent"][-1][1] == text("WB,0,0,0,0"))
heard = run("auto/main.py", 6000, [], v["sent"])
check("řeč: auto přehraje jednou", len(heard["voice"]) == 1, [t for t, _ in heard["voice"]])
played = heard["voice"][0][1]
whole = played[:count * 896]
check("řeč: přehraje celou a skončí", 0 <= len(played) - count * 896 < 2500 and set(played[count * 896 + 40:]) == {256},
      len(played) - count * 896)
check("řeč: zvuk sedí", like_tone(whole) > 0.88, round(like_tone(whole), 3))
check("řeč: hlasitost", min(whole) == 0 and max(whole) == 512 and strong([v // 2 for v in whole]) > 90, round(strong([v // 2 for v in whole])))
check("řeč: auto stojí", not any(d for p in ("P1", "P2") for _, d in heard[p]))

long = run("ovladac/main.py", 9000, [(1000, 7000, "b", 1)], sound=tone)
check("řeč: nejvýš 3 s a jen jednou", len(voice_of(long)) == 2 * 103, len(voice_of(long)) // 2)
small = run("ovladac/main.py", 9000, [(1000, 7000, "b", 1)], sound=tone, memory=30000)
check("řeč: málo paměti ji zkrátí", 40 < len(voice_of(small)) // 2 < 50, len(voice_of(small)) // 2)
check("řeč: ťuknutí nic nepošle", not voice_of(run("ovladac/main.py", 3000, [(1000, 1100, "b", 1)], sound=tone)))
silent = voice_of(run("ovladac/main.py", 4000, [(1000, 2000, "b", 1)], sound=lambda t: 5000 + int(t * 7813) * 5 % 7))
check("řeč: ticho se moc nezesílí", max(strong(m[5:]) for _, m in silent) < 25, round(max(strong(m[5:]) for _, m in silent)))
noise = random.Random(2)
pause = voice_of(run("ovladac/main.py", 5000, [(1000, 3000, "b", 1)],
                     sound=lambda t: int(6300 + noise.gauss(0, 7) + (t % 1 < 0.5) * 300 * math.sin(2 * math.pi * 400 * t))))
power = sorted(strong(m[5:]) for _, m in pause)
check("řeč: šum v pauzách ztlumí", power[len(power) // 5] * 8 < power[-len(power) // 4], (round(power[len(power) // 5]), round(power[-len(power) // 4])))
turbo = run("ovladac/main.py", 4000, [(500, 600, "a", 1), (1000, 2000, "b", 1)], sound=tone)
check("řeč: za jízdy je B turbo", not voice_of(turbo))

# Přehrání přímo na ovladači
own = run("ovladac/main.py", 9000, [(1000, 2500, "b", 1), (5000, 6500, "b", 1)], sound=tone, here=True)
check("řeč na ovladači: nic neposílá", not voice_of(own))
check("řeč na ovladači: každá nahrávka jednou", len(own["voice"]) == 2, [t for t, _ in own["voice"]])
first, second = [data for _, data in own["voice"]]
check("řeč na ovladači: stejný zvuk jako v autě", first[:count * 896] == whole)
check("řeč na ovladači: přehraje celou a skončí", 0 <= len(first) - count * 896 < 1300 and set(first[count * 896 + 40:]) == {256},
      len(first) - count * 896)
check("řeč na ovladači: druhá zní také", abs(len(second) - len(first)) < 1000 and like_tone(second[:(count - 1) * 896]) > 0.88,
      (len(second) - len(first), round(like_tone(second[:(count - 1) * 896]), 3)))      # začíná jindy, může mít o blok míň
check("řeč na ovladači: potom zase řídí", own["sent"][-1][1] == text("WB,0,0,0,0"))

# Ztracené pakety
rnd = random.Random(1)
lossy = run("auto/main.py", 6000, [], [r for r in v["sent"] if rnd.random() > 0.2])
check("řeč: ztráta 20 % paketů", len(lossy["voice"]) == 1 and 0 <= len(lossy["voice"][0][1]) - count * 896 < 2500)
gone = run("auto/main.py", 6000, [], [r for r in v["sent"] if r[1][:2] != b"WV" or r[1][4] % 3 == 0])
check("řeč: skoro všechno ztraceno, nehraje", not gone["voice"])
twice = run("auto/main.py", 9000, [], sorted(v["sent"] + [(t + 3000, m) for t, m in packets], key=lambda r: r[0]))
check("řeč: stejné číslo později hraje znovu", len(twice["voice"]) == 2)
last = packets[-1][0]
go = run("auto/main.py", 8000, [], packets + [(t, text("WB,60,0,{},1".format(int(t > last + 500)))) for t in range(last + 50, last + 2000, 50)])
check("řeč: hned potom jde jet", wheels(go, last + 700) == (1, 1))
check("řeč: houkačka ji přeruší", len(go["voice"]) == 1 and len(go["voice"][0][1]) < 1100 * 31.25 and go["horn"][0][1] == 1)

print("DONE" if not bad else "CHYB: {}".format(bad))
sys.exit(bad > 0)
