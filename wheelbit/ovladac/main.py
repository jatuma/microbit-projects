# Wheel:bit - program pro OVLADAČ (micro:bit V2, MicroPython)
#
# Drž micro:bit vodorovně, displejem nahoru, logem od sebe.
#
#   A            = zapnout / vypnout jízdu (po zapnutí je vypnutá)
#   dvakrát A    = auto samo jede za světlem (A = zastavit, B = vrátit se na start)
#   naklonění    = dopředu, dozadu, do stran
#   držet B      = turbo
#   krátce B     = konec řízení, auto se samo vrátí tam, kde se jízda zapnula
#                  (A = návrat zastavit)
#   dotyk LOGA   = houkačka
#
# Vysílačka, když je jízda vypnutá:
#   držet B      = nahrává řeč (asi 2 až 3 s), po puštění ji přehraje ovladač
#                  (s PLAY_HERE = False auto)
#
# Zprávy auta o jeho poloze vypisuje po USB, čte je dashboard/server.py.

from microbit import *
from array import array
import gc
import machine
import micropython
import radio
import struct

GROUP = 24          # skupina rádia, musí být stejná jako v autě
PLAY_HERE = True    # True = řeč přehraje sám ovladač, False = pošle ji autu

SPEED = 60          # běžná rychlost v % (turbo je vždy 100)
TURN = 50           # síla zatáčení v %
TILT_MIN = 150      # menší náklon se nebere (auto stojí)
TILT_MAX = 600      # náklon pro plnou rychlost
HOLD_TIME = 400     # ms, kratší stisk B je návrat, delší turbo
DOUBLE_TIME = 400   # ms, do kdy musí přijít druhý stisk A

OFF, DRIVE, BACK, LIGHT = 0, 1, 2, 3    # režim: vypnuto, jízda, návrat, za světlem (stejně jako v autě)

REPORT = "<BBIhhhIIbbHHHhhhBBB"     # zpráva auta o poloze bez začátku b"WT", stejně jako v autě

BLOCK = 224         # vzorků v jednom paketu (29 ms), stejně jako v autě
BLOCKS_MAX = 104    # nejdelší nahrávka: 104 bloků = 3 s
MEMORY_FREE = 8000  # tolik bajtů paměti zůstane volných, nahrávka se podle toho zkrátí
QUIET = 150         # tišší zvuk už víc nezesiluje, aby v tichu nehučel šum

# MicroPython 2.1 nahrávat neumí, proto se mikrofon čte přímo přes AD převodník
# (SAADC) čipu nRF52833. Adresy jsou z jeho dokumentace, nastavení je jako v CODAL.
ADC = 0x40007000
ADC_START = ADC
ADC_SAMPLE = ADC + 0x004
ADC_STOP = ADC + 0x008
ADC_STARTED = ADC + 0x100
ADC_END = ADC + 0x104
ADC_STOPPED = ADC + 0x114
ADC_ENABLE = ADC + 0x500
ADC_INPUT = ADC + 0x510
ADC_RATE = ADC + 0x5F8
ADC_BUFFER = ADC + 0x62C
PPI_ON = 0x4001F504
PPI_OFF = 0x4001F508
MIC_ON = 0x50000508     # napájení mikrofonu je na P0.20
MIC_OFF = 0x5000050C
MIC_PIN = 1 << 20
RADIO_STOP = 0x40001010


def tilt(value, top):
    """Náklon ze senzoru převede na -top až top."""
    size = min(abs(value), TILT_MAX) - TILT_MIN
    if size <= 0:
        return 0
    result = size * top // (TILT_MAX - TILT_MIN)
    return result if value > 0 else -result


def dot(value):
    """Poloha světýlka 0 až 4 podle povelu."""
    if value == 0:
        return 2
    step = 2 if abs(value) > 30 else 1
    return 2 + step if value > 0 else 2 - step


@micropython.asm_thumb
def address(r0):
    """Adresa dat v paměti, převodník do nich zapisuje sám."""
    mov(r0, r0)


@micropython.asm_thumb
def sharpen(r0, r1, r2):
    """Od r1 vzorků na adrese r0 odečte vždy předchozí (před prvním je r2), vrátí poslední.

    Posílí tak vysoké tóny. Reproduktor micro:bitu hluboké skoro nehraje a řeč by nebyla slyšet.
    """
    label(NEXT)
    ldrh(r3, [r0, 0])
    sub(r4, r3, r2)
    mov(r2, r3)
    strh(r4, [r0, 0])
    add(r0, 2)
    sub(r1, 1)
    bne(NEXT)
    mov(r0, r2)


