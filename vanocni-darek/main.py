# Vánoční micro:bit - první program po rozbalení (micro:bit V2, MicroPython)
#
# Menu:  A = předchozí,  B = další,  dotyk LOGA = spustit
# V každém režimu: dotyk LOGA = zpět do menu
#
#   1 VÁNOCE    - blikající stromeček, A/B = koledy, zatřes = sněží
#   2 MAZLÍČEK  - zajíček ukazuje přání: mrkev = A, míček = B, měsíc = otoč dolů
#   3 VLOČKY    - hra: nakláněním chytej padající vločky
#   4 NÁHODA    - zatřes = kostka, A = mince, B = kouzelná koule

from microbit import *
import music
import audio
import random

music.set_tempo(bpm=160)

GREETING = "VESELÉ VÁNOCE, ANEŽKO A BĚTKO!"
TEXT_DELAY = 120   # ms na jeden sloupec posouvaného textu (vyšší = pomalejší)


# ---------------------------------------------------------------- zvuk
# Zvuk jen do reproduktoru (pin=None), piny zůstávají volné.

def play(tune, bpm=160):
    music.set_tempo(bpm=bpm)
    music.play(tune, pin=None, wait=False)


def beep(freq, ms=-1):
    music.pitch(freq, ms, pin=None, wait=False)


def sfx(sound):
    audio.play(sound, wait=False, pin=None)


def quiet():
    music.stop(None)
    audio.stop()


# ---------------------------------------------------------------- písmo
# Vlastní písmo s českou diakritikou. Písmena jsou 4 řádky vysoká,
# horní řádek je pro háček / čárku / kroužek (svítí slaběji).
# '#' = písmeno, '+' = diakritika, '.' = zhasnuto. Řádky odděluje ':'.
# Glyf se 4 řádky dostane nahoru prázdný řádek automaticky.

FONT = {
    "A": ".#.:#.#:###:#.#", "B": "##.:###:#.#:###", "C": ".##:#..:#..:.##",
    "D": "##.:#.#:#.#:##.", "E": "###:##.:#..:###", "F": "###:##.:#..:#..",
    "G": ".##:#..:#.#:.##", "H": "#.#:###:#.#:#.#", "I": "###:.#.:.#.:###",
    "J": "..#:..#:#.#:.#.", "K": "#.#:##.:##.:#.#", "L": "#..:#..:#..:###",
    "M": "#...#:##.##:#.#.#:#...#", "N": "#..#:##.#:#.##:#..#",
    "O": ".##.:#..#:#..#:.##.", "P": "##.:#.#:##.:#..", "Q": ".#.:#.#:##.:.##",
    "R": "##.:#.#:##.:#.#", "S": ".##:#..:..#:##.", "T": "###:.#.:.#.:.#.",
    "U": "#.#:#.#:#.#:###", "V": "#.#:#.#:#.#:.#.",
    "W": "#...#:#.#.#:#.#.#:.#.#.", "X": "#.#:.#.:.#.:#.#",
    "Y": "#.#:#.#:.#.:.#.", "Z": "###:..#:#..:###",
    "Á": "..+:.#.:#.#:###:#.#", "Č": "+.+:.##:#..:#..:.##",
    "Ď": "+.+:##.:#.#:#.#:##.", "É": "..+:###:##.:#..:###",
    "Ě": "+.+:###:##.:#..:###", "Í": "..+:###:.#.:.#.:###",
    "Ň": ".+.+:#..#:##.#:#.##:#..#", "Ó": "..+.:.##.:#..#:#..#:.##.",
    "Ř": "+.+:##.:#.#:##.:#.#", "Š": "+.+:.##:#..:..#:##.",
    "Ť": "+.+:###:.#.:.#.:.#.", "Ú": "..+:#.#:#.#:#.#:###",
    "Ů": ".+.:#.#:#.#:#.#:###", "Ý": "..+:#.#:#.#:.#.:.#.",
    "Ž": "+.+:###:..#:#..:###",
    "0": "###:#.#:#.#:###", "1": ".#.:##.:.#.:###", "2": "##.:..#:.#.:###",
    "3": "###:.##:..#:###", "4": "#.#:#.#:###:..#", "5": "###:##.:..#:##.",
    "6": "#..:###:#.#:###", "7": "###:..#:.#.:.#.", "8": "###:###:#.#:###",
    "9": "###:#.#:###:..#",
    " ": "..:..:..:..", "!": "#:#:#:.:#", "?": "##.:..#:.#.:...:.#.",
    ":": ".:#:.:#", ".": ".:.:.:#", ",": ".:.:#:#", "-": "...:###:...:...",
    "=": "...:###:...:###",
}

