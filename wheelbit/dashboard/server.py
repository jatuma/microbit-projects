"""Dashboard auta Wheel:bit: vzdálenost, natočení a poloha auta vůči startu v prohlížeči.

Použití (ze složky repozitáře):
  .venv/bin/python wheelbit/dashboard/server.py                  živě, ovladač je připojený přes USB
  .venv/bin/python wheelbit/dashboard/server.py --prehraj X.csv  přehraje uloženou jízdu
  .venv/bin/python wheelbit/dashboard/server.py --ukazka         vymyšlená jízda, bez micro:bitů
Další volby: --port 8024, --bez-prohlizece

Stránka je dostupná jen z tohoto počítače. Každá jízda se uloží do build/jizdy.
Konec: Ctrl+C.
"""
import argparse
import csv
import json
import math
import os
import queue
import random
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DRIVES = os.path.join(HERE, "..", "..", "build", "jizdy")
MICROBIT = (0x0D28, 0x0204)     # USB označení micro:bitu
# Pořadí čísel v řádku "WT," z ovladače: signál a pak zpráva auta (REPORT v auto/main.py)
FIELDS = ("signal", "number", "mode", "time", "x", "y", "heading", "forward", "back", "left", "right",
          "field", "shake", "peak", "ax", "ay", "az", "flags", "scale_forward", "scale_back")
OFF, DRIVE, BACK = 0, 1, 2
HISTORY_MAX = 20000


class Hub:
    """Drží poslední jízdu, ukládá ji a rozesílá otevřeným stránkám."""

    def __init__(self, source, folder=None):
        self.lock = threading.Lock()
        self.clients = []
        self.history = []
        self.link = {"source": source, "controller": source != "usb"}
        self.folder = folder        # None = neukládat
        self.file = None

    def join(self):
        client = queue.Queue(1000)
        with self.lock:
            client.put({"link": self.link, "history": self.history[:]})
            self.clients.append(client)
        return client

    def leave(self, client):
        with self.lock:
            if client in self.clients:
                self.clients.remove(client)

    def tell(self, message):
        for client in self.clients[:]:
            try:
                client.put_nowait(message)
            except queue.Full:
                self.clients.remove(client)     # stránka nečte, sama se připojí znovu

    def connected(self, controller):
        with self.lock:
            if self.link["controller"] != controller:
                self.link = dict(self.link, controller=controller)
                self.tell({"link": self.link})
                if not controller:
                    self.close()

    def add(self, sample):
        with self.lock:
            before = self.history[-1] if self.history else None
            # nová jízda: zapnuté řízení, nebo se auto restartovalo
            if before and (before["mode"] == OFF != sample["mode"] or sample["time"] < before["time"]):
                self.history.clear()
                self.close()
                self.tell({"history": []})
            if len(self.history) > 1 and sample["mode"] == OFF == self.history[-1]["mode"]:
                self.history.pop()      # po konci jízdy stačí poslední stav
            self.history.append(sample)
            del self.history[:-HISTORY_MAX]
            self.tell({"sample": sample})
            self.save(sample)

    def save(self, sample):
        if self.folder is None:
            return
        if sample["mode"] == OFF:
            self.close()
            return
        if self.file is None:
            os.makedirs(self.folder, exist_ok=True)
            name = os.path.join(self.folder, time.strftime("%Y-%m-%d_%H-%M-%S.csv"))
            self.file = open(name, "a", newline="", encoding="utf-8")
            csv.writer(self.file).writerow(FIELDS)
            print("Ukládám jízdu:", os.path.normpath(name))
        csv.writer(self.file).writerow([sample[f] for f in FIELDS])
        self.file.flush()

    def close(self):
        if self.file:
            self.file.close()
            self.file = None


def parse(values):
    """Z textových čísel udělá záznam, nebo vrátí None."""
    try:
        numbers = [int(v) for v in values]
    except ValueError:
        return None
    return dict(zip(FIELDS, numbers)) if len(numbers) == len(FIELDS) else None


class Usb:
    """Najde mezi připojenými micro:bity ovladač a čte jeho řádky."""

    def __init__(self, hub):
        self.hub = hub
        self.lock = threading.Lock()
        self.open = set()
        self.controller = None      # port, na kterém se ozval ovladač

    def run(self):
        from serial.tools import list_ports
        while True:
            for port in list_ports.comports():
                with self.lock:
                    if (port.vid, port.pid) != MICROBIT or port.device in self.open or self.controller:
                        continue
                    self.open.add(port.device)
                threading.Thread(target=self.read, args=(port.device,), daemon=True).start()
            time.sleep(1)

    def read(self, device):
        import serial
        try:
            with serial.Serial(device, 115200, timeout=0.5) as link:
                rest = b""
                while self.controller in (None, device):
                    rest += link.read(link.in_waiting or 1)
                    *lines, rest = rest.split(b"\n")
                    for line in lines:
                        self.line(device, line.decode("ascii", "replace").strip())
                    rest = rest[-1000:]
        except (OSError, serial.SerialException):
            time.sleep(1)       # odpojený, nebo ho má otevřený jiný program
        finally:
            with self.lock:
                self.open.discard(device)
                if self.controller == device:
                    self.controller = None
                    self.hub.connected(False)
                    print("Ovladač odpojen.")

    def line(self, device, text):
        kind, *values = text.split(",")
        if kind not in ("WO", "WT"):
            return
        if self.controller is None:
            self.controller = device
            self.hub.connected(True)
            print("Ovladač nalezen:", device)
        sample = parse(values) if kind == "WT" else None
        if sample:
            self.hub.add(sample)


