# Wheel:bit - přehrávání řeči v AUTĚ (micro:bit V2, MicroPython)
#
# Druhá část programu auto/main.py, do micro:bitu patří vedle něj.

from microbit import running_time
from array import array
import gc
import machine
import micropython

LOUD = 3.5          # hlasitost řeči 1 až 6, větší = hlasitější, ale chraplavější
VOICE_WAIT = 250    # ms bez dalšího paketu, než přehraje i neúplnou řeč
VOICE_PACKET = 229  # délka paketu: 5 bajtů hlavička a 224 vzorků, stejně jako v ovladači

# Řeč hraje přímo přes PWM3 čipu nRF52833, adresy jsou z jeho dokumentace.
# audio.play mezi vzorky kreslí jen úsečky: hraje slaběji a přidává syčení.
PWM = 0x4002D000
PWM_ON = PWM + 0x500
SOUND_PWM = 0x40021000      # PWM1, přes ni hraje MicroPython (houkačka)
CHUNKS = 24         # zásoba zvuku: 24 kousků po 4,1 ms, tak dlouho smí trvat zbytek programu
# Filtr, který z každého vzorku udělá čtyři. Druhá polovina je zrcadlová.
FILTER = (-3, -6, -7, 2, 21, 39, 39, 3, -65, -132, -144, -49, 170, 471, 764, 944)


class Voice:
    """Skládá řeč z paketů b"WV", číslo nahrávky, počet, pořadí, vzorky.

    Opakované pakety se nekopírují, ať se při přehrávání nemusí uklízet paměť.
    """

    def __init__(self):
        self.number = None
        self.parts = None       # None = na nic se nečeká
        self.time = 0           # čas posledního paketu

    def add(self, data):
        now = running_time()
        count = data[3]
        if data[2] != self.number or now - self.time > 1000:
            player.stop()
            self.number = data[2]
            self.parts = None   # nejdřív uvolnit paměť
            gc.collect()
            self.parts = [None] * count
        self.time = now
        if self.parts is not None and data[4] < len(self.parts):
            if self.parts[data[4]] is None:
                self.parts[data[4]] = bytes(data)

    def update(self):
        """Když je řeč celá, nebo už nic nechodí, začne ji přehrávat."""
        if self.parts is None:
            return
        missing = self.parts.count(None)
        if missing and running_time() - self.time < VOICE_WAIT:
            return
        parts = self.parts
        self.parts = None
        if missing * 2 < len(parts):
            gc.collect()
            player.start(parts)