_LEVEL = {"#": 9, "+": 5, ".": 0}


def glyph_columns(ch):
    rows = FONT.get(ch, FONT["?"]).split(":")
    if len(rows) == 4:
        rows.insert(0, "." * len(rows[0]))
    cols = []
    for x in range(len(rows[0])):
        cols.append(tuple(_LEVEL[rows[y][x]] for y in range(5)))
    return cols


def draw(cols, start=0):
    img = Image(5, 5)
    for x in range(5):
        i = start + x
        if 0 <= i < len(cols) and cols[i]:
            c = cols[i]
            for y in range(5):
                if c[y]:
                    img.set_pixel(x, y, c[y])
    display.show(img)


def scroll(text, delay=TEXT_DELAY, abort=None):
    """Pomalu posune text přes displej. Vrátí True, když ho abort() přerušil."""
    cols = [0] * 5
    for ch in text:
        cols += glyph_columns(ch)
        cols.append(0)          # mezera mezi písmeny
    cols += [0] * 4
    for i in range(len(cols) - 4):
        draw(cols, i)
        if abort and abort():
            return True
        sleep(delay)
    return False


def show_char(ch):
    """Jeden znak na střed displeje."""
    cols = glyph_columns(ch)
    pad = (5 - len(cols)) // 2
    draw([0] * pad + cols)


def any_input():
    return button_a.is_pressed() or button_b.is_pressed() or pin_logo.is_touched()


# ---------------------------------------------------------------- pomocné

_logo_prev = False


def logo_tap():
    """True jen v okamžiku, kdy se prst dotkne loga (ne při držení)."""
    global _logo_prev
    t = pin_logo.is_touched()
    r = t and not _logo_prev
    _logo_prev = t
    return r


def clear_inputs():
    global _logo_prev
    button_a.was_pressed()
    button_b.was_pressed()
    accelerometer.get_gestures()
    microphone.was_event(SoundEvent.LOUD)
    _logo_prev = pin_logo.is_touched()


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


# ---------------------------------------------------------------- obrázky

TREE = Image("00900:05550:05550:55555:00300")
SNOW = Image("50505:05950:59995:05950:50505")
DICE_ICON = Image("90009:00000:00900:00000:90009")

DICE = [
    Image("00000:00000:00900:00000:00000"),
    Image("00009:00000:00000:00000:90000"),
    Image("00009:00000:00900:00000:90000"),
    Image("90009:00000:00000:00000:90009"),
    Image("90009:00000:00900:00000:90009"),
    Image("90009:00000:90009:00000:90009"),
]

# ---------------------------------------------------------------- melodie

# Noty: "TÓN+OKTÁVA:DÉLKA", délka 4 = čtvrťová nota. Mezi takty je mezera.

# Rolničky (refrén, 4/4) - druhá půlka se vrací domů na C
_J1 = ["E5:4", "E5:4", "E5:8",  "E5:4", "E5:4", "E5:8",
       "E5:4", "G5:4", "C5:6", "D5:2",  "E5:16"]
_J2 = ["F5:4", "F5:4", "F5:6", "F5:2",  "F5:4", "E5:4", "E5:4", "E5:2", "E5:2"]
JINGLE = (_J1 + _J2 + ["E5:4", "D5:4", "D5:4", "E5:4",  "D5:8", "G5:8"] +
          _J1 + _J2 + ["G5:4", "G5:4", "F5:4", "D5:4",  "C5:12", "R:4"])

# We Wish You a Merry Christmas (3/4): sloka + refrén
_W = ["E5:4", "A5:4", "F#5:4",  "G5:8"]     # společný závěr
WISH = (["D5:4",
         "G5:4", "G5:2", "A5:2", "G5:2", "F#5:2",  "E5:4", "E5:4", "E5:4",
         "A5:4", "A5:2", "B5:2", "A5:2", "G5:2",  "F#5:4", "D5:4", "D5:4",
         "B5:4", "B5:2", "C6:2", "B5:2", "A5:2",  "G5:4", "E5:4", "D5:2", "D5:2"]
        + _W +
        ["D5:4",
         "G5:4", "G5:4", "G5:4",  "F#5:8", "F#5:4",
         "G5:4", "F#5:4", "E5:4",  "D5:8", "A5:4",
         "B5:4", "A5:4", "G5:4",  "D6:4", "D5:4", "D5:2", "D5:2"]
        + _W)

