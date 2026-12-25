# Wheel:bit - program pro AUTO (micro:bit V2, MicroPython)
#
# Auto poslouchá ovladač (druhý micro:bit s programem ovladac/main.py).
# Když ovladač půl vteřiny mlčí, auto samo zastaví.
#
# Při jízdě rovně drží směr podle kompasu.
#
# Při jízdě si pamatuje trasu. Na povel návrat se otočí o 180 stupňů a dojede
# po ní zpátky tam, kde se na ovladači zapnula jízda. Bez kompasu trasu couvá.
#
# Umí jet za světlem, potřebuje k tomu fotorezistor. To dělají soubory
# hledani.py a rozhled.py.
#
# Přehraje řeč nahranou na ovladači, i za jízdy. To dělá soubor vysilacka.py.
# Do micro:bitu patří všechny čtyři, najednou by se nevešly do paměti.
#
# Pětkrát za vteřinu pošle ovladači odhad své polohy a údaje z čidel. Ovladač
# je předá počítači, kde je ukáže dashboard/server.py.
#
# Zkouška kol bez ovladače:  A = levé kolo dopředu,  B = pravé kolo dopředu
# Nastavení kompasu, když auto stojí:  dotyk LOGA (auto se točí na místě)

from microbit import *
from array import array
import gc
import math
import music
import radio
import struct
import sys

from vysilacka import VOICE_PACKET, player, voice

GROUP = 24          # skupina rádia, musí být stejná jako v ovladači

# Kola. Když zkouška tlačítky A / B nesedí, uprav tyto řádky (viz README).
LEFT_PIN = pin1     # konektor levého serva
RIGHT_PIN = pin2    # konektor pravého serva
LEFT_DIR = 1        # 1 nebo -1 = opačný směr otáčení
RIGHT_DIR = -1      # pravé servo je namontované zrcadlově, proto -1

# Rovná jízda. Základní oprava zatáčení v %: záporná = stáčet doleva.
# Hodnoty vyšly z měření, auto samo uhýbalo při jízdě dopředu doprava.
TRIM_FORWARD = -8
TRIM_BACK = -1
KP = 0.9            # síla opravy: % zatáčení na 1 stupeň odchylky
KI = 0.4            # jak rychle se auto učí stálou opravu
FIX_MAX = 25        # největší oprava v %, aby rušení auto nestočilo
GIVE_UP = 45        # větší odchylku (stupně) už neopravuje, vezme nový směr
SETTLE = 300        # ms po zatáčení, než si zapamatuje nový směr
COMPASS_FILE = "kompas.txt"

# Návrat po stejné trase
RETURN_LENGTH = 100 # % délky trasy. Přejede start: zmenšit, nedojede: zvětšit
FORWARD_LOSS = 8    # o kolik % je auto dopředu slabší než dozadu (jen pro couvání bez kompasu)
ROUTE_STEP = 100    # ms jízdy v jednom záznamu
ROUTE_MAX = 1800    # nejvíc záznamů, 1800 = 3 minuty jízdy, starší se přepisují
RETURN_WAIT = 500   # ms stání, než se auto začne vracet
SPIN_TIME = 8000    # ms, dokdy se musí otočit, jinak návrat vzdá
SPIN_NEAR = 12      # stupně, s jakou přesností se otáčí
RETURN_SHIFT = 4    # o kolik záznamů se kompas a kola opožďují
OFF, DRIVE, BACK, LIGHT = 0, 1, 2, 3    # režim z ovladače: vypnuto, jízda, návrat, za světlem

# Odhad polohy. Ujetou dráhu nic neměří, počítá se z rychlosti kol.
SCALE_FORWARD = 100 # % dráhy dopředu, správné číslo spočítá dashboard po změření
SCALE_BACK = 100    # % dráhy dozadu
WHEEL_GAP = 0.11    # m mezi koly
LAG = 80            # ms, o kolik se kola opožďují za povelem
WEAK_RIGHT = 70     # o tolik mikrosekund pulzu je pravé kolo dopředu slabší
TRUST = 0.25        # jakou část rozdílu mezi koly a kompasem srovná každých 100 ms
REPORT_STEP = 200   # ms mezi zprávami o poloze
# Prahy akcelerometru v tisícinách g. Náraz podle špičky pozná až dashboard.
STILL = 60          # menší svislé chvění = auto stojí
LIFTED = 700        # o tolik se změnil náklon od startu = auto někdo zvedl (za jízdy kolísá do 570)
REPORT = "<2sBBIhhhIIbbHHHhhhBBB"   # stejné pořadí je v ovladac/main.py a dashboard/server.py