@micropython.asm_thumb
def pack(r0, r1, r2, r3):
    """Vzorky bloku r1 zesílí r2 / 65536 krát a uloží do r0 jako bajty.

    Zesílení se po každém vzorku změní o r3, ať je přechod plynulý.
    """
    mov(r4, 224)            # BLOCK
    label(NEXT)
    ldrh(r5, [r1, 0])
    lsl(r5, r5, 16)
    asr(r5, r5, 16)
    mul(r5, r2)
    asr(r5, r5, 16)
    add(r5, 128)
    cmp(r5, 0)
    bge(LOW)
    mov(r5, 0)
    label(LOW)
    cmp(r5, 255)
    ble(HIGH)
    mov(r5, 255)
    label(HIGH)
    strb(r5, [r0, 0])
    add(r0, 1)
    add(r1, 2)
    add(r2, r2, r3)
    sub(r4, 1)
    bne(NEXT)


def wait_for(event):
    """Počká na událost převodníku a smaže ji. False = nepřišla."""
    start = running_time()
    while not machine.mem32[event]:
        if running_time() - start > 200:
            return False
        sleep(1)
    machine.mem32[event] = 0
    return True


def record():
    """Nahrává, dokud je stisknuté B. Vrátí počet plných bloků."""
    mem = machine.mem32
    mem[RADIO_STOP] = 1             # příjem ruší mikrofon, radio.send rádio zase zapne
    mem[0x50000750] = 0x303         # P0.20 = silný výstup
    mem[MIC_ON] = MIC_PIN
    sleep(150)                      # než se mikrofon ustálí
    mem[ADC + 0x308] = 0x3FFFFF     # bez přerušení
    mem[ADC_ENABLE] = 0
    mem[ADC_INPUT] = 4              # mikrofon je na P0.05 = AIN3
    mem[ADC + 0x514] = 0
    mem[ADC + 0x518] = 0x1700      # zesílení 4x, reference napájení / 4
    mem[ADC + 0x5F0] = 3            # 14 bitů
    mem[ADC + 0x5F4] = 4            # průměr ze 16 měření, ať je méně šumu
    mem[ADC_RATE] = 0x1080          # 16 MHz / 128 / 16 = 7812,5 vzorku za vteřinu
    mem[ADC + 0x630] = BLOCK
    mem[0x4001F510] = ADC_END       # konec bloku sám spustí další, bez mezery
    mem[0x4001F514] = ADC_START
    for event in (ADC_STARTED, ADC_END, ADC_STOPPED):
        mem[event] = 0
    mem[ADC_ENABLE] = 1
    mem[ADC_BUFFER] = places[0]
    mem[PPI_ON] = 1
    mem[ADC_START] = 1
    count = 0
    if wait_for(ADC_STARTED):
        mem[ADC_BUFFER] = places[1]     # adresa se vždy chystá o blok napřed
        mem[ADC_SAMPLE] = 1
        display.show(TALK)
        while wait_for(ADC_END):
            count += 1
            if count > len(blocks) - 2 or not button_b.is_pressed():
                break
            mem[ADC_BUFFER] = places[count + 1]
    mem[PPI_OFF] = 1
    mem[ADC_STOP] = 1
    wait_for(ADC_STOPPED)
    mem[ADC_ENABLE] = 0
    mem[ADC_INPUT] = 0
    mem[ADC_RATE] = 0
    mem[ADC_STARTED] = 0
    mem[ADC_END] = 0
    mem[MIC_OFF] = MIC_PIN
    return count