FANFARE = ["C5:2", "E5:2", "G5:2", "C6:6"]
YUM = ["C5:1", "E5:1", "G5:1", "C6:2"]


# ---------------------------------------------------------------- animace

def snowfall(frames=24):
    flakes = []
    for _ in range(frames):
        flakes = [(x, y + 1) for (x, y) in flakes if y < 4]
        if random.randint(0, 1):
            flakes.append((random.randint(0, 4), 0))
        img = Image(5, 5)
        for (x, y) in flakes:
            img.set_pixel(x, y, 9 if y == 4 else 5)
        display.show(img)
        sleep(110)


def twinkle_tree():
    img = TREE.copy()
    for y in range(1, 4):
        for x in range(5):
            if img.get_pixel(x, y) == 5:
                img.set_pixel(x, y, random.choice((2, 5, 5, 9)))
    return img


# ================================================================ 1 VÁNOCE

def mode_vanoce():
    last = 0
    while True:
        if logo_tap():
            return
        if button_a.was_pressed():
            play(JINGLE, 200)
        if button_b.was_pressed():
            play(WISH, 180)
        if accelerometer.was_gesture("shake"):
            sfx(Sound.TWINKLE)
            snowfall(30)
        now = running_time()
        if now - last > 250:
            display.show(twinkle_tree())
            last = now
        sleep(20)


# ================================================================ 2 MAZLÍČEK
#
# Zajíček má vždy nejvýš JEDNO přání, ukáže ho obrázkem a splní ho jedna akce:
#   mrkev = A,   míček = B,   měsíc = otočit displejem dolů.
# U mrkve a míčku běží světýlko k tlačítku, které se má stisknout.
# Splněné přání = srdíčko, 5 srdíček = oslava. Srdíčka zůstávají i po vypnutí
# a zajíček podle nich roste: vajíčko -> mládě -> krátké uši -> dlouhé uši.
# Za nic se netrestá: přání bez odpovědi jen zesmutní obličej.

FOOD, BALL, SLEEP = 0, 1, 2
PET_FILE = "zajic.txt"
GROW_2, GROW_3 = 5, 20      # kolik srdíček je potřeba na krátké / dlouhé uši
WISH_GAP = (8000, 15000)    # ms klidu mezi přáními (od, do)
SAD_AFTER = 15000           # ms, po kterých z nesplněného přání zesmutní
SLEEP_MS = 3000             # jak dlouho musí ležet displejem dolů

CARROT = Image("00505:00999:00999:00090:00090")
TOY = Image("00000:59500:99900:59500:00000")
MOON = Image("00990:09900:09900:09900:00990")
EGG = Image("00600:06660:66666:66666:06660")
CRACKS = ((2, 2), (1, 3), (3, 3))

LULLABY = ["G4:4", "E4:4", "G4:4", "E4:4", "D4:4", "C4:8"]


class Leave(Exception):
    """Dotyk loga: okamžitě ven z mazlíčka, i uprostřed animace."""


def wait(ms):
    """sleep(), který hlídá logo. Když displej míří dolů, logo se nepočítá
    (dotkne se ho dlaň, na které micro:bit leží)."""
    end = running_time() + ms
    while True:
        if logo_tap() and accelerometer.get_z() < 700:
            raise Leave()
        left = end - running_time()
        if left <= 0:
            return
        sleep(min(left, 20))


def load_pet():
    try:
        with open(PET_FILE) as f:
            return max(-1, int(f.read()))
    except Exception:
        return -1               # -1 = ještě vajíčko


def save_pet(hearts):
    try:
        with open(PET_FILE, "w") as f:
            f.write(str(hearts))
    except Exception:
        pass


def pet_stage(hearts):
    return 1 if hearts < GROW_2 else 2 if hearts < GROW_3 else 3


