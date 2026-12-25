# Wheel:bit - jízda za světlem v AUTĚ (micro:bit V2, MicroPython)
#
# Část programu auto/main.py, do micro:bitu patří vedle něj i s rozhled.py. Do paměti
# se načte, až když ji ovladač zapne, a po skončení se zase uvolní. Soubory jsou dva,
# protože překlad jednoho velkého by potřeboval víc paměti, než auto má.
#
# Auto se otočí jednou doprava a jednou doleva a zapamatuje si světlo ve 24
# směrech. Pak jede k nejsvětlejšímu, mírně kývá do stran a směr opravuje podle
# toho, na které straně je světla víc. Těsně u světla zastaví a počká.
# Bez kompasu jede oblouky. Zapojení fotorezistoru je v README.

from microbit import *
from rozhled import CONTRAST, Scan, diff, limit

# Světlo, všechno na stupnici 0 až 1023
LIGHT_PIN = pin0
LIGHT_DIR = 1       # 1 = víc světla je větší číslo, -1 = obráceně
NEAR = 930          # od tolika světla je auto u cíle a zastaví

SPEED = 50          # rychlost jízdy v %
SPIN = 30           # rychlost otáčení při rozhlížení v %
SWING = 10          # o kolik stupňů auto při jízdě kývá na každou stranu
SWING_TIME = 800    # ms jízdy na jednu stranu
LOST_TIME = 1500    # ms málo světla, než se znovu rozhlédne
KP = 0.9            # síla opravy: % zatáčení na 1 stupeň odchylky
KI = 0.4            # jak rychle se auto učí stálou opravu
FIX_MAX = 25        # největší oprava v %

# Jen pro jízdu bez kompasu
TURN = 18           # jak prudký je oblouk v %
DROP = 4            # o kolik % rozdílu má světla ubýt, než auto přehodí oblouk
SCAN_TIME = 4500    # ms, za tolik se auto určitě otočí dokola

SCAN, AIM, FOLLOW, ARRIVED, DARK = range(5)