CENTER_US = 1500    # délka pulzu, při které kontinuální servo stojí
RANGE_US = 400      # o kolik se pulz změní při plné rychlosti
TIMEOUT = 500       # ms bez signálu, než auto zastaví
STOP = (0, 0, False, OFF)
RAMP = 15           # o kolik % se smí rychlost změnit za jeden krok (20 ms)

class Wheel:
    """Kolo na kontinuálním servu, rychlost -100 (vzad) až 100 (vpřed)."""

    def __init__(self, pin, direction):
        self.pin = pin
        self.direction = direction
        self.speed = 0
        self.duty = 0
        pin.write_analog(0)
        pin.set_analog_period(20)

    def set(self, speed):
        self.speed = speed
        if speed == 0:
            duty = 0        # bez pulzů servo stojí, i když není seřízené
        else:
            us = CENTER_US + self.direction * speed * RANGE_US // 100
            duty = round(us * 1023 / 20000)
        if duty != self.duty:
            self.duty = duty
            self.pin.write_analog(duty)

    def ramp(self, target):
        """Přiblíží rychlost k cíli, ať auto necuká."""
        self.set(self.speed + limit(target - self.speed, RAMP))

    def power(self):
        """Odhad ustálené rychlosti kola ve stupních otočení auta za vteřinu."""
        if self.duty == 0:
            return 0
        pulse = (self.duty * 20000 / 1023 - CENTER_US) * self.direction
        if self is right and pulse > 0:
            pulse -= WEAK_RIGHT
        return 140 - 280 / (math.exp(pulse / 140) + 1)


class Hold:
    """Drží směr podle kompasu, když má auto jet rovně."""

    def __init__(self):
        self.center = load_compass()    # None = kompas není nastavený
        self.trim = [TRIM_FORWARD, TRIM_BACK]
        self.target = None              # směr, který se má držet
        self.fix = 0
        self.next = 0                   # čas dalšího měření
        self.strength = 0               # síla pole v mikroteslách

    def heading(self):
        """Směr ve stupních, roste při otáčení doprava. None = silné rušení."""
        cx, cy, radius = self.center
        x = compass.get_x() / 1000 - cx
        y = compass.get_y() / 1000 - cy
        self.strength = math.sqrt(x * x + y * y)
        if not 0.5 < self.strength / radius < 1.6:
            return None
        return -math.degrees(math.atan2(y, x))

    def steer(self, speed, turn):
        """Oprava zatáčení v % pro daný povel."""
        now = running_time()
        if speed == 0 or turn != 0:
            self.target = None
            self.fix = 0
            self.next = now + SETTLE if turn != 0 else now
            if speed == 0:
                return 0
        side = 0 if speed > 0 else 1
        if turn == 0 and self.center and now >= self.next:
            self.next = now + 100
            self.measure(side)
        return round(limit(self.trim[side] + self.fix, FIX_MAX))

    def measure(self, side):
        heading = self.heading()
        if heading is None:
            self.fix = 0
            return
        if self.target is None:
            self.target = heading
        error = diff(heading, self.target)
        if abs(error) > GIVE_UP:
            self.target = heading
            error = 0
        self.fix = -KP * error
        if abs(error) < 15:
            self.trim[side] = limit(self.trim[side] - KI * error / 10, 15)


