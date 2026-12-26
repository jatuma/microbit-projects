# Wheel:bit – auto na dálkové ovládání

Programy pro stavebnici MakeKit Wheel:bit a dva micro:bity V2. Jeden je v autě, druhý slouží jako ovladač.

- [auto/main.py](auto/main.py), [auto/hledani.py](auto/hledani.py), [auto/rozhled.py](auto/rozhled.py) a [auto/vysilacka.py](auto/vysilacka.py) patří do micro:bitu v autě, vždy všechny čtyři.
- [ovladac/main.py](ovladac/main.py) patří do druhého micro:bitu.
- [dashboard/server.py](dashboard/server.py) běží na počítači a ukazuje, kde auto je (níže).

## Nahrání

Micro:bit má na programy jen asi 20 KB, proto se nejdřív zmenší: zmizí komentáře a zkrátí se názvy. Ze složky repozitáře:

```powershell
python -X utf8 wheelbit/tools/zmensi.py
```

Pak pro každou desku zvlášť:

1. Připojte micro:bit k počítači přes USB.
2. Otevřete <https://python.microbit.org> v Chromu nebo Edge a přetáhněte do něj oba soubory ze složky `build/ovladac`, do auta všechny čtyři soubory ze složky `build/auto`. Když se editor zeptá, `main.py` nahraďte a ostatní přidejte jako další soubory.
3. Klikněte na *Send to micro:bit*. Pokud se tím v autě smaže nastavení kompasu, nastavte ho znovu (níže).

Při nahrávání přes sériovou linku (`ufs`, Thonny) desku potom restartujte tlačítkem na zadní straně. Po měkkém restartu (Ctrl-D) může program ovladače skončit chybou `NameError`, protože firmware 2.1 si pamatuje starou paměť rádia. Po zapnutí nebo restartu tlačítkem se to nestává.

## První zkouška kol

Auto podložte, ať se kola točí ve vzduchu. Zapojte baterii a ovladač nechte vypnutý. Displej auta ukazuje spící obličej.

Stiskněte na autě **A**: levé kolo se má vteřinu točit dopředu. **B** udělá totéž s pravým kolem.
Dopředu znamená směr, kterým má auto jet; levá strana je při pohledu tímto směrem.

| Co se děje | Co upravit v `auto/main.py` |
|------------|-----------------------------|
| Točí se druhé kolo | prohodit `pin1` a `pin2` u `LEFT_PIN` a `RIGHT_PIN` |
| Levé / pravé kolo jede dozadu | obrátit znaménko u `LEFT_DIR` / `RIGHT_DIR` |
| Auto nejede rovně | nastavit kompas (níže), případně upravit `TRIM_FORWARD` nebo `TRIM_BACK` |
| Displej auta na baterii nesvítí, přes USB ano | nic v programu: nabít baterii, zkontrolovat její konektor (červený vodič u nápisu *Red*) a dotáhnout šroubky a matičky u **3V** a **GND** |
| Kola se nehýbou vůbec | nabitá a zapojená baterie, oranžový vodič serv nahoře, dotažené matičky na micro:bitu |