def pet_face(stage, mood="calm"):
    """Obličej: stage 1 bez uší, 2 krátké uši, 3 dlouhé. Smutnému uši visí."""
    eyes = "00000" if mood == "blink" else "09090"
    mouth = {"laugh": "99999:09990", "sad": "09990:90009",
             "chew": "00000:09990"}.get(mood, "90009:09990")
    ears = "50005" if stage > 1 else "00000"
    if mood == "sad" and stage > 1:
        ears = "00000"
        eyes = "59095"
    if stage == 3:
        return Image(":".join((ears, ears, eyes, mouth)))
    return Image(":".join((ears, eyes, "00000", mouth)))


class Pet:
    def __init__(self):
        self.hearts = load_pet()
        self.wish = None
        self.last_wish = SLEEP
        self.wish_at = 0
        self.call_at = 0        # kdy se má přání znovu ozvat
        self.calls = 0
        self.next_wish = running_time() + 3000
        self.blink_at = running_time() + 4000
        self.deaf_until = 0     # mikrofon neposlouchá vlastní zvuky

    def face(self, mood="calm"):
        return pet_face(pet_stage(self.hearts), mood)

    def flip(self, a, b, times, ms):
        for _ in range(times):
            display.show(a)
            wait(ms)
            display.show(b)
            wait(ms)

    def settle(self):
        """Po každé animaci: zahoď stisky a zvuky, které přišly během ní."""
        clear_inputs()
        self.deaf_until = running_time() + 1000

    # ---- vajíčko

    def hatch(self):
        """Každý stisk, zatřesení nebo tlesknutí naťukne skořápku.
        Po chvíli praská i samo, takže se tu nedá zaseknout."""
        egg = EGG.copy()
        self.settle()
        for (x, y) in CRACKS:
            start = running_time()
            while running_time() - start < 6000:
                display.show(egg)
                wait(40)
                if (button_a.was_pressed() or button_b.was_pressed()
                        or accelerometer.was_gesture("shake") or self.heard()):
                    break
                if (running_time() - start) % 2000 > 1800:
                    self.flip(egg.shift_left(1), egg.shift_right(1), 1, 90)
            egg.set_pixel(x, y, 0)
            beep(500, 60)
            self.flip(egg.shift_left(1), egg.shift_right(1), 2, 80)
            self.settle()
        self.hearts = 0
        save_pet(0)
        play(FANFARE)
        self.flip(egg, self.face(), 3, 150)
        display.show(self.face("laugh"))
        wait(1000)
        self.wish = None
        self.next_wish = running_time() + 2000
        self.settle()

    def restart(self):
        """Držení A+B 3 sekundy = nové vajíčko."""
        for i in range(3):
            display.show(EGG)
            beep(700 - i * 150, 100)
            for _ in range(10):
                wait(100)
                if not (button_a.is_pressed() and button_b.is_pressed()):
                    self.settle()
                    return
        self.hearts = -1
        save_pet(-1)

    # ---- přání

    def heard(self):
        loud = microphone.was_event(SoundEvent.LOUD)
        return loud and running_time() > self.deaf_until

    def new_wish(self):
        if self.hearts < 3:         # první tři přání jdou popořadě
            w = self.hearts
        else:
            w = random.choice([i for i in (FOOD, BALL, SLEEP)
                               if i != self.last_wish])
        self.wish = self.last_wish = w
        self.wish_at = self.call_at = running_time()
        self.calls = 0

    def show_wish(self, now):
        if now >= self.call_at:
            # nejdřív volá častěji, pak už jen občas, ať neotravuje
            self.calls += 1
            self.call_at = now + (5000 if self.calls < 4 else 20000)
            play(["E5:1", "A5:2"])
            self.deaf_until = now + 1000
        t = now - self.wish_at
        step = t // 250 % 10
        if step > 6:
            img = self.face("sad" if t > SAD_AFTER else "calm")
        elif self.wish == SLEEP:    # měsíc klesá = otoč displejem dolů
            img = MOON.shift_down(max(0, step - 2))
        else:                       # světýlko běží k tlačítku A / B
            food = self.wish == FOOD
            img = (CARROT if food else TOY).copy()
            if step % 3 < 2:
                x = 1 - step % 3
                img.set_pixel(x if food else 4 - x, 2, 9)
        display.show(img)

    def grant(self):
        old = self.face()
        old_stage = pet_stage(self.hearts)
        self.hearts += 1
        save_pet(self.hearts)
        self.wish = None
        display.show(Image.HEART)
        wait(600)
        # řádek pěti světýlek = kolik srdíček chybí do oslavy
        n = (self.hearts - 1) % 5 + 1
        for full in (n - 1, n):
            img = Image(5, 5)
            for x in range(5):
                img.set_pixel(x, 2, 9 if x < full else 3)
            display.show(img)
            if full == n:
                beep(500 + n * 100, 150)
            wait(500)
        if n == 5:
            play(FANFARE)
            if pet_stage(self.hearts) != old_stage:
                self.flip(old, self.face(), 4, 200)
            else:
                self.flip(Image.HEART, Image.HEART_SMALL, 4, 150)
            display.show(self.face("laugh"))
            wait(1200)
        self.next_wish = running_time() + random.randint(*WISH_GAP)

    def act(self, what):
        """Tlačítko A = krmení, B = hraní."""
        if self.wish is not None and self.wish != what:
            beep(200, 200)          # chce něco jiného: zavrtí hlavou
            f = self.face()
            self.flip(f.shift_left(1), f.shift_right(1), 2, 130)
            self.wish_at = running_time() - 1  # hned zase ukaž přání
        else:
            if what == FOOD:
                play(YUM)
                self.flip(self.face("laugh"), self.face("chew"), 3, 150)
            else:
                sfx(Sound.GIGGLE)
                ball = TOY.shift_right(1)
                self.flip(ball.shift_up(1), ball.shift_down(1), 3, 130)
                self.flip(self.face("laugh"), self.face(), 2, 150)
            if self.wish == what:
                self.grant()
        self.settle()

    def face_down(self):
        """Displejem dolů: ospalý usne, jinak hraje na schovávanou."""
        display.clear()
        sleepy = self.wish == SLEEP
        if sleepy:
            play(LULLABY)
        start = seen = running_time()
        rested = False
        while running_time() - seen < 300:      # 300 ms: ignoruj zákmity
            sleep(20)
            if accelerometer.current_gesture() == "face down":
                seen = running_time()
            if sleepy and not rested and seen - start > SLEEP_MS:
                rested = True
                play(["C5:1", "E5:1", "G5:3"])  # vyspaný, otoč ho zpátky
        quiet()
        clear_inputs()
        if rested:
            sfx(Sound.YAWN)
            self.flip(Image.ASLEEP, self.face(), 1, 500)
            self.grant()
        elif not sleepy:
            sfx(Sound.GIGGLE)
            display.show(Image.SURPRISED)
            wait(500)
            display.show(self.face("laugh"))
            wait(800)
        self.settle()

    # ---- jeden průchod smyčkou

    def step(self):
        if button_a.is_pressed() and button_b.is_pressed():
            self.restart()
        elif accelerometer.current_gesture() == "face down":
            self.face_down()
        elif button_a.was_pressed():
            self.act(FOOD)
        elif button_b.was_pressed():
            self.act(BALL)
        elif accelerometer.was_gesture("shake"):
            sfx(Sound.SLIDE)
            display.show(Image.CONFUSED)
            wait(1000)
            self.settle()
        elif self.heard():
            sfx(Sound.SPRING)
            display.show(Image.SURPRISED)
            wait(800)
            self.settle()
        else:
            now = running_time()
            if self.wish is None and now >= self.next_wish:
                self.new_wish()
            if self.wish is not None:
                self.show_wish(now)
            elif now >= self.blink_at:
                display.show(self.face("blink"))
                wait(150)
                self.blink_at = now + 4000
            else:
                display.show(self.face())
            wait(40)