class Route:
    """Pamatuje si trasu od zapnutí jízdy a umí se po ní vrátit."""

    def __init__(self):
        self.moves = array("b", bytes(2 * ROUTE_MAX))       # rychlost, zatáčení
        gc.collect()
        self.headings = array("b", bytes(ROUTE_MAX))        # směr na konci záznamu po 2 stupních, 127 = neví
        self.clear()

    def clear(self):
        self.pos = 0            # kam přijde další záznam, paměť je dokola
        self.count = 0
        self.last = (0, 0)      # povel, který právě platí
        self.time = running_time()
        self.speed = self.turn = self.length = 0
        self.limit = 0

    def record(self, speed, turn):
        """Volá se v každém kroku jízdy, průměr za ROUTE_STEP zapíše."""
        now = running_time()
        passed = now - self.time
        self.time = now
        self.speed += self.last[0] * passed
        self.turn += self.last[1] * passed
        self.length += passed
        self.last = (speed, turn)
        while self.length >= ROUTE_STEP:
            speed = round(self.speed / self.length)
            turn = round(self.turn / self.length)
            self.speed -= speed * ROUTE_STEP
            self.turn -= turn * ROUTE_STEP
            self.length -= ROUTE_STEP
            if speed or turn:
                self.add(speed, turn)
            else:
                self.speed = self.turn = self.length = 0

    def add(self, speed, turn):
        heading = compass_heading()
        self.moves[2 * self.pos] = limit(speed, 100)
        self.moves[2 * self.pos + 1] = limit(turn, 100)
        self.headings[self.pos] = 127 if heading is None else round(heading / 2)
        self.pos = (self.pos + 1) % ROUTE_MAX
        self.count = min(self.count + 1, ROUTE_MAX)

    def begin(self, turned=False):
        """Připraví návrat. turned = auto se od konce trasy otočilo jinam."""
        self.record(0, 0)
        self.turned = turned
        self.total = self.count
        self.wait = running_time() + RETURN_WAIT
        self.rest = 0           # kolik ms zbývá z právě přehrávaného záznamu
        self.move = (0, 0, 0)
        self.flip = None        # 180 = vrací se popředu, 0 = couvá, None = ještě neví
        self.goal = None        # směr, na který se právě otáčí na místě
        self.failed = False

    def back(self):
        """Povel pro návrat (rychlost, zatáčení, oprava), nebo None na konci."""
        now = running_time()
        passed = now - self.time
        self.time = now
        if now < self.wait:
            return self.move
        if self.flip is None:
            heading = compass_heading()
            self.flip = 0 if heading is None else 180
            if self.flip and self.count:
                last = self.headings[(self.pos - 1) % ROUTE_MAX]
                if self.turned and last != 127:
                    heading = 2 * last
                self.turn_to(heading + 180)
        if passed < 200:
            self.rest -= passed
        else:                   # po výpadku spojení pokračuje, kde přestalo
            self.limit += passed
        if self.goal is not None and not self.spin(now):
            return None if self.failed else self.move
        while self.rest <= 0:
            if not self.count:
                return None
            self.take()
            if self.goal is not None:
                return self.move
        return self.move

    def take(self):
        """Vezme z konce trasy další záznam a připraví z něj povel."""
        speed, turn = self.pop()
        if self.flip:
            if abs(speed) <= 5:         # otáčení na místě řídí kompas, ne čas
                while self.count and abs(self.moves[2 * ((self.pos - 1) % ROUTE_MAX)]) <= 5:
                    self.pop()
                heading = self.headings[(self.pos - 1) % ROUTE_MAX]
                if self.count and heading != 127:
                    self.turn_to(2 * heading + 180)
                return
            self.rest += ROUTE_STEP * RETURN_LENGTH // 100
        elif speed > 0:                 # couvat stejně rychle, jako auto jelo dopředu
            speed = -max(speed - FORWARD_LOSS, 0)
            self.rest += ROUTE_STEP * RETURN_LENGTH // 100
        elif speed < 0:
            speed = min(FORWARD_LOSS - speed, 100)
            self.rest += ROUTE_STEP * 100 // RETURN_LENGTH
        else:
            self.rest += ROUTE_STEP
        self.move = (speed, -turn, self.fix(speed))

    def pop(self):
        self.count -= 1
        self.pos = (self.pos - 1) % ROUTE_MAX
        return self.moves[2 * self.pos], self.moves[2 * self.pos + 1]

    def fix(self, speed):
        """Oprava zatáčení, aby auto mířilo podél trasy."""
        fix = 0 if speed == 0 else hold.trim[0 if speed > 0 else 1]
        ahead = min(RETURN_SHIFT, self.total - self.count - 1)
        wanted = self.headings[(self.pos + ahead) % ROUTE_MAX]
        heading = compass_heading()
        if heading is not None and wanted != 127:
            fix -= KP * diff(heading, 2 * wanted + self.flip)
        return round(limit(fix, FIX_MAX))

    def turn_to(self, goal):
        self.goal = goal
        self.limit = running_time() + SPIN_TIME
        self.next = 0
        self.hits = 0
        self.move = (0, 0, 0)

    def spin(self, now):
        """Otáčí se na místě podle kompasu. True = už míří správně."""
        if now > self.limit:
            self.failed = True
        elif now >= self.next:
            self.next = now + 100
            heading = compass_heading()
            if heading is not None:
                error = diff(self.goal, heading)
                if abs(error) > 150:    # kolem 180 stupňů vždy doprava, ať neváhá
                    error = abs(error)
                power = 0
                if abs(error) > SPIN_NEAR:
                    self.hits = 0
                    power = 40 if abs(error) > 90 else 28 if abs(error) > 40 else 20
                else:
                    self.hits += 1
                self.move = (0, power if error > 0 else -power, 0)
                if self.hits > 3:       # už se nehýbe a směr sedí
                    self.goal = None
                    self.rest = 0
                    return True
        return False