**Zapojení na zelené desce WonderKit:** serva patří do bočních konektorů *Servo/LED* P1 (vlevo) a P2 (vpravo), oranžový vodič nahoru. Konektory M1 a M2 nechte volné, sdílejí s P1 a P2 stejné piny. Když bliká červené světlo, je potřeba nabít baterii. Po ježdění baterii odpojte, deska nemá vypínač. Podrobnosti jsou v [návodu výrobce](https://www.makekit.no/wp-content/uploads/2023/03/wonderkit-green-board-maker-kit.pdf).

Starší modrá deska se podle návodu výrobce ovládá jinak a tento program na ní fungovat nebude.

## Rovná jízda podle kompasu

Když ovladač zatáčení nenařizuje, auto si zapamatuje směr a odchylky samo dorovnává. Při zatáčení se oprava směru vypne a po něm auto drží nový směr.

**Nastavení kompasu:** je potřeba při první jízdě a po přestavbě auta nebo přesunutí baterie.

1. Postavte auto na podlahu dál od počítače a velkých kovových věcí. Ovladač nechte vypnutý, nebo na něm vypněte jízdu.
2. Dotkněte se **loga** na autě. Po odpočtu se auto 8 vteřin otáčí na místě.
3. Fajfka znamená uloženo, i po vypnutí. Křížek znamená, že se měření nepovedlo a platí předchozí nastavení.

Tlačítko A nebo B otáčení zastaví. Blízko železa (topení, kovový nábytek, železo v podlaze) může auto trochu uhýbat. Při silném rušení se kompas nepoužije a zůstane jen základní oprava.

- **Uhýbá i s kompasem:** `TRIM_FORWARD` a `TRIM_BACK` v `auto/main.py`. Menší číslo stáčí doleva, větší doprava.
- **Kličkuje:** zmenšete `KP`, třeba na 0.5.

## Ovládání

Ovladač držte vodorovně, displejem nahoru, zlatým logem od sebe.

| Ovladač | Auto |
|---------|------|
| **A** | zapne / vypne jízdu (křížek na displeji = vypnuto). Zapne se po 0,4 vteřiny, ovladač čeká na druhý stisk |
| dvakrát rychle **A** při vypnuté jízdě | auto samo jede za světlem ([níže](#jízda-za-světlem)) |
| naklonění dopředu, dozadu | jede dopředu, dozadu |
| naklonění do stran | zatáčí, bez jízdy se točí na místě |
| držet **B** při zapnuté jízdě | turbo (naskočí po 0,4 vteřiny) |
| krátce **B** při zapnuté jízdě | řízení skončí a auto se samo vrátí (níže) |
| **A** při návratu | návrat hned zastaví |
| držet **B** při vypnuté jízdě | nahrává řeč, po puštění ji přehraje ovladač, nebo auto ([níže](#vysílačka)) |
| dotyk **loga** | houká |

Když auto půl vteřiny neslyší ovladač, samo zastaví a usne.

## Návrat na start

Start je místo, kde jste na ovladači zapnuli jízdu tlačítkem **A**. Po krátkém stisku **B** auto půl vteřiny stojí, otočí se podle kompasu o 180 stupňů a popředu projede celou trasu zpátky. Úseky, které jelo dozadu, projede zase dozadu. Ovladač i auto při tom ukazují domeček, v cíli auto ukáže fajfku. Zůstane tam otočené opačně, než vyjíždělo.

- **Zastavení:** tlačítko **A** na ovladači. Auto překážky nevidí, takže ho při návratu hlídejte.
- **Další jízda:** po návratu stiskněte **A** (křížek) a znovu **A**. Tím začíná nový start.
- **Křížek na autě:** do 8 vteřin se nedokázalo otočit, třeba o něco drhne nebo je v místě silné rušení.
- **Ztráta signálu:** auto zastaví. Po obnovení spojení ve vracení pokračuje.
- **Dlouhá jízda:** auto si pamatuje poslední 3 minuty pohybu, stání se nepočítá. Z delší jízdy se vrátí jen o tento úsek.

Návrat je přibližný. Směr auto hlídá kompasem, ujetou vzdálenost ale jen odhaduje, protože nemá snímače otáček. Čím delší trasa a víc zatáček, tím větší odchylka. Když auto během jízdy do něčeho narazí, prokluzuje nebo ho přenesete rukou, vrátí se jinam.

**Vrací se šikmo vedle:** nastavte znovu kompas (výše) přímo v místnosti, kde jezdíte. Otočka je na jeho přesnost citlivá. Bez nastaveného kompasu se auto neotáčí a trasu couvá, což je méně přesné.

**Směr sedí, ale vzdálenost ne:** upravte `RETURN_LENGTH` v `auto/main.py`. Když start přejede, zmenšete ho třeba na 90, když nedojede, zvětšete na 110.

## Dashboard: kde je auto

Stránka v prohlížeči ukazuje živě vzdálenost auta od startu, kterým směrem auto leží, jeho natočení, mapu projeté cesty a údaje z čidel. Ze složky repozitáře:

```bash
.venv/bin/python wheelbit/dashboard/server.py
```

1. Připojte ovladač k počítači přes USB. Program ho najde sám, i když je připojené i auto. Při spuštění se ovladač restartuje, takže má jízdu vypnutou.
2. Postavte auto na zem a tlačítkem **A** zapněte jízdu. Tohle místo je start a směr, kterým auto míří, je na mapě nahoře.
3. Jezděte. Kde je ovladač, na tom nezáleží, vše se počítá od startu. Nový start uděláte vypnutím a zapnutím jízdy.

Každá jízda se uloží do `build/jizdy`. Přehraje se volbou `--prehraj build/jizdy/SOUBOR.csv`. Volba `--ukazka` ukáže vymyšlenou jízdu bez micro:bitů. Stránka je dostupná jen z tohoto počítače. Zatímco dashboard běží, má ovladač obsazený, před nahráváním programu ho ukončete (Ctrl+C).

**Co je změřené a co odhad:** natočení měří kompas. Vzdálenost auto odhaduje z rychlosti kol, žádné čidlo ji neměří, takže chyba s délkou jízdy roste. Když auto prokluzuje, narazí nebo ho přenesete, poloha nesedí. Síla signálu ukazuje jen kvalitu spojení, do polohy se nepočítá. Upozornění *zadrhlo se*, *zvednuté* a křížek nárazu vycházejí z akcelerometru. Auto se i při běžné jízdě hodně chvěje, takže křížek ukáže jen prudký náraz, mírné ťuknutí ne. Citlivost mění `BUMP` v `dashboard/index.html`, ostatní meze jsou `STILL` a `LIFTED` v `auto/main.py`.

**Kalibrace vzdálenosti:** zapněte jízdu, ujeďte asi 2 metry rovně, zastavte a změřte dráhu metrem. Číslo napište na stránce do *Skutečně ujeto*. Stránka spočítá `SCALE_FORWARD`, to přepište v `auto/main.py` a program nahrajte do auta. Totéž zopakujte pozpátku pro `SCALE_BACK`.

## Vysílačka

1. Na ovladači vypněte jízdu tlačítkem **A** (na displeji je křížek).
2. Podržte **B**. Až se ukáže mikrofon, mluvte zblízka k ovladači, nejvýš 2,3 vteřiny (3, když řeč přehrává auto).
3. Pusťte **B**. Displej ukáže notu a ovladač řeč přehraje. Dokud hraje, nedá se jezdit.

Aby řeč přehrálo auto, nastavte v `ovladac/main.py` `PLAY_HERE = False` a program nahrajte znovu. Displej pak místo noty ukáže šipku a řeč se odešle. Jakmile šipka zmizí, dá se zase jezdit, i když auto ještě mluví.

Houkačka řeč přeruší. Zvuk je ostrý, protože malý reproduktor hraje hlavně vysoké tóny a ovladač je proto zesiluje. Místa, kde nikdo nemluví, ovladač ztiší. Přenos není šifrovaný. Do obou desek nahrajte vždy stejně novou verzi programu, jinak auto nepojede nebo řeč bude tichá či přebuzená.

- **Řeč je tichá nebo chraplavá:** upravte `LOUD` v `auto/vysilacka.py` (1 až 6, jde i 2.5) a soubor nahrajte do desky, která řeč přehrává. Větší je hlasitější, menší čistší.
- **V tichu je slyšet moc šumu:** zvětšete `QUIET` v ovladači.
- **Nahrávka je kratší:** ovladači nestačí paměť, délku si podle ní sám zkrátí.

MicroPython 2.1 nahrávání nepodporuje, proto ovladač čte mikrofon přímo přes AD převodník čipu. Funguje to jen na micro:bitu V2.

## Úpravy

- **Rychlost a zatáčení:** `SPEED` a `TURN` v ovladači (v procentech).
- **Citlivost naklonění:** `TILT_MIN` a `TILT_MAX` v ovladači.
- **Víc aut najednou:** každá dvojice potřebuje vlastní `GROUP` (0 až 255), v autě i ovladači stejné.

## Kontrola na PC

```powershell
python -X utf8 tools/jizda.py
python -X utf8 tools/svetlo.py
```

Stejně jde vyzkoušet i zmenšený program, stačí na konec příkazu připsat `../build`.

Pustí programy se simulovanými senzory a rádiem (na konci musí být `DONE`). Porovná také odhad polohy s polohou modelu auta. Skutečná serva, rádio ani mikrofon neověří.

## Jízda za světlem

Auto najde nejsilnější světlo v okolí a jede za ním. Potřebuje k tomu fotorezistor, zbytek programu funguje i bez něj.

**Zapojení:** modul s fotorezistorem (ElecFreaks Octopus Photocell). Nejdřív odpojte baterii i USB. Vodiče patří pod matičky na micro:bitu, dotýkat se smí jen své matičky:

| Modul | micro:bit |
|-------|-----------|
| GND | **GND** |
| VCC | **3V** |
| Signal (S) | **0** |

VCC nezapojujte na `+` konektoru *Servo/LED P0*. Může tam být napětí baterie a signál by pak mohl micro:bit poškodit. V konektorech P0 a M0 nesmí být nic jiného.

Čidlo dejte dopředu, vodorovně, bez výhledu na displej. Krátká trubička z černého papíru kolem něj pomůže poznat směr.

**Ovládání** z ovladače:

| Tlačítko | Co auto udělá |
|----------|---------------|
| dvakrát rychle **A** při vypnuté jízdě | tady je start: rozhlédne se a jede za světlem, ovladač ukazuje sluníčko |
| **B** | otočí se a stejnou cestou se vrátí na start |
| **A** | hned zastaví, i při návratu |

Tlačítka na autě při tom nefungují. Po zastavení je jízda vypnutá: jedno **A** zapne řízení, dvě **A** nové hledání.

Auto se nejdřív otočí jednou doprava a jednou doleva a porovná světlo ve 24 směrech. Displej při tom ukazuje, kolik světla vidí. K nejsvětlejšímu směru pak jede, mírně kývá do stran a směr opravuje. U světla zastaví a usměje se, a když se světlo vzdálí, rozhlédne se znovu. Smutný obličej znamená, že světlo nenašlo, za 5 vteřin to zkusí znovu.

**Zkouška čidla:** při rozhlížení má světýlek přibývat směrem ke světlu. Když jich naopak ubývá, nastavte `LIGHT_DIR = -1`. Když se nemění, zkontrolujte vodiče a matičky.

Směr i návrat hlídá kompas. Musí být nastavený (dotyk loga na autě, [výše](#rovná-jízda-podle-kompasu)), na startu si ho auto samo zpřesní. Bez nastavení jede oblouky a na start couvá.

Ujetou vzdálenost nic neměří, návrat je proto jen přibližný. Překážky auto nevidí. Slabá lampa blízko může být pro čidlo jasnější než silná daleko.

| Co se děje | Co upravit v `auto/hledani.py` |
|------------|------------|
| Světlo nenajde | zmenšit `CONTRAST` v `auto/rozhled.py` |
| Jede i tam, kde žádné světlo není | zvětšit `CONTRAST` v `auto/rozhled.py` |
| Zastaví moc daleko od světla | zvětšit `NEAR` |
| Nezastaví a narazí | zmenšit `NEAR` |
| Míří vedle světla | nasadit trubičku |
| Při návratu přejede start / nedojede | zmenšit / zvětšit `RETURN_LENGTH` v `auto/main.py` |
| Křížek hned po zapnutí | v autě chybí `hledani.py` nebo `rozhled.py` |

Posledních pět rozhlédnutí zůstane v autě v souboru `svetlo.txt`: šum, směr světla ve stupních a jas ve 24 směrech.

## Měření kompasu (pokus)

[kompas/main.py](kompas/main.py) je dočasný program pro auto. Zjišťuje, jestli kompas přes rušení od motorů pozná, že auto uhýbá. K běžnému ježdění ani k nastavení kompasu není potřeba. Ovladač nechte vypnutý, displej ukazuje otazník.

1. Auto podložte, ať se kola točí ve vzduchu, a stiskněte **A**. Po odpočtu se kola 14 vteřin různě točí.
2. Auto postavte na podlahu, kolem asi 2 metry volno a žádný velký kov, a stiskněte **B**. Auto se 8 vteřin otáčí na místě, pak popojede dopředu a zpátky.
3. Po každém měření počkejte na fajfku. Tlačítko během měření auto zastaví a nic neuloží.

Z desky se pak stáhnou soubory `a.csv` a `b.csv` a vyhodnotí na počítači. Zpátky na ježdění je potřeba znovu nahrát `auto/main.py`.

```powershell
.venv\Scripts\ufs get a.csv build/a.csv
.venv\Scripts\ufs get b.csv build/b.csv
python -X utf8 wheelbit/tools/kompas.py build/a.csv build/b.csv
```
