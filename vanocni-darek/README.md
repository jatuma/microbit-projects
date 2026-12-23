# Vánoční dárek

První program po rozbalení micro:bitu: vánoční pozdrav a menu se 4 režimy, které využívají tlačítka, dotykové logo, akcelerometr, mikrofon a reproduktor. Vše česky s vlastním písmem s háčky a čárkami.

- [main.py](main.py) je zdrojový kód s komentáři.
- [NAVOD.md](NAVOD.md) je návod pro obdarované (k vytištění).

## Úpravy

- **Pozdrav:** konstanta `GREETING` v `main.py`. Používejte velká písmena; povolené znaky jsou ve slovníku `FONT`.
- **Rychlost textu:** `TEXT_DELAY` (ms na jeden sloupec, výchozí 120). Větší číslo znamená pomalejší text.
- **Mazlíček:** `GROW_2` a `GROW_3` (kolik srdíček je potřeba k růstu), `WISH_GAP` (pauza mezi přáními v ms), `SAD_AFTER` (za jak dlouho zesmutní). Postup se ukládá na desce do `zajic.txt`.

## Kontrola

```powershell
python -X utf8 tools/fontcheck.py main.py
```

Vypíše `MISSING: []`, pokud má každý znak v textech programu svůj glyf, a ukáže náhled písma.

```powershell
python -X utf8 tools/pettest.py main.py --ukaz
```

Projde mazlíčka na PC se simulovanými tlačítky a senzory (na konci musí být `DONE`) a vypíše jeho obličeje. Zvuk a citlivost senzorů neověří.

[tools/smoketest.py](tools/smoketest.py) se spouští přímo na desce. Postup je popsaný v jeho hlavičce.

Nahrání na desku je popsané v [hlavním README](../README.md).