def mode_mazlicek():
    pet = Pet()
    try:
        while True:
            if pet.hearts < 0:
                pet.hatch()
            pet.step()
    except Leave:
        pass


# ================================================================ 3 VLOČKY

def load_best():
    try:
        with open("rekord.txt") as f:
            return int(f.read())
    except Exception:
        return 0


def save_best(v):
    try:
        with open("rekord.txt", "w") as f:
            f.write(str(v))
    except Exception:
        pass


def play_vlocky():
    """Jedna hra. Vrací skóre, nebo None při odchodu logem."""
    lives = 3
    score = 0
    flakes = []
    step_ms = 700
    last_step = running_time()
    while True:
        if logo_tap():
            return None
        now = running_time()
        x = clamp(2 + accelerometer.get_x() // 220, 0, 4)

        if now - last_step > step_ms:
            last_step = now
            moved = []
            for (fx, fy) in flakes:
                fy += 1
                if fy == 4:
                    if fx == x:
                        score += 1
                        beep(1200 + score * 20, 40)
                    else:
                        lives -= 1
                        beep(150, 250)
                        display.show(Image.NO)
                        sleep(300)
                        if lives == 0:
                            return score
                else:
                    moved.append((fx, fy))
            flakes = moved
            if not flakes or random.randint(0, 2) == 0:
                flakes.append((random.randint(0, 4), 0))
            step_ms = max(180, 700 - score * 20)

        img = Image(5, 5)
        for (fx, fy) in flakes:
            img.set_pixel(fx, fy, 5)
        img.set_pixel(x, 4, 9)
        display.show(img)
        sleep(30)


def mode_vlocky():
    best = load_best()
    while True:
        # čekání na start: "STISKNI A" dokola, dokud nepřijde A nebo logo
        while not scroll("STISKNI A",
                         abort=lambda: button_a.is_pressed() or pin_logo.is_touched()):
            pass
        if pin_logo.is_touched():
            return
        button_a.was_pressed()
        for c in "321":
            show_char(c)
            beep(600, 80)
            sleep(600)
        score = play_vlocky()
        if score is None:
            return
        sfx(Sound.SAD)
        scroll("SKÓRE %d" % score)
        if score > best:
            best = score
            save_best(best)
            play(FANFARE)
            scroll("REKORD!")
        clear_inputs()


# ================================================================ 4 NÁHODA

ANSWERS = ["ANO", "NE", "MOŽNÁ", "URČITĚ", "ASI NE", "NEVÍM",
           "ZEPTEJ SE ZNOVU", "ROZHODNĚ ANO", "SPÍŠ NE"]

COIN_FRAMES = [Image("99999:00000:00000:00000:00000"),
               Image("00000:99999:00000:00000:00000"),
               Image("00000:00000:99999:00000:00000"),
               Image("00000:00000:00000:99999:00000"),
               Image("00000:00000:00000:00000:99999")]


def mode_nahoda():
    show_char("?")
    while True:
        if logo_tap():
            return
        if accelerometer.was_gesture("shake"):
            for i in range(10):
                display.show(random.choice(DICE))
                beep(400 + random.randint(0, 400), 20)
                sleep(60 + i * 15)
            display.show(DICE[random.randint(0, 5)])
            beep(1000, 100)
            clear_inputs()
        if button_a.was_pressed():
            display.show(COIN_FRAMES * 2, delay=50)
            sfx(Sound.TWINKLE)
            scroll(random.choice(("PANNA", "OREL")))
            show_char("?")
        if button_b.was_pressed():
            display.show(Image.ALL_CLOCKS, delay=60)
            sfx(Sound.MYSTERIOUS)
            scroll(random.choice(ANSWERS))
            show_char("?")
        sleep(20)


# ================================================================ MENU

MODES = [
    ("VÁNOCE", TREE, mode_vanoce),
    ("MAZLÍČEK", pet_face(3), mode_mazlicek),
    ("VLOČKY", SNOW, mode_vlocky),
    ("NÁHODA", DICE_ICON, mode_nahoda),
]


def intro():
    play(_J1, 200)
    snowfall(16)
    display.show(TREE)
    sleep(600)
    if not scroll(GREETING, abort=any_input):
        scroll("A B = VÝBĚR   LOGO = SPUSTIT", abort=any_input)


def menu():
    i = 0
    n = len(MODES)

    def show_item():
        display.show(MODES[i][1])
        return running_time()

    shown_at = show_item()
    clear_inputs()
    while True:
        if button_a.was_pressed():
            i = (i - 1) % n
            beep(700, 25)
            shown_at = show_item()
        if button_b.was_pressed():
            i = (i + 1) % n
            beep(900, 25)
            shown_at = show_item()
        if logo_tap():
            play(["C5:1", "G5:1"])
            while pin_logo.is_touched():   # počkej, až prst pustí logo
                sleep(20)
            clear_inputs()
            try:
                MODES[i][2]()
            finally:
                quiet()
            clear_inputs()
            shown_at = show_item()

        # po chvilce nečinnosti pomalu vypiš název režimu, pak zase ikonu
        if running_time() - shown_at > 1500:
            scroll("%d %s" % (i + 1, MODES[i][0]), abort=any_input)
            shown_at = show_item() + 4000   # další výpis až za 5,5 s
        sleep(20)


intro()
menu()
