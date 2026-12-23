# Vánoční micro:bit - první program po rozbalení (micro:bit V2, MicroPython)
#
# Menu:  A = předchozí,  B = další,  dotyk LOGA = spustit
# V každém režimu: dotyk LOGA = zpět do menu
#
#   1 VÁNOCE    - blikající stromeček, A/B = koledy, zatřes = sněží
#   2 MAZLÍČEK  - A nakrmit, B polechtat, zatřes, tleskni, zakryj, otoč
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
BLINK = Image("00000:99099:00000:90009:09990")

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

def mode_mazlicek():
    hunger = 2      # 0 = sytý, 10 = hladový
    joy = 6         # 0 = smutný, 10 = šťastný
    sleeping = False
    dark_since = None
    hiding = False
    last_tick = running_time()
    last_blink = running_time()
    last_snore = 0
    quiet_until = 0  # mikrofon neposlouchá, když mazlíček sám dělá zvuky

    while True:
        if logo_tap():
            return
        now = running_time()

        # čas plyne: hlad roste, nálada pomalu klesá
        if now - last_tick > 9000:
            hunger = clamp(hunger + 1, 0, 10)
            joy = clamp(joy - 1, 0, 10)
            last_tick = now

        # tma (zakrytý displej) -> spánek
        light = display.read_light_level()
        if light < 6:
            if dark_since is None:
                dark_since = now
            elif not sleeping and now - dark_since > 1500:
                sleeping = True
        else:
            dark_since = None
            if sleeping and light > 15:
                sleeping = False
                sfx(Sound.YAWN)
                quiet_until = now + 2000
                display.show(Image.SURPRISED)
                sleep(600)

        if sleeping:
            display.show(Image.ASLEEP)
            if now - last_snore > 3000:
                play(["C3:2", "R:1", "G2:4"])
                quiet_until = now + 1200
                last_snore = now
            if button_a.was_pressed() or button_b.was_pressed():
                sleeping = False
                dark_since = None
                sfx(Sound.YAWN)
                quiet_until = now + 2000
            sleep(50)
            continue

        # otočení displejem dolů = schová se, po otočení zpět "KUK!"
        if accelerometer.current_gesture() == "face down":
            hiding = True
            display.clear()
            sleep(50)
            continue
        if hiding:
            hiding = False
            sfx(Sound.GIGGLE)
            scroll("KUK!")
            quiet_until = running_time() + 500

        # krmení
        if button_a.was_pressed():
            hunger = clamp(hunger - 4, 0, 10)
            joy = clamp(joy + 1, 0, 10)
            play(YUM)
            quiet_until = now + 1500
            for _ in range(3):
                display.show(Image("00000:09090:00000:99999:00000"))
                sleep(150)
                display.show(Image("00000:09090:00000:09990:00000"))
                sleep(150)
            display.show(Image.HEART)
            sleep(500)

        # lechtání
        if button_b.was_pressed():
            joy = clamp(joy + 3, 0, 10)
            sfx(Sound.GIGGLE)
            quiet_until = now + 1800
            display.show([Image.HAPPY, Image("09090:00000:99999:90009:09990")] * 3,
                         delay=150)

        # zatřesení = zamotaná hlava
        if accelerometer.was_gesture("shake"):
            joy = clamp(joy - 1, 0, 10)
            sfx(Sound.SLIDE)
            quiet_until = now + 1500
            display.show(Image.CONFUSED)
            sleep(1000)

        # hlasitý zvuk (tlesknutí) = lekne se
        if running_time() < quiet_until:
            microphone.was_event(SoundEvent.LOUD)
        elif microphone.was_event(SoundEvent.LOUD):
            joy = clamp(joy - 1, 0, 10)
            sfx(Sound.SPRING)
            quiet_until = running_time() + 1500
            display.show(Image.SURPRISED)
            sleep(800)

        # nálada -> obličej
        if hunger >= 8:
            face = Image.SAD
            if random.randint(0, 200) == 0:
                scroll("MÁM HLAD!")
        elif joy >= 7:
            face = Image.HAPPY
        elif joy <= 2:
            face = Image.SAD
        else:
            face = Image.SMILE

        if now - last_blink > 4000:
            display.show(BLINK)
            sleep(150)
            last_blink = now
        display.show(face)
        sleep(40)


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
    ("MAZLÍČEK", Image.RABBIT, mode_mazlicek),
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