class Player:
    """Přehrává řeč dokola z paměti ring, kterou update() doplňuje o kus napřed."""

    def __init__(self):
        self.ring = bytearray(CHUNKS * 256)     # 16bitové hodnoty, plní je expand()
        self.place = address(self.ring)
        self.taps = array("i", [round(2 * LOUD * v) for v in FILTER + tuple(reversed(FILTER))])
        self.past = bytearray(40)           # 8 minulých vzorků a 32 nových
        self.quiet = bytes([128] * VOICE_PACKET)
        self.parts = None                   # None = nehraje
        self.next = 0                       # kousek, který se má připravit
        self.begin = 0

    def start(self, parts):
        self.stop()
        self.parts = parts
        self.next = 0
        for _ in range(2):
            shift(self.past, self.quiet, 5)
        self.fill(CHUNKS - 1)
        mem = machine.mem32
        self.sound = mem[SOUND_PWM + 0x500]
        mem[SOUND_PWM + 0x500] = 0          # na jednom pinu smí být jen jedna PWM
        mem[0x50000700] = 0x303             # reproduktor je na P0.00, silný výstup
        mem[PWM_ON] = 0
        mem[PWM + 0x560] = 0
        mem[PWM + 0x504] = 0
        mem[PWM + 0x508] = 512              # 16 MHz / 512 = 31 250 vzorků za vteřinu
        mem[PWM + 0x50C] = 0
        mem[PWM + 0x510] = 0
        mem[PWM + 0x514] = 60000            # první a druhá půlka paměti pořád dokola
        mem[PWM + 0x200] = 4
        for reg, place in ((0x520, self.place), (0x540, self.place + CHUNKS * 128)):
            mem[PWM + reg] = place
            mem[PWM + reg + 4] = CHUNKS * 64
            mem[PWM + reg + 8] = 0
            mem[PWM + reg + 12] = 0
        mem[PWM_ON] = 1
        mem[PWM + 8] = 1
        self.begin = running_time()

    def fill(self, end):
        """Připraví kousky až po end. Ztracený paket a konec řeči nahradí ticho."""
        while self.next < end:
            n = self.next
            part = self.parts[n // 7] if n < 7 * len(self.parts) else None
            shift(self.past, part or self.quiet, 5 + n % 7 * 32)
            expand(self.place + n % CHUNKS * 256, self.past, self.taps)
            self.next = n + 1

    def update(self):
        if self.parts is None:
            return
        now = (running_time() - self.begin) * 125 // 512    # kousek, který právě hraje
        if now > 7 * len(self.parts):
            self.stop()
            return
        self.next = max(self.next, now + 1)     # nestihlo se: přeskočit, ať řeč drží čas
        self.fill(now + CHUNKS - 1)

    def stop(self):
        if self.parts is None:
            return
        self.parts = None
        mem = machine.mem32
        mem[PWM + 4] = 1
        mem[PWM_ON] = 0
        mem[PWM + 0x560] = -1
        if self.sound:                      # vrátit reproduktor MicroPythonu
            mem[SOUND_PWM + 0x500] = 1
            mem[SOUND_PWM + 8] = 1


@micropython.asm_thumb
def address(r0):
    """Adresa dat v paměti, PWM si je čte sama."""
    mov(r0, r0)


@micropython.asm_thumb
def shift(r0, r1, r2):
    """V r0 posune posledních 8 bajtů na začátek a za ně zkopíruje 32 bajtů z r1 od pozice r2."""
    ldr(r4, [r0, 32])
    str(r4, [r0, 0])
    ldr(r4, [r0, 36])
    str(r4, [r0, 4])
    add(r1, r1, r2)
    mov(r3, 8)
    label(NEXT)
    ldr(r4, [r1, 0])
    str(r4, [r0, 8])
    add(r0, 4)
    add(r1, 4)
    sub(r3, 1)
    bne(NEXT)


@micropython.asm_thumb
def expand(r0, r1, r2):
    """Z 32 vzorků v r1 (před nimi je 8 minulých) spočítá filtrem r2 128 hodnot 0 až 512 do r0."""
    add(r1, 1)
    mov(r3, 128)
    label(NEXT)
    mov(r4, 0)
    mov(r5, 8)
    add(r1, 8)
    label(TAP)
    sub(r1, 1)
    ldrb(r6, [r1, 0])
    sub(r6, 128)
    ldr(r7, [r2, 0])
    mul(r6, r7)
    add(r4, r4, r6)
    add(r2, 16)
    sub(r5, 1)
    bne(TAP)
    sub(r2, 124)        # další ze čtyř hodnot: filtr o jedno místo dál
    asr(r4, r4, 10)
    mov(r5, 255)
    add(r5, 1)
    add(r4, r4, r5)
    cmp(r4, 0)
    bge(LOW)
    mov(r4, 0)
    label(LOW)
    add(r5, r5, r5)
    cmp(r4, r5)
    ble(HIGH)
    mov(r4, r5)
    label(HIGH)
    strh(r4, [r0, 0])
    add(r0, 2)
    sub(r3, 1)
    mov(r5, 3)
    and_(r5, r3)
    cmp(r5, 0)
    bne(SAME)
    add(r1, 1)
    sub(r2, 16)
    label(SAME)
    cmp(r3, 0)
    bne(NEXT)


# Velký kus paměti hned na začátku, dokud je volná vcelku
gc.collect()
player = Player()
voice = Voice()