class Light:
    """Hledá světlo a jede za ním. Každé zapnutí režimu má nový objekt."""

    def __init__(self, route, hold, circle, new_start):
        self.route = route
        self.hold = hold
        self.circle = circle        # proloží kružnici, kvůli srovnání kompasu
        self.new_start = new_start  # zavolá se, až se auto z místa startu rozjede
        self.saved = hold.center    # kompas před srovnáním na startu
        self.blind = hold.center is None    # True = bez kompasu
        self.tuned = False          # True = srovnání kompasu na startu už zkusilo
        self.fresh = True           # True = od startu ještě nejelo
        self.notes = []             # co se uloží do svetlo.txt
        self.side = 1               # kam auto kývá nebo zatáčí, 1 = doprava
        self.fix = 0                # oprava směru podle kompasu
        self.check = 0              # kdy znovu číst kompas
        self.time = running_time()
        self.dots = 0
        self.go(SCAN)

    def go(self, new):
        """Přejde do jiného stavu."""
        self.state = new
        self.since = running_time()     # od kdy tento stav trvá
        self.scan = None
        if new == SCAN:
            self.low, self.high = 1023, 0       # světlo okolí a nejvíc světla
            self.scan = Scan(self.hold)
        elif new == AIM:
            if not self.blind:
                self.route.failed = False
                self.route.turn_to(self.goal)
        elif new == FOLLOW:
            if self.fresh:
                self.new_start()
                self.fresh = False
            elif not self.blind:
                self.route.add(0, 1)    # značka: tady se auto otočilo na místě
            self.seen = self.swing = self.since     # kdy bylo světla dost, začátek kývnutí
            self.side = 1
            self.peak = 0               # nejvíc světla v tomto oblouku
            self.sums = [0, 0]          # součet a počet měření v kývnutí
            self.means = []             # průměrné světlo v posledních třech kývnutích
            self.picture = Image.ARROW_N
        elif new == ARRIVED:
            self.picture = Image.HAPPY
        elif new == DARK:
            self.picture = Image.SAD

    def step(self):
        """Jeden krok, trvá 20 ms. Vrátí povel (rychlost, zatáčení, oprava) a zapíše trasu."""
        light = read_light()
        now = running_time()
        if now - self.time > 400 and self.state in (SCAN, AIM):
            self.go(SCAN)               # byl výpadek ovladače, začne se rozhlížet znovu
        command = self.search(light, now)
        self.time = running_time()
        if self.state in (SCAN, AIM):   # při rozhlížení displej ukazuje, kolik je světla
            dots = int(light) * 25 // 1024 + 1
            if dots != self.dots:
                self.dots = dots
                self.picture = Image(5, 5)
                for i in range(dots):
                    self.picture.set_pixel(i % 5, 4 - i // 5, 7)
        else:
            self.dots = 0
        if self.state == FOLLOW or self.blind:
            self.route.record(command[0], command[1])
        else:
            self.route.record(0, 0)
        return command

    def search(self, light, now):
        if self.state == SCAN:
            if self.blind:
                self.low = min(self.low, light)
                self.high = max(self.high, light)
                if now - self.since > SCAN_TIME:
                    self.go(AIM if self.high - self.low >= 3 * CONTRAST else DARK)
                return 0, SPIN, 0
            done = self.scan.step(light)
            if done:
                self.goal, self.low, self.high = self.scan.find(self.notes)
                if self.fresh:          # jen na startu, během trasy se střed měnit nesmí
                    self.goal = self.scan.tune(self.circle, self.goal)
                self.go(DARK if self.goal is None else AIM)
            elif done is None:          # kompas neukazuje: srovnat a zkusit znovu, pak už bez něj
                if self.fresh and not self.tuned:
                    self.scan.tune(self.circle, None)
                self.blind = self.tuned or self.hold.center is self.saved
                self.tuned = True
                self.go(SCAN)
            else:
                return 0, -SPIN if self.scan.side else SPIN, 0
        elif self.state == AIM:
            if self.blind:              # točí se dál, až bude světla skoro nejvíc
                if light >= self.high - (self.high - self.low) / 7:
                    self.go(FOLLOW)
                elif now - self.since > SCAN_TIME:
                    self.go(SCAN)       # světlo se mezitím pohnulo
                return 0, SPIN, 0
            if self.route.spin(now):
                self.go(FOLLOW)
            elif self.route.failed:
                self.go(SCAN)
            else:
                return self.route.move
        elif self.state == FOLLOW:
            self.high = max(self.high, light)
            if light > self.low + (self.high - self.low) / 4:
                self.seen = now
            if light >= NEAR:
                self.go(ARRIVED)
            elif now - self.seen > LOST_TIME:
                self.go(SCAN)
            elif self.blind:
                self.peak = max(self.peak, light)
                if light < self.peak - max(3, (self.high - self.low) * DROP / 100):
                    self.side = -self.side
                    self.peak = light
                return SPEED, self.side * TURN, round(self.hold.trim[0])
            else:
                return SPEED, 0, self.steer(light, now)
        elif self.state == ARRIVED:
            if light < NEAR - 60:
                self.go(SCAN)
        elif now - self.since > 5000:   # tma, za chvíli to zkusí znovu
            self.go(SCAN)
        return 0, 0, 0

    def steer(self, light, now):
        """Drží směr ke světlu, kývá do stran a směr opravuje. Vrátí opravu zatáčení."""
        if now - self.swing > SWING_TIME // 2:  # první půlku kývnutí se auto ještě stáčí
            self.sums[0] += light
            self.sums[1] += 1
        if now - self.swing >= SWING_TIME:
            means = self.means = (self.means + [self.sums[0] / self.sums[1]])[-3:]
            if len(means) == 3:
                # Prostřední kývnutí proti průměru okolních: nevadí, že světla cestou přibývá
                better = means[1] - (means[0] + means[2]) / 2
                better /= max(means[1] - self.low, CONTRAST)
                self.goal -= self.side * limit(40 * better, 15)
            self.side = -self.side
            self.swing = now
            self.sums = [0, 0]
        trim = self.hold.trim
        if now >= self.check:
            self.check = now + 100
            heading = self.hold.heading()
            self.fix = 0
            if heading is not None:
                error = diff(heading, self.goal + self.side * SWING)
                self.fix = -KP * error
                if abs(error) < 15:
                    trim[0] = limit(trim[0] - KI * error / 10, 15)
        return round(limit(trim[0] + self.fix, FIX_MAX))


def read_light():
    """Světlo 0 až 1023 na desetiny, průměr za 20 ms, aby nevadilo blikání lamp."""
    total = 0
    for _ in range(10):
        total += LIGHT_PIN.read_analog()
        sleep(2)
    return total / 10 if LIGHT_DIR > 0 else 1023 - total / 10