def replay(hub, name):
    """Přehraje uloženou jízdu stejně rychle, jak se jela."""
    with open(name, newline="", encoding="utf-8") as f:
        samples = [parse([row.get(field) or "" for field in FIELDS]) for row in csv.DictReader(f)]
    before = None
    for sample in filter(None, samples):
        if before is not None:
            time.sleep(max(0, min(sample["time"] - before, 2000)) / 1000)
        before = sample["time"]
        hub.add(sample)
    print("Záznam skončil.")


def demo(hub):
    """Dokola vymýšlí jízdu tam a zpátky."""
    noise = random.Random(1)
    clock = 0
    while True:
        x = y = heading = forward = back = 0.0
        way = [(OFF, 0, 0)] * 10 + [(DRIVE, 60, 0)] * 40 + [(DRIVE, 60, 9)] * 9 + [(DRIVE, 60, 0)] * 35
        way += [(DRIVE, -60, 0)] * 10 + [(DRIVE, 60, -5)] * 14 + [(DRIVE, 60, 0)] * 20 + [(DRIVE, 0, 0)] * 5
        way += [(BACK, 0, 20)] * 9 + [(BACK, 60, 0)] * 20 + [(BACK, 60, 5)] * 14 + [(BACK, 60, 0)] * 30
        way += [(BACK, 60, -9)] * 9 + [(BACK, 60, 0)] * 34 + [(BACK, 0, 0)] * 15
        for i, (mode, speed, turn) in enumerate(way):
            clock += 200
            heading += turn + noise.gauss(0, 0.6)
            go = speed / 100 * 0.27 * 0.2
            forward, back = forward + max(go, 0), back + max(-go, 0)
            x += go * math.sin(math.radians(heading))
            y += go * math.cos(math.radians(heading))
            hit = i == 93
            moving = speed or turn
            far = math.hypot(x, y)
            hub.add(dict(zip(FIELDS, (
                round(-45 - 12 * math.log2(1 + far * 2) + noise.gauss(0, 2)), i % 256, mode, clock,
                round(x * 1000), round(y * 1000), round(((heading + 180) % 360 - 180) * 10),
                round(forward * 1000), round(back * 1000), speed + turn, speed - turn,
                round(180 + noise.gauss(0, 4)), round(abs(noise.gauss(180 if moving else 15, 8))),
                2500 if hit else round(abs(noise.gauss(150 if moving else 10, 8))), 0, 0, -1000,
                3 + 4 * (not moving), 100, 100))))
            time.sleep(0.2)


class Page(BaseHTTPRequestHandler):
    hub = None

    def do_GET(self):
        if self.path == "/":
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/data":
            self.stream()
        else:
            self.send_error(404)

    def stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        client = self.hub.join()
        try:
            while True:
                try:
                    message = "data: " + json.dumps(client.get(timeout=5)) + "\n\n"
                except queue.Empty:
                    if client not in self.hub.clients:
                        return
                    message = ": ticho\n\n"
                self.wfile.write(message.encode())
                self.wfile.flush()
        except OSError:
            pass            # stránku někdo zavřel
        finally:
            self.hub.leave(client)

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description="Dashboard auta Wheel:bit")
    parser.add_argument("--prehraj", metavar="SOUBOR", help="přehraje uloženou jízdu z build/jizdy")
    parser.add_argument("--ukazka", action="store_true", help="vymyšlená jízda, bez micro:bitů")
    parser.add_argument("--port", type=int, default=8024)
    parser.add_argument("--bez-prohlizece", action="store_true", help="stránku sám neotevře")
    options = parser.parse_args()

    if options.ukazka:
        hub = Hub("ukazka")
        work = lambda: demo(hub)
    elif options.prehraj:
        if not os.path.isfile(options.prehraj):
            parser.error("soubor {} neexistuje".format(options.prehraj))
        hub = Hub("zaznam")
        work = lambda: replay(hub, options.prehraj)
    else:
        try:
            import serial  # noqa: F401
        except ImportError:
            parser.error("chybí pyserial, nainstalujte ho: .venv/bin/pip install pyserial")
        hub = Hub("usb", DRIVES)
        work = Usb(hub).run
    Page.hub = hub
    ThreadingHTTPServer.daemon_threads = True
    try:
        server = ThreadingHTTPServer(("127.0.0.1", options.port), Page)
    except OSError:
        parser.error("port {} je obsazený, zkuste --port {}".format(options.port, options.port + 1))
    threading.Thread(target=work, daemon=True).start()
    address = "http://127.0.0.1:{}/".format(options.port)
    print("Dashboard běží na", address, "(konec Ctrl+C)")
    if not options.bez_prohlizece:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