class Pose:
    """Odhaduje polohu auta od startu a posílá ji ovladači.

    Start je bod 0, 0. Osa y míří tam, kam auto mířilo na startu, osa x doprava.
    """

    def __init__(self):
        self.time = running_time()
        self.next = self.report = self.time     # kdy znovu kompas a kdy zpráva
        self.wheels = [0, 0]
        self.heading = 0            # směr podle kompasu a kol
        self.known = False          # srovnal se už směr aspoň jednou podle kompasu?
        self.seen = False           # platí poslední měření kompasu?
        self.number = 0
        self.average = accelerometer.get_values()
        self.clear()
        self.reset()

    def reset(self):
        """Tady je nový start."""
        self.base = self.heading
        self.x = self.y = 0
        self.length = [0, 0]        # ujeto dopředu a dozadu v metrech
        self.level = self.average   # náklon na startu

    def clear(self):
        self.low = [9999] * 3
        self.high = [-9999] * 3
        self.total = [0] * 3
        self.count = 0

    def update(self):
        """Volá se v každém kroku programu."""
        now = running_time()
        passed = min(now - self.time, 100)
        self.time = now
        part = passed / (passed + LAG)
        self.wheels[0] += (left.power() - self.wheels[0]) * part
        self.wheels[1] += (right.power() - self.wheels[1]) * part
        a, b = self.wheels
        self.heading += (a - b) * passed / 1000
        if now >= self.next:
            self.next = now + 100
            self.look()
        go = math.radians(a + b) / 2 * WHEEL_GAP * passed / 1000
        go *= (SCALE_FORWARD if go > 0 else SCALE_BACK) / 100
        self.length[go < 0] += abs(go)
        angle = math.radians(self.heading - self.base)
        self.x += go * math.sin(angle)
        self.y += go * math.cos(angle)
        values = accelerometer.get_values()
        for i in range(3):
            self.low[i] = min(self.low[i], values[i])
            self.high[i] = max(self.high[i], values[i])
            self.total[i] += values[i]
        self.count += 1
        if now >= self.report:
            self.report = now + REPORT_STEP
            self.send()

    def look(self):
        """Srovná směr podle kompasu."""
        heading = compass_heading()
        self.seen = heading is not None
        if self.seen:
            error = diff(heading, self.heading)
            if not self.known or abs(error) > 60:   # auto se zapnulo, nebo ho někdo otočil rukou
                self.known = True
                self.heading = heading
            else:
                self.heading += TRUST * error

    def send(self):
        """Vyhodnotí akcelerometr a pošle zprávu, když ovladač poslouchá."""
        shake = self.high[2] - self.low[2]
        peak = max(self.high[0] - self.low[0], self.high[1] - self.low[1])
        self.average = [v // self.count for v in self.total]
        tilt = max([abs(v - w) for v, w in zip(self.average, self.level)])
        self.clear()
        still = shake < STILL
        flags = (self.seen + 2 * bool(hold.center) + 4 * still +
                 16 * (still and abs(self.wheels[0]) + abs(self.wheels[1]) > 60) + 32 * (tilt > LIFTED))
        if last_time is None or voice.parts is not None:    # při příjmu řeči neruší
            return
        self.number = (self.number + 1) % 256
        radio.send_bytes(struct.pack(
            REPORT, b"WT", self.number, mode, self.time,
            round(limit(self.x, 32) * 1000), round(limit(self.y, 32) * 1000),
            round(diff(self.heading, self.base) * 10),
            round(self.length[0] * 1000), round(self.length[1] * 1000), left.speed, right.speed,
            round(hold.strength * 10), shake, peak, self.average[0], self.average[1], self.average[2],
            flags, SCALE_FORWARD, SCALE_BACK))


def limit(value, top):
    return max(-top, min(top, value))


def diff(a, b):
    """Rozdíl úhlů ve stupních, -180 až 180."""
    return (a - b + 180) % 360 - 180


def compass_heading():
    return hold.heading() if hold.center else None


def load_compass():
    try:
        with open(COMPASS_FILE) as f:
            cx, cy, radius = [float(v) for v in f.read().split(",")]
        return (cx, cy, radius) if radius > 0 else None
    except (OSError, ValueError):
        return None


def circle(points):
    """Proloží body kružnicí, vrátí (střed x, střed y, poloměr), nebo None."""
    n = len(points)
    mx = sum([p[0] for p in points]) / n
    my = sum([p[1] for p in points]) / n
    uu = uv = vv = ru = rv = 0
    for x, y in points:
        u = x - mx
        v = y - my
        uu += u * u
        uv += u * v
        vv += v * v
        ru += u * (u * u + v * v) / 2
        rv += v * (u * u + v * v) / 2
    det = uu * vv - uv * uv
    if det < 1:
        return None
    a = (ru * vv - rv * uv) / det
    b = (rv * uu - ru * uv) / det
    return mx + a, my + b, math.sqrt(a * a + b * b + (uu + vv) / n)


def good_circle(points, found):
    """Otočilo se auto aspoň jednou dokola a sedí body na kružnici?"""
    if found is None or not 5 < found[2] < 80:
        return False
    cx, cy, radius = found
    total = 0
    last = None
    for x, y in points:
        x -= cx
        y -= cy
        if abs(math.sqrt(x * x + y * y) - radius) > radius * 0.4:
            return False
        angle = math.degrees(math.atan2(y, x))
        if last is not None:
            total += diff(angle, last)
        last = angle
    return abs(total) > 360


def pressed():
    a = button_a.was_pressed()
    b = button_b.was_pressed()
    return a or b


def set_compass():
    """Otočí auto na místě a zapamatuje si, jak kompas v autě ukazuje."""
    for number in "321":
        display.show(number)
        sleep(700)
    pressed()
    display.show(Image.ALL_CLOCKS, delay=100, loop=True, wait=False)
    points = []
    left.set(30)
    right.set(-30)
    start = running_time()
    while running_time() - start < 8000 and not pressed():
        sleep(100)
        if running_time() - start > 500:
            points.append((compass.get_x() / 1000, compass.get_y() / 1000))
    left.set(0)
    right.set(0)
    found = circle(points) if len(points) > 50 else None
    if good_circle(points, found):
        with open(COMPASS_FILE, "w") as f:
            f.write("{},{},{}".format(*found))
        hold.center = found
        display.show(Image.YES)
    else:
        display.show(Image.NO)      # platí předchozí nastavení
    sleep(1500)


def receive():
    """Vrátí nejnovější platný povel (rychlost, zatáčení, houkačka, režim), nebo None."""
    last = None
    while True:
        try:
            size = radio.receive_bytes_into(packet)
            if size is None:
                return last
            if size == VOICE_PACKET and packet[0] == 87 and packet[1] == 86:    # "WV"
                voice.add(packet)
                last = STOP         # ovladač při posílání řeči neřídí
            elif packet[:3] == b"\x01\x00\x01":       # takhle začíná text z radio.send
                head, speed, turn, horn, state = str(packet[3:size], "utf-8").split(",")
                if head == "WB":
                    last = (limit(int(speed), 100), limit(int(turn), 100), horn == "1", int(state))
        except ValueError:
            pass            # cizí nebo poškozená zpráva
        except MemoryError:
            voice.parts = None      # řeč se nevešla do paměti, jízda je důležitější


def face(speed, turn):
    if speed == 0 and turn == 0:
        return Image.HAPPY
    if abs(turn) > abs(speed):
        return Image.ARROW_E if turn > 0 else Image.ARROW_W
    return Image.ARROW_N if speed > 0 else Image.ARROW_S


def move(speed, turn, fix):
    """Pošle povel kolům a vrátí skutečnou rychlost."""
    if turn == 0 and abs(speed) + abs(fix) > 100:     # turbo: místo na opravu
        speed = limit(speed, 100 - abs(fix))
    left.ramp(limit(speed + turn + fix, 100))
    right.ramp(limit(speed - turn - fix, 100))
    return speed


def test_wheel(wheel, letter):
    display.show(letter)
    wheel.set(50)
    sleep(1000)
    wheel.set(0)


def new_start():
    """Tady je nový start, sem se auto bude vracet."""
    route.clear()
    pose.reset()


def load_light():
    """Načte jízdu za světlem. None = v micro:bitu chybí soubory nebo nestačí paměť."""
    gc.collect()
    try:
        import rozhled          # každý zvlášť, ať se oba nepřekládají najednou
        gc.collect()
        from hledani import Light
        return Light(route, hold, circle, new_start)
    except (ImportError, MemoryError):
        return None


left = Wheel(LEFT_PIN, LEFT_DIR)
right = Wheel(RIGHT_PIN, RIGHT_DIR)
gc.collect()                # velký kus paměti, dokud je volná vcelku
route = Route()
hold = Hold()
pose = Pose()

packet = bytearray(251)     # sem rádio ukládá každou zprávu

radio.config(group=GROUP, length=251, queue=10, power=7)
radio.on()

last_time = None        # kdy přišel poslední povel (None = bez spojení)
command = STOP
mode = OFF              # poslední režim z ovladače, výpadek spojení ho nemění
light = None            # jízda za světlem, když je zapnutá
horn_on = False
shown = None

while True:
    new = receive()
    if new is not None:
        command = new
        last_time = running_time()
        if new[3] != mode:
            mode = new[3]
            if mode == DRIVE:
                new_start()
            elif mode == BACK:
                route.begin(light is not None)
            light = None
            for name in ("hledani", "rozhled"):     # uvolní paměť pro řeč
                sys.modules.pop(name, None)
            if mode == LIGHT:
                new_start()
                left.set(0)
                right.set(0)
                player.stop()       # načítání chvíli trvá
                voice.parts = None
                light = load_light()
    elif last_time is not None and running_time() - last_time > TIMEOUT:
        last_time = None
    voice.update()
    player.update()

    if last_time is None:
        command = STOP
        left.set(0)
        right.set(0)
        hold.steer(0, 0)
        if mode in (DRIVE, LIGHT):
            route.record(0, 0)
        picture = Image.ASLEEP
        if button_a.was_pressed():
            test_wheel(left, "L")
            shown = None
        if button_b.was_pressed():
            test_wheel(right, "P")
            shown = None
    else:
        speed, turn = command[:2]
        fix = hold.steer(speed, turn)
        if mode == BACK:
            step = route.back()
            move(*(step or (0, 0, 0)))
            picture = Image.HOUSE if step else Image.NO if route.failed else Image.YES
        elif mode == LIGHT:
            move(*(light.step() if light else (0, 0, 0)))
            picture = light.picture if light else Image.NO
        else:
            speed = move(speed, turn, fix)
            if mode == DRIVE:
                route.record(speed, turn)
            picture = face(speed, turn)
        button_a.was_pressed()      # za jízdy se stisky zahodí
        button_b.was_pressed()

    pose.update()

    if command == STOP and left.speed == right.speed == 0 and pin_logo.is_touched():
        set_compass()
        shown = None

    if command[2] != horn_on:
        horn_on = command[2]
        if horn_on:
            player.stop()       # houkačka má přednost před řečí
            music.pitch(440, -1, pin=None, wait=False)
        else:
            music.stop(None)

    if picture is not shown:
        shown = picture
        display.show(picture)
    if light is None or last_time is None:
        sleep(20)           # při jízdě za světlem čeká už měření světla
