# Wheel:bit - rozhlédnutí po světle v AUTĚ (micro:bit V2, MicroPython)
#
# Část programu auto/main.py, používá ji hledani.py. Změří světlo ve 24 směrech
# a najde ten nejsvětlejší.

from microbit import *
import math

CONTRAST = 6        # o kolik (z 1023) musí být nejsvětlejší směr nad okolím, menší = citlivější
LIGHT_FILE = "svetlo.txt"   # sem se ukládá, co auto při rozhlížení naměřilo
SPIN_TIME = 8000    # ms, dokdy se musí otočit dokola, jinak kompas neukazuje
SECTORS = 24        # na kolik směrů se dělí kruh


class Scan:
    """Rozhlédne se dokola a najde nejsvětlejší směr."""

    def __init__(self, hold):
        self.hold = hold
        self.sums = [[0] * SECTORS, [0] * SECTORS]      # otočka doprava, doleva
        self.counts = [[0] * SECTORS, [0] * SECTORS]
        self.side = 0
        self.last = None
        self.points = []        # co ukázal kompas, desetkrát za vteřinu
        self.next = 0
        self.turned = 0
        self.limit = running_time() + SPIN_TIME

    def step(self, light):
        """Zapíše světlo. True = hotovo, None = kompas neukazuje."""
        heading = self.hold.heading()
        if running_time() >= self.next:
            self.next = running_time() + 100
            self.points.append((compass.get_x() / 1000, compass.get_y() / 1000))
        if running_time() > self.limit:
            return None
        if heading is not None:
            i = int(heading % 360 * SECTORS / 360) % SECTORS
            self.sums[self.side][i] += light
            self.counts[self.side][i] += 1
            if self.last is not None:
                self.turned += diff(heading, self.last)
            self.last = heading
        if abs(self.turned) > 380:
            if self.side:
                return True
            self.side = 1
            self.turned = 0
            self.limit = running_time() + SPIN_TIME
        return False

    def find(self, notes):
        """Vrátí (směr světla nebo None, světlo okolí, nejvíc světla) a uloží naměřené hodnoty."""
        rounds = [self.smooth(s, c) for s, c in zip(self.sums, self.counts)]
        # Kompas i čidlo se opožďují, průměr z obou stran otáčení to vyruší
        level = [(a + b) / 2 for a, b in zip(*rounds)]
        noise = math.sqrt(sum([(a - b) ** 2 for a, b in zip(*rounds)]) / SECTORS)
        around = sorted(level)[SECTORS // 4]
        high = max(level)
        goal = None
        if high - around >= max(CONTRAST, 1.5 * noise):
            # Těžiště nejvyššího vrcholu, ostatní světla se nepočítají
            edge = high - (high - around) / 3
            top = level.index(high)
            total = high - edge
            shift = 0
            for side in (-1, 1):
                for i in range(1, SECTORS // 2):
                    part = level[(top + side * i) % SECTORS] - edge
                    if part <= 0:
                        break
                    total += part
                    shift += side * i * part
            goal = (top + 0.5 + shift / total) * 360 / SECTORS
        # Posledních pět rozhlédnutí do souboru, z paměti by se po připojení USB ztratila
        notes.append("{:.1f} {} {}\n".format(noise, None if goal is None else round(goal),
                                             " ".join(["{:.1f}".format(v) for v in level])))
        if len(notes) > 5:
            notes.pop(0)
        try:
            with open(LIGHT_FILE, "w") as f:
                f.write("".join(notes))
        except OSError:
            pass                # plná paměť, jízda je důležitější
        return goal, around, high

    def smooth(self, sums, counts):
        """Průměr v každém směru, vyhlazený podle sousedů."""
        level = []
        for i in range(SECTORS):
            total = count = 0
            for j, weight in ((i - 1, 1), (i, 2), ((i + 1) % SECTORS, 1)):
                if counts[j]:
                    total += weight * sums[j] / counts[j]
                    count += weight
            level.append(total / count if count else sum(sums) / max(sum(counts), 1))
        return level

    def tune(self, circle, goal):
        """Srovná kompas podle otočky na startu. Vrátí směr ke světlu přepočítaný na nový střed."""
        found = circle(self.points) if len(self.points) > 40 else None
        if found is None or not 5 < found[2] < 80:
            return goal
        for x, y in self.points:
            if abs(math.sqrt((x - found[0]) ** 2 + (y - found[1]) ** 2) / found[2] - 1) > 0.4:
                return goal     # body neleží na kružnici, platí dosavadní nastavení
        if goal is not None:
            cx, cy, radius = self.hold.center
            a = math.radians(-goal)
            x = cx + radius * math.cos(a) - found[0]
            y = cy + radius * math.sin(a) - found[1]
            goal = -math.degrees(math.atan2(y, x))
        self.hold.center = found
        return goal


def limit(value, top):
    return max(-top, min(top, value))


def diff(a, b):
    """Rozdíl úhlů ve stupních, -180 až 180."""
    return (a - b + 180) % 360 - 180