def prepare(count):
    """Zaostří nahrávku a vrátí zesílení na začátku každého bloku a na konci posledního."""
    last = blocks[0][0]
    for i in range(count):
        last = sharpen(places[i], BLOCK, last)
    peaks = [max(max(blocks[i]), -min(blocks[i])) for i in range(count)]
    order = sorted(peaks)
    # pár nejhlasitějších bloků se nepočítá, bývá to cvaknutí tlačítka
    loud = max(order[-1 - count // 12], QUIET)
    noise = max(min(order[count // 8], loud // 5), 1)
    gains = []
    for i in range(count):
        # kde nikdo nemluví, tam se šum ztlumí; bloky vedle řeči zůstanou
        level = max(peaks[max(i - 1, 0):i + 2])
        part = (10 * level - 13 * noise) * 256 // (15 * noise)
        gains.append((127 << 16) // loud * max(10, min(256, part)) >> 8)
    gains.append(gains[-1])
    return gains


class Speech:
    """Nahrávka jako řada paketů, každý se spočítá, až když je potřeba."""

    def __init__(self, count, number):
        self.gains = prepare(count)
        self.packet = bytearray(b"WV" + bytes([number, count]) + bytes(1 + BLOCK))
        self.start = address(self.packet) + 5
        self.ready = None       # který blok je teď v paketu

    def __len__(self):
        return len(self.gains) - 1

    def __getitem__(self, i):
        if i != self.ready:
            self.ready = self.packet[4] = i
            gain = self.gains[i]
            pack(self.start, blocks[i], gain, (self.gains[i + 1] - gain) // BLOCK)
        return self.packet


def send_voice(speech):
    """Pošle řeč dvakrát, kdyby se nějaký paket ztratil."""
    for _ in range(2):
        for i in range(len(speech)):
            radio.send_bytes(speech[i])


def play_voice(speech):
    """Přehraje řeč na ovladači a počká, až skončí."""
    gc.collect()
    player.start(speech)
    while player.parts is not None:
        player.update()
        sleep(5)


def forward():
    """Zprávy od auta vypíše počítači i se silou signálu v dBm."""
    while True:
        got = radio.receive_full()
        if got is None:
            return
        data, strength, _ = got
        if data[:2] == b"WT" and len(data) == 2 + struct.calcsize(REPORT):
            print("WT", strength, *struct.unpack(REPORT, data[2:]), sep=",")


SUN = Image("90909:09990:99999:09990:90909")
TALK = Image("00900:00900:90909:09990:00900")

radio.config(group=GROUP, power=7, length=251)
radio.on()

if PLAY_HERE:
    from vysilacka import player    # stejný přehrávač jako v autě

# Paměť na nahrávku se zabere hned, později by nemusela být volná
blocks = []
gc.collect()
while len(blocks) < BLOCKS_MAX and gc.mem_free() > MEMORY_FREE:
    blocks.append(array("h", bytes(2 * BLOCK)))
    gc.collect()
places = [address(block) for block in blocks]

mode = OFF
click = None        # kdy přišel první stisk A, čeká se na druhý
stopped = -DOUBLE_TIME      # kdy A naposled zastavilo auto
since = None        # od kdy se při jízdě drží B
ignore = False      # B zůstalo držené z jízdy
number = 0          # číslo nahrávky, auto podle něj pozná novou
hello = 0           # kdy se má počítači zase ohlásit

while True:
    now = running_time()
    if button_a.was_pressed():
        since = None
        if mode != OFF:
            mode = OFF          # zastavit hned, druhý rychlý stisk už nic nespustí
            stopped = now
        elif click is not None:
            mode = LIGHT
            click = None
        elif now - stopped >= DOUBLE_TIME:
            click = now
    if click is not None and now - click >= DOUBLE_TIME:
        mode = DRIVE            # druhý stisk nepřišel
        click = None

    down = button_b.is_pressed()
    turbo = False
    if button_b.was_pressed():
        if mode == DRIVE:
            since = running_time()
        elif mode == LIGHT:
            mode = BACK
    if since is not None:
        turbo = running_time() - since >= HOLD_TIME
        if not down:
            if not turbo:
                mode = BACK
            since = None
            turbo = False

    if mode == OFF and down and not ignore and click is None:
        count = record()
        display.show(Image.MUSIC_QUAVER if PLAY_HERE else Image.ARROW_N)
        if count > 8:       # kratší než čtvrt vteřiny je jen ťuknutí
            number = (number + 1) % 256
            (play_voice if PLAY_HERE else send_voice)(Speech(count, number))
        while button_b.is_pressed():
            sleep(20)
        down = False
        button_b.was_pressed()
    ignore = down and (ignore or mode != OFF)       # B držené už od jízdy nenahrává

    speed = turn = 0
    if mode == DRIVE:
        speed = tilt(-accelerometer.get_y(), 100 if turbo else SPEED)
        turn = tilt(accelerometer.get_x(), TURN)
        picture = Image("00000:00000:00300:00000:00000")
        picture.set_pixel(dot(turn), dot(-speed), 9)
    else:
        picture = {BACK: Image.HOUSE, LIGHT: SUN}.get(mode, Image.NO)
    display.show(picture)

    horn = 1 if pin_logo.is_touched() else 0
    radio.send("WB,{},{},{},{}".format(speed, turn, horn, mode))
    forward()
    if running_time() >= hello:         # ať počítač ovladač pozná, i když auto mlčí
        hello = running_time() + 1000
        print("WO", mode, sep=",")
    sleep(50)
