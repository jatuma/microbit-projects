# micro:bit projekty

Sbírka programů pro [BBC micro:bit V2](https://microbit.org) v MicroPythonu.
Každý projekt má vlastní složku.

| Projekt | Popis |
|---------|-------|
| [vanocni-darek](vanocni-darek/) | Vánoční program na rozbalení: menu se 4 režimy (Vánoce, Mazlíček, Vločky, Náhoda), vlastní české písmo s diakritikou. |
| [wheelbit](wheelbit/) | Auto MakeKit Wheel:bit na dálkové ovládání: program pro auto a pro ovladač z druhého micro:bitu (řízení nakláněním, návrat na start, jízda za světlem, vysílačka) a dashboard s polohou auta v počítači. |

## Společné nástroje

- [tools/minify.py](tools/minify.py) zmenší program (bez komentářů, menší odsazení), aby se vešel do ~20 KB souborového systému micro:bitu.

## Jak nahrát program na micro:bit

1. **Firmware MicroPython** (jednorázově): stáhněte `.hex` z [micropython-microbit-v2 releases](https://github.com/microbit-foundation/micropython-microbit-v2/releases) a zkopírujte ho na disk `MICROBIT`.
2. **Nástroje na PC:**

   ```powershell
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```

3. **Zmenšit a nahrát** (příklad pro `vanocni-darek`):

   ```powershell
   python -X utf8 tools/minify.py vanocni-darek/main.py build/main.py
   .venv\Scripts\ufs put build/main.py main.py
   ```

   Pokud na desce už běží program, `ufs` se někdy nepřipojí. Pomůže ho přerušit přes sériovou linku (115200 Bd, Ctrl-C), třeba v Thonny nebo PuTTY.
4. Restartujte micro:bit tlačítkem na zadní straně.

Jednodušší cesta bez instalace: otevřete <https://python.microbit.org>, načtěte `main.py` a klikněte na *Send to micro:bit* (velké programy ale editor nemusí pojmout).

## Nový projekt

Vytvořte novou složku s `main.py` (a případně `README.md`) a přidejte řádek do tabulky výše.
