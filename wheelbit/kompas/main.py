# Wheel:bit - měření kompasu v autě (micro:bit V2, MicroPython)
#
# Dočasný program místo auto/main.py. Zjistí, jak moc kompas ruší motory.
# Jede sám, bez ovladače. Po stisku tlačítka odpočítá 3 vteřiny.
#
#   A = auto PODLOŽENÉ, kola ve vzduchu (14 s)  -> soubor a.csv
#   B = auto NA PODLAZE, asi 2 m volno (20 s)   -> soubor b.csv
#   tlačítko během měření = okamžitě zastavit, nic se neuloží
#
# Fajfka = uloženo. Naměřená data vyhodnotí tools/kompas.py na počítači.

from microbit import *

# Stejné nastavení kol jako v auto/main.py
LEFT_PIN = pin1
RIGHT_PIN = pin2
LEFT_DIR = 1
RIGHT_DIR = -1

STEP = 100          # ms mezi měřeními

# (název, levé kolo %, pravé kolo %, trvání v ms)
LIFTED = (
    ("stoji", 0, 0, 2000),
    ("vpred30", 30, 30, 2000),
    ("vpred60", 60, 60, 2000),
    ("vpred100", 100, 100, 2000),
    ("vzad60", -60, -60, 2000),
    ("leve60", 60, 0, 2000),
    ("prave60", 0, 60, 2000),
)
FLOOR = (
    ("stoji", 0, 0, 2000),
    ("otaceni", 30, -30, 8000),
    ("stoji2", 0, 0, 1500),
    ("rovne60", 60, 60, 3000),
    ("stoji3", 0, 0, 1500),
    ("zpet60", -60, -60, 3000),
    ("stoji4", 0, 0, 1000),
)


def drive(left, right):
    for pin, speed in ((LEFT_PIN, left * LEFT_DIR), (RIGHT_PIN, right * RIGHT_DIR)):
        pin.write_analog(round((1500 + speed * 4) * 1023 / 20000) if speed else 0)


def pressed():
    a = button_a.was_pressed()
    b = button_b.was_pressed()
    return a or b


def measure(phases):
    """Projede fáze a vrátí měření, nebo None po přerušení tlačítkem."""
    rows = []
    start = running_time()
    end = start
    for number, (_, left, right, length) in enumerate(phases):
        display.show(str(number))
        drive(left, right)
        end += length
        while running_time() < end:
            if pressed():
                return None
            rows.append((running_time() - start, number,
                         compass.get_x(), compass.get_y(), compass.get_z()))
            sleep(STEP)
    return rows


def run(phases, name):
    for number in "321":
        display.show(number)
        sleep(1000)
    pressed()               # zahodí stisky z odpočtu
    try:
        rows = measure(phases)
    finally:
        drive(0, 0)         # kola zastaví i při chybě
    if rows is None:
        display.show(Image.NO)
    else:
        with open(name, "w") as f:
            for t, number, x, y, z in rows:
                f.write("{},{},{},{},{}\n".format(t, phases[number][0], x, y, z))
        display.show(Image.YES)
    sleep(1500)
    pressed()


drive(0, 0)
LEFT_PIN.set_analog_period(20)
RIGHT_PIN.set_analog_period(20)
compass.get_x()             # první čtení kompas zapne

while True:
    display.show("?")
    if button_a.was_pressed():
        run(LIFTED, "a.csv")
    elif button_b.was_pressed():
        run(FLOOR, "b.csv")
    sleep(50)
