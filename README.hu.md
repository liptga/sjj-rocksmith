# sjj-rocksmith

[English](README.md) | **Magyar** | [Deutsch](README.de.md)

Az „Énekeljünk örömmel Jehovának” énekeskönyv énekei → MusicXML → Rocksmith 2014 CDLC: minden énekhez többféle szóló-,
ritmus- és basszusgitár-arrangement (mindegyikből több változat) és ének, kézzel tappolt hangkezdetekkel a
felvételekhez szinkronizálva. Maga a program szabadon terjeszthető; az általa letöltött énekeskönyv-anyag és minden,
ami ebből készül, csak személyes használatra való.

## Mire van szükség?

| | Minimum | Ajánlott |
|---|---|---|
| Operációs rendszer | Windows 10 vagy 11, 64 bites | Windows 11 |
| Processzor | 4 mag | 6 vagy több mag |
| Memória | 8 GB | 16 GB vagy több |
| Szabad lemezhely | 12 GB (Minimum csomag) | 45 GB (mind a 17 csomag), SSD-n |
| Videokártya | nem kell | NVIDIA kártya: gyorsítja a basszussávok kinyerését |
| Internet | a telepítéshez és a letöltésekhez | |
| Játék | Rocksmith 2014 Remastered, egyéni DLC-kre felkészítve (lásd „A Rocksmith felkészítése az egyéni DLC-kre”) | |

**Helyigény és idő.** Mind a 164 ének mind a 17 csomaggal (2788 `.psarc` fájl) egy nyelven **37 GB**, és **80 percig**
készült egy Intel Core i5-12400F, 32 GB RAM, NVIDIA GTX 1050 Ti gépen. Ebből 39 perc a basszussávok kinyerése, ami
videokártya nélkül több óra. Az első telepítés és a letöltések ezen felül kb. 7 percig tartottak, ez az
internetkapcsolattól függ.

**A hely és az idő az énekek és a csomagok számától függ, mindkettő csökkenthető:**

- **Kevesebb ének:** a dalok listájában egyenként kiválaszthatod, melyik énekek készüljenek el.
- **Kevesebb csomag:** a „⚙ Packages” ablak **Minimum** gombja énekenként egyetlen csomagot hagy meg, az alap szóló-,
  ritmus- és basszusváltozattal. Így mind a 164 ének kb. **8 GB**, és a hosszú basszussáv-kinyerés, vagyis a Demucs sem
  kell hozzá.
- Később bármikor bővíthetsz: a következő START csak a hiányzó fájlokat készíti el.

Egy új programverzió mindent újra elkészít egy új mappába. A régi `data/V<verzió>/` mappát törölheted, ha már nem kell.

## Mit állít elő a program

![Mit tartalmaz a program, és mit állít elő a saját gépeden](docs/overview.hu.png)

A release zip csak a program kódját és a kézzel készült tap fájlokat tartalmazza (hangkezdési időpontok, se zene, se
szöveg). Az énekeskönyv PDF-et, a kiadványfájlt és a felvételeket mindenki maga tölti le a jw.org-ról, és ezekből a
saját gépén készülnek el a kották és a Rocksmith-fájlok (a diagram forrása:
[`docs/overview.hu.puml`](docs/overview.hu.puml)). Az énekeskönyv EPUB-ja adja a megénekelt sorok szövegét; a „Fallback Web
Page Reader” csak azoknak a kevés éneknek olvassa be a szövegét a nyilvános jw.org oldalukról, amelyeket az EPUB nem
tartalmaz, vagy hibás sortöréssel közöl.

**Képek az ablakokról.** A program minden ablakáról van egy feliratozott kép (HTML fájl: böngészőben kell megnyitni,
a GitHub csak a forrását mutatja; vidd az egeret a piros számokra, vagy kattints rájuk) és egy oldal, amely elmondja,
mit csinálnak a részei (a képen a program angol feliratai látszanak, a magyarázatok magyarok):

* a személyes használati megállapodás: [feliratozott kép](https://liptga.github.io/sjj-rocksmith/docs/wireframe-agreement.hu.html), [mit csinálnak a részei](docs/wireframe-agreement.hu.md);
* a főablak: [feliratozott kép](https://liptga.github.io/sjj-rocksmith/docs/wireframe-main.hu.html), [mit csinálnak a részei](docs/wireframe-main.hu.md);
* a tapablak és a tap kalibráció: [feliratozott kép](https://liptga.github.io/sjj-rocksmith/docs/wireframe-tapping.hu.html), [mit csinálnak a részei](docs/wireframe-tapping.hu.md);
* a csomagszerkesztő: [feliratozott kép](https://liptga.github.io/sjj-rocksmith/docs/package-editor-wireframe.hu.html), [mit csinálnak a részei](docs/package-editor-wireframe.hu.md);
* [az alapértelmezett csomagok és hangzásaik](https://liptga.github.io/sjj-rocksmith/docs/default-packages.hu.html) (a programmal érkező csomagok részletesen).

## Jogi nyilatkozat

- **Nincs kapcsolatban a jw.org-gal.** Ennek a szoftvernek jogilag nincs köze a jw.org-hoz, sem általában Jehova
  Tanúihoz. A jw.org semmilyen felelősséggel nem tartozik a programért vagy az általa előállított fájlokért.
- **A fejlesztőről.** A fejlesztő Jehova Tanúja és szoftverfejlesztő, de az ebben a projektben használt technológiák
  nem a szakterülete.
- **Vibe coding.** A projekt teljes egészében Claude Code-dal készült (MI-támogatott „vibe coding”): a kódot a
  fejlesztő irányításával a mesterséges intelligencia írta, nem kézzel készült.

## Licenc

[PolyForm Noncommercial License 1.0.0, kiegészítő feltételekkel](LICENSE.hu.md): bármilyen nem kereskedelmi
célra szabadon használható, módosítható és továbbadható; kereskedelmi célra nem. A tap fájlokra nem vonatkozik: azok
közkincsek (CC0 1.0). A jw.org-ról letöltött anyag, a
generált fájlok és a játékból készült felvételek nem terjeszthetők. **Ez kifejezetten a CustomsForge-ra is vonatkozik: a
generált DLC-fájlokat (`.psarc`) oda sem szabad feltölteni, és ott sem szabad megosztani**, ahogy más, egyéni dalokat
gyűjtő oldalon sem. Aki a kódot olyasmiben adja tovább, ami jw.org
anyaggal dolgozik, annak ezt szintén ki kell mondania. A kóddal felhasznált minden más jogvédett műért a felhasználó
felel. A program minden indításkor megmutatja ugyanezeket
a feltételeket (és egy linket a teljes licencre).

## Letöltés

Töltsd le az `sjj-rocksmith-<verzió>.zip` fájlt a [legfrissebb kiadásból](https://github.com/liptga/sjj-rocksmith/releases/latest)
(ne a „Source code” csomagokat),
csomagold ki bárhová, és kattints duplán a `start.cmd` fájlra (lásd „Használat”). Mi változott az egyes kiadásokban:
[`CHANGELOG.md`](CHANGELOG.md). A kicsomagolt mappában ez a szöveg `README.html`-ként (`README.hu.html`,
`README.de.html`) van meg, böngészőben megnyitható; a zipben minden dokumentum HTML oldal a Markdown fájl helyett, és a
hivatkozásai internet nélkül is működnek.

## A Rocksmith felkészítése az egyéni DLC-kre

Az elkészült énekek egyéni DLC-k (custom DLC, CDLC). A Rocksmith 2014 Remastered ilyen fájlokat magától nem tölt be:
előbb képessé kell tenni a fogadásukra. **Ennek a lépéseit mindenkinek el kell végeznie a saját gépén**, különben az énekek
nem jelennek meg a játékban. A program ezt nem végzi el helyetted. A rendszeredhez (PC vagy Mac) való, aktuális leírást a
[CustomsForge](https://customsforge.com/) oldalán keresd meg. Az oldalt csak a leírásokhoz és az eszközökhöz használd: a
generált DLC-fájlokat ott sem szabad megosztani (lásd „Licenc”).

## Bemeneti anyag (nincs a repositoryban)

A kották és a felvételek szerzői jogvédelem alatt állnak, ezért nem részei a repositorynak (a `data/` és a
hangfájlok a `.gitignore`-ban vannak). Mindenki maga tölti le őket a jw.org-ról:

| Fájl | Hol |
|---|---|
| az énekeskönyv PDF-je nyelvenként (angolul a nagybetűs kiadás) | `data/sjjls_H.pdf`, `sjjls_E.pdf`, `sjjls_X.pdf` |
| az énekek felvételei MP3-ban (`sjjm_H_###.mp3`, a magyar felvételek, lásd „Melyik felvétel”) | `data/mp3/` (`python tools/download_mp3.py`) |
| JW Library kiadványfájl (a lead sheetek SVG kottagrafikája és az énekek címei) | `data/jwpub/sjj_H.jwpub`, `sjj_E.jwpub`, `sjj_X.jwpub` (automatikusan letöltődik, `sjj_config.json`: `jwpub.<lang>.url`) |
| minden énekelt sor pontos nyomtatott szövege (a daloskönyv EPUB-jából, nyelvenként egyszeri letöltés) | `data/mp3/sjjm_<lang>_NNN_text.json` (a `text` lépés írja a `data/epub/sjj_<lang>.epub`-ból; `sjj_config.json`: `text`) |
| ugyanez a szöveg azoknak a kevés éneknek, amelyeket az EPUB nem tartalmaz, vagy hibás sortöréssel közöl (a „Fallback Web Page Reader”: az ének nyilvános jw.org oldaláról olvassa, egyenként) | ugyanaz a `data/mp3/sjjm_<lang>_NNN_text.json` (`sjj_config.json`: `text.page_songs`, és az EPUB-ból hiányzó énekek) |
| tap fájlok: egy ének minden hangkezdetére egy tap | `data/mp3/sjjm_H_NNN_marks.txt` (a programmal együtt jön, lásd „Tappolás”; ezek a kis szövegfájlok a repositoryban vannak, a mellettük levő hash és ütésfeszesség fájlokkal együtt) |
| minden felvétel ütésfeszessége (0-100: mennyire feszes / pattogós az ütem) | `data/mp3/sjjm_H_NNN_beat.json` (a programmal együtt jön, lásd „Ütésfeszesség”) |

## Programverzió és a generált fájlok

A program saját verziója egy egyszerű `VERSION` fájlban van a repository gyökerében (az ablak címsora mutatja). Mindaz, amit
a program *előállít* - szemben azzal, amit letölt (a PDF, a jwpub, a felvételek), vagy amit kézzel készítesz (a tap
fájlok) -, nem közvetlenül a `data/` alá, hanem a `data/V<verzió>/` alá kerül: a MusicXML, a tanult
glifaszótárak, a Rocksmith-szólamok, a tap-hibakereső oldalak, az Android APK és az elkészült `.psarc` csomagok
(amelyek fájlnevében szintén ott a verzió, a `_p` utótag előtt: `<név>_V<verzió>_p.psarc` - a Rocksmith csak azt a
PC-s csomagot listázza, amelynek neve `_p.psarc`-ra végződik). A főablak címsora is mutatja a verziót. A `VERSION`
megemelése érintetlenül hagyja egy korábbi verzió generált fájljait, és az alábbi lépések mind újra, friss kimenetet
készítenek az új verzió mappájába; a `make_all.py` és az `sjj_gui.py` mindig csak az *aktuális* verzió mappájában
nézi meg, mi van már kész.

## Hogyan működik

1. **Kotta**: a PDF egy Sibelius-export; a `tools/sjj_extract.py` kiolvassa a kottafont glifáit és a vektoros
   vonalakat (képfelismerés nélkül), és MusicXML-t ír (`data/V<verzió>/musicxml_<lang>`). A `tools/validate.py` és
   az integrációs teszt a PDF-fel veti össze.
   Ugyanez a kotta a **JW Library kiadványból** is kiolvasható: annak SVG-i (`tools/svg_score.py`) ugyanazok az
   oldalgrafikák, csak a szöveg körvonalakká alakítva, így egy glifát a körvonala alakja azonosít (egy szótár,
   `data/V<verzió>/svg_glyphs.json`, amelyet a PDF-ekből tanul: `python tools/svg_score.py learn`), és utána ugyanaz
   a kinyerő fut rajta (`python tools/svg_score.py extract data/jwpub/sjj_H.jwpub -o out --jobs 4`). Az 1-151.
   énekeknél az eredménynek mindhárom kiadásban egyeznie kell a PDF-es úttal (`tests/test_integration_svg.py`).
2. **Szöveg**: a daloskönyv EPUB-jában (`sjj_<lang>.epub`, a jw.org letöltésre kínálja) minden énekelt sor pontos nyomtatott szövege megvan (a `text` lépés nyelvenként egyszer letölti, és énekenként gyorsítótárazza a sorokat; az EPUB-ból hiányzó néhány éneket, a magyar 159-164-et, valamint a magyar 35-öt, amelynek EPUB-beli sortörése eltér a nyomtatott dalétól, a nyilvános oldaluk adja, `text.page_songs` konfiguráció). A
   `tools/jwpub_paragraph_notes.py` minden sort a kotta hangjaihoz rendel
   (`data/V<verzió>/rs/<lang>/NNN/NNN_paragraph_notes.json`); ugyanez az egyeztetés a kinyerés minőségellenőrzése is.
3. **Időzítés**: minden ének hangkezdeteit fül alapján tappolták (különálló hangkezdetenként egy tap, az éneklés
   sorrendjében; a tap fájlok a programmal együtt jönnek). A tapok soronként a hangokhoz rendelődnek, a kósza tapokat
   a szomszédaikból javítja a program, és az előadás ütésrácsa pontosan átmegy minden tappolt hangon
   (`sjjrs/taps.py`, `tap_fix.py`, `tapsync.py`).
4. **Szólamok**: szóló-, ritmus-, egyszerű ritmus-, basszus- és ének-XML a Rocksmithhez, a hang, ellenőrző fájlok
   (`tools/sjj_rs.py`); csomagok a `tools/build_dlc.py`-jal.

Hogy miért tappolt az időzítés, és miért nem a hangból becsült (chroma DTW, karaoke-videó, neurális hangfelismerés és
így tovább): lásd `docs/technicalDecisions.md`, amely mindent rögzít, amit kipróbáltunk.

## Gyors kezdés: minden egy paranccsal

**Windows-ablak (`start.cmd`)**: ellenőrzi a Pythont, telepíti a csomagokat, és megnyitja a `tools/sjj_gui.py`-t
([az ablak feliratozott képe](https://liptga.github.io/sjj-rocksmith/docs/wireframe-main.hu.html), [mit csinálnak a részei](docs/wireframe-main.hu.md)).
A bal oldala fentről lefelé:

* személyes használati megállapodás (minden indításkor; a Windows nyelvén nyílik meg, ha az magyar vagy német, különben angolul, és egy legördülő lista váltja az angol, magyar és német között; [feliratozott kép](https://liptga.github.io/sjj-rocksmith/docs/wireframe-agreement.hu.html),
  [mit csinálnak a részei](docs/wireframe-agreement.hu.md));
* **Requirements**: Wwise, .NET SDK, Git, Smart App Control (minimális verziók, egy infóablak telepítési segítséggel -
  kattintható linkek, parancsonként egy Copy gomb - és egy helyválasztó); opcionális sorok egy Java 17-21 JDK-hoz és
  az Android SDK 36-hez, amelyekre csak az Android tap app építéséhez van szükség; és egy opcionális sor a Demucs-Pythonhoz (lásd lent);
  amíg hiányzik valami, amit telepíteni tud, egy **Install missing...** gomb (`tools/install_requirements.py`) felsorolja,
  mit honnan töltene le, a kötelező tételeket és a Demucsot bepipálja, és a bepipáltakat magától telepíti (a lenti lista);
* **Language** (a három egy sorban; mindegyik mellett ✔ vagy ✘ mutatja, le vannak-e töltve az erőforrásai - vidd fölé az egeret);
* **Download resources** (PDF, JW Library fájl, felvételek, énekszövegek) és mellette a **Generate Arrangement Preview**: csak újraigazítja a kijelölt énekeket a tapjaikból, és újraépíti az arrangement-előnézeteket
  (`make_all.py --to-step align`), a lassú ellenőrzések és a csomagolás nélkül - hogy tapjavítás után rögtön újra
  meg lehessen hallgatni;
* **⚙ Packages**: a csomagszerkesztő (lásd lent: „Színek”), mellette a **Package for** PC / Mac jelölőnégyzetek, alatta a
  **Short-scale bass** jelölőnégyzet;
* **START** (a teljes `make_all.py` a kijelölt énekekre) és **Open Rocksmith folder**; a START és a Generate Check
  Track akkor aktív, ha minden erőforrás le van töltve, és legalább egy ének ki van jelölve;
* **Playing Arrangement Preview**: lejátszó szünettel, folytatással és tekeréssel annak a sornak az arrangement-előnézetéhez,
  amelynek lejátszás ikonjára kattintottál; a legördülő listájával ugyanott egy másik feldolgozás előnézetére
  lehet váltani. A felvételt és a szólamot (metronóm + szintetizált hangszer) együtt játssza le, mindkettőt saját
  hangerővel (0 - 100 %, megjegyzi): halkítsd le a felvételt, hogy jobban halld a feldolgozást.

A jobb oldali énekliszta (minden második sora csíkozott) fejlécében egy háromállapotú jelölőnégyzet van (mind / egyik
sem / részleges) a kijelölő gombok helyett, és az oszlopai: **Tap File** (✔ / ✘; egy kattintás megnyitja a
tapablakot, lásd „Tappolás”), **Play**, **#**, beállított csomagonként egy **csomag**oszlop (alapból Blue / Orange / Yellow / Red / Purple / Brown / Green / Teal / White / Lavender / Khaki / Olive / Pink / Mint / Coral / Lime / Slate: színes négyzet ott, ahol az éneknek megvan az adott csomagja; egy kattintásra egy ablak mutatja, hogyan
készült az egyes szólam - Lead, Bonus Lead, Rhythm, Bonus Rhythm, Bass, Bonus Bass, Vocal), Title, **Arrangements** (`N*név`), Status, Problems
és **Debug** (az ének saját tap-hibakereső oldala). Az az ének, amelynek tap fájlja a szólamai elkészülte után
megváltozott (az `sjj_rs.py` a tap fájl sha256-ját az `NNN_report.json`-ban tárolja, `sjjrs/taphash.py`), még el
nem készültként látszik. A lista alatt az **Export zip** / **Import zip** viszi át a tap fájlokat az Android appba és
vissza; a mellettük lévő **Build** gomb építi meg az Android tap appot (lásd „Tappolás”; ha már megvan, a felirata
**Show**). Alul a konzol mutatja a naplót; a fölötte lévő folyamatjelző
mutatja az éppen futó lépést, a teljes munka százalékát, az eltelt időt és a hátralévő idő durva becslését. Minden, ami a
konzolon megjelenik, időponttal együtt a `data/logs/` mappába is bekerül (indításonként egy fájl, a legújabb 20 marad meg):
ha valami gond van, a legújabb fájlt csatold a hibajelentéshez. A saját mappád útvonala helyett `~` áll benne. A `start.cmd --cli 136 12-20` ablak nélkül futtatja a `make_all.py`-t.

Egy friss Windows-gépen (Python 3.11+; ha a `start.cmd` nem talál ilyet, felajánlja, hogy wingettel feltelepíti a
Python 3.14-et, és ha a winget is hiányzik, azt is; előbb kiírja, milyen parancsokat futtatna). Az ablak Requirements doboza mindegyiket ellenőrzi, és az info ikonja alatt ugyanezeket a lépéseket
mutatja. Az **Install missing...** gombja mindezt magától elvégzi (a `python tools/install_requirements.py --list`
ugyanezt írja ki): wingettel a .NET-et, a Gitet, a Visual C++ futtatókörnyezeteket, a JDK-t és a Python 3.11-et; a DirectX 9 futtatókörnyezetet a Microsofttól; az Android
SDK-t a Google-től, Android Studio nélkül (a bepipálásával elfogadod az Android SDK licencét); a Demucs venvet. Csak
maga a Wwise (a licence miatt; a letöltőoldalakat megnyitja) marad kézi. Magára a DLC Builderre nincs szükség: a csomagok a forrásból lefordított könyvtáraival épülnek (lásd „A csomagok
kötegelt építése”).

1. Kézzel nem kell semmit telepíteni: a `start.cmd` maga hozza létre a saját Python-környezetét (a `.venv` mappa), és abba
   telepíti a csomagokat (néhány száz megabájt, egyszer; újra csak ha a `requirements.txt` változik). A `.venv` mappa
   törlése tiszta újratelepítést kényszerít ki. Aki közvetlenül futtatja a szkripteket (`python tools/...`, a tesztek), az
   továbbra is `pip install -r requirements.txt`-tel telepít egy tetszőleges Pythonba.
2. Telepítsd a .NET 10 SDK-t (10.0.402 vagy újabb): `winget install Microsoft.DotNet.SDK.10`
   (vagy a https://dotnet.microsoft.com/download/dotnet/10.0 telepítőjével).
3. Telepítsd a Gitet: `winget install Git.Git` (vagy https://git-scm.com/download/win); az első futás ezzel klónozza a
   Rocksmith2014.NET-et.
4. Telepítsd a Wwise 2021.1-es vagy újabb, legfeljebb 2023-as verzióját (amelyeket a DLC Builder támogat; a
   2021.1.0.7575-tel kipróbálva). A Rocksmith hangkonverziója ezt használja. Sem a Wwise-nak, sem a launcherének nincs
   winget-csomagja:
   1. előbb a Wwise-hoz szükséges Visual C++ futtatókörnyezetek, ezeket a launcher nem telepíti:
      `winget install Microsoft.VCRedist.2013.x64 Microsoft.VCRedist.2013.x86 Microsoft.VCRedist.2015+.x64`
      (a szintén szükséges .NET Framework 4 a Windows 10 és 11 része), és a 2010. júniusi DirectX 9 futtatókörnyezet
      (a Wwise-nak kell a `d3dx9_43.dll`-je, ami a Windowsban nincs benne; a `Microsoft.DirectX` winget-csomag nem
      telepíti): töltsd le a
      https://download.microsoft.com/download/8/4/A/84A35BF1-DAFE-4AE8-82AF-AD2AE20B6B14/directx_Jun2010_redist.exe
      fájlt, futtasd, csomagold ki egy üres mappába, és ott futtasd a `DXSETUP.exe`-t;
   2. az Audiokinetic Launcher a https://www.audiokinetic.com/download/ oldalról (ingyenes fiók kell hozzá), benne a Wwise
      (a Windowsos szerkesztőprogram); vagy fiók nélkül a CustomsForge Ignition „DLC Builder bundle”-je (Wwise
      2021.1.0.7575), https://ignition4.customsforge.com/tools/wwise (nem az Audiokinetictől van; az Audiokinetic licencét
      az oldalon fogadod el);
   3. indítsd el egyszer a Wwise-t.
5. Opcionális, csak az Android tap app építéséhez: Java 17-21 JDK (`winget install Microsoft.OpenJDK.17`, vagy Eclipse
   Temurin 17 a https://adoptium.net oldalról) és az Android SDK az „Android 16.0 (API 36)” platformmal és az „Android SDK
   Build-Tools 36”-tal (Android Studio, https://developer.android.com/studio: indítsd el egyszer, majd More Actions > SDK
   Manager).
6. Opcionális, csak a felvétel basszus-szólamaihoz: a Demucs venv (lásd lent az „Ütésfeszesség” bekezdést).
7. `python tools/make_all.py` (minden ének tap fájlja a programmal együtt jön; a „Tappolás” leírja, hogyan lehet
   egyet kijavítani)

Az **Intelligens alkalmazásvezérlés** (Smart App Control, Windows 11; néhány frissen telepített gépen be van kapcsolva)
nem lehet *Be* állásban: minden olyan programot és DLL-t letilt, amely nincs aláírva, és a Microsoft felhője sem ismeri,
a folyamat pedig ilyeneket futtat. A `tools/RsBuild`-et a `setup` lépés a saját gépeden fordítja le (aláíratlan, és
pontosan ezt a fájlt senki más nem futtatja, így sosem lesz „ismert”), és a Wwise sincs aláírva;
bekapcsolt Intelligens alkalmazásvezérléssel a `setup` / `build` lépés elbukik. Windows biztonság > Alkalmazás- és
böngészővezérlés > Intelligens alkalmazásvezérlés beállításai: a *Kiértékelés* még semmit sem tilt le, a *Be* igen;
válaszd a *Ki* állást. A régebbi Windows 11 verziókon csak a Windows újratelepítésével kapcsolható vissza. Az ablak
**Requirements** dobozában van egy Smart App Control sor: piros, amíg be van kapcsolva.

A `make_all.py` beolvassa az `sjj_config.json`-t, és a magyar kiadásra sorban elvégzi a következőket (minden lépés
kimarad, ha az eredménye már megvan, így a futás megszakítható és megismételhető):

| Lépés | Mit | Eredmény |
|---|---|---|
| `setup` | ellenőrzi a Python-csomagokat, a .NET SDK-t, a Wwise-t; a `data/rs2014net/` mappába klónozza a Rocksmith2014.NET-et; lefordítja a `tools/RsBuild`-et | |
| `pdf` | letölti az énekeskönyv PDF-et | `data/sjjls_H.pdf` |
| `jwpub` | letölti a JW Library kiadványt (a lead sheetek kottagrafikája, énekcímek) | `data/jwpub/sjj_H.jwpub` |
| `extract` | PDF-ből MusicXML | `data/V<verzió>/musicxml_H/` |
| `mp3` | letölti a 164 felvételt (151 ének + 13 lead sheet) és a sorjelzőket a jw.org média-API-jából | `data/mp3/` |
| `text` | kiolvassa minden ének nyomtatott sorait a nyelv EPUB-jából (egyszer tölti le; a néhány hiányzó ének a nyilvános oldaláról jön; gyorsítótárazva, a fájlok gitignore-oltak) | `data/mp3/sjjm_H_NNN_text.json` |
| `beat` | azon felvételek ütésfeszessége, amelyeknek nincs naprakész `_beat.json`-ja (kimarad, ha mind megvan - a programmal együtt jönnek) | `data/mp3/sjjm_H_NNN_beat.json` |
| `taps` | jelzi, mely énekeknek van tap fájlja (a többit a következő lépések kihagyják) | |
| `align` | a tapok alapján a felvételre illeszti a kottát; megírja a szóló / ritmus / egyszerű ritmus / basszus / ének XML-t, a hangot, az ellenőrző fájlokat; aztán a tap-hibakereső oldalakat (`tap_check.py`, egy ottani hiba csak figyelmeztet). A változatlan énekek kimaradnak; a csomagok módosítása után csak az új részek készülnek el | `data/V<verzió>/rs/H/NNN/`, `RESULTS.md`, `data/V<verzió>/tap_check/H/NNN/index.html` |
| `check` | szerkezeti ellenőrzés és a DLC Builder saját szólamellenőrzője minden generált szólamon | |
| `build` | `.rs2dlc` projektek és a Rocksmith-csomagok | `data/V<verzió>/dlc/H/*.psarc` |

Az elkészült csomagok nyelvenként egy mappába kerülnek, `data/V<verzió>/dlc/<lang>/` (a magyar kiadásnál
`dlc/H/`; config: `rocksmith.dlc_dir`), a fájlnevükben a program verziójával (`<név>_V<verzió>_p.psarc`);
másold innen az összes `.psarc` fájlt a Rocksmith 2014 `dlc` mappájába (a játéknak be kell tudnia tölteni az egyéni
DLC-ket, lásd „A Rocksmith felkészítése az egyéni DLC-kre”).
A csomagok a kiválasztott platformokra készülnek: PC (`_p.psarc`, alapértelmezett) és/vagy Mac (`_m.psarc`) - a ⚙ Packages gomb
melletti **Package for** jelölőnégyzetek (a START-hoz legalább egy kell), a `--platforms pc,mac` kapcsoló a `make_all.py` /
`build_dlc.py` parancsokon, vagy a `rocksmith.platforms` a `sjj_config.json`-ban. A Mac csomagokat a játékban nem próbáltuk ki. Alattuk egy további jelölőnégyzet, a **Short-scale bass** (alapból ki; `--bass-short-scale` a `make_all.py`-n, `rocksmith.bass_short_scale` a `sjj_config.json`-ban) a rövid skálájú basszusgitárnak való: a basszusszólamok fogásai ilyenkor olyan kézre készülnek, amely a 7. bund alatt is négy bundot ér el (hosszú menzúrán hármat), az ujjrendes szólamok (`bass_melody_expr`, `bass_arp`, `bass_walk_expr`, `bass_arp_expr`, `bass_arp_high`, `bass_arp_high_expr`) pedig ott bundonként egy ujjat írnak a Simandl-féle 1-2-4 helyett. Ez adja a magas arpeggiók (`bass_arp_high`, `bass_arp_high_expr`) bundhatárát is: rövid menzúrán 19, egyébként 21 bund. A jelölőnégyzet melletti ⓘ ikon mindezt elmagyarázza az ablakban (rámutatva súgóbuborék, kattintásra kis ablak).
Az a csomag, amely már ott van
ebben a mappában, és újabb a projektje fájljainál, nem épül újra (csomagonként dől el, így a csomagszerkesztőben tett
változtatás után csak a megváltozott csomagok épülnek újra). A build alatt zárd be a DLC Buildert.

    python tools/make_all.py 136 12-20                 # csak néhány ének
    python tools/make_all.py --from-step align         # egy lépéstől újra (--to-step is); a --force a letöltéseket / a kinyerést is újracsinálja
    python tools/make_all.py --lang H E                # több nyelv (lásd a lenti megjegyzést)

**Beállítások: `sjj_config.json`.** Az énekeskönyv PDF-ek (`scores`) és a JW Library fájlok (`jwpub`) linkjei, a
felvételeket listázó média-API (`recordings.api`), a Rocksmith2014.NET klón (`rocksmith`). A nem kötelező `rocksmith.jobs` megadja, hány dal készüljön
egyszerre (alapértelmezés: lásd lent a *Párhuzamosítás és futásidő* részt); csökkentsd, akár 1-ig, ha a gépből kifogy a memória vagy az
egyidejű buildek hibáznak. Ha egy letöltés nem sikerül, a szkript egy üzenettel áll meg, amely megnevezi a frissítendő bejegyzést (a
jw.org időnként megváltoztatja a fájlok linkjeit; az aktuálisak a `source_page`-ben megnevezett oldalakon vannak); a
kész fájlok megmaradnak, úgyhogy elég újra futtatni. Egy PDF kézzel is betehető a `data/` mappába.

**Párhuzamosítás és futásidő.** Minden eszköz, amely egyszerre több dalon vagy fájlon dolgozik (`sjj_rs.py`,
`tap_check.py`, a `.psarc` build, `beat_tightness.py`, `svg_score.py`, az értékelő eszközök), a folyamatok számát egyetlen
helyről veszi, a `config.default_jobs()`-ból: a `sjj_config.json` `rocksmith.jobs` beállításából, ha meg van adva;
különben a logikai processzorok száma x 1,5, de legfeljebb annyi, amennyit a még szabad memória megenged (folyamatonként
1000 MB: Windowson a szabad RAM + a lapozófájl, Linuxon / WSL-ben az elérhető RAM + a szabad swap; macOS-en a memóriát
nem ellenőrzi), és legalább 1. A parancssori `--jobs N` mindkettőt felülírja. Egy teljes futás (`make_all.py`, magyar
kiadás, mind a 164 ének, a 17 alapértelmezett csomag = 2788 `.psarc` fájl, a git-ben lévő beat fájlok, tiszta
`data/V<verzió>/`) **80 percig** tartott egy Intel Core i5-12400F (6 mag, 12 logikai processzor), 32 GB RAM és
NVIDIA GeForce GTX 1050 Ti (4 GB) gépen: 2 perc az előkészítés és a kották, 39 perc a felvételek basszussávjai (Demucs a
GPU-n), 27 perc az arrangementek és az előnézeteik, 5 perc az ellenőrzés és 7,5 perc a csomagok. (Az 1.7.0-s verzió egy
futásának naplójából mérve; a szükséges programok telepítése, 5 perc, és a letöltések, 2 perc, nincsenek benne.)

Megjegyzés az angolról: a `scores.E` a nagybetűs `sjjls_E.pdf` kiadásra mutat (csak ebben vannak gitárakkord-jelek,
amelyekre a kinyerőnek és a ritmusszólamoknak szükségük van); az alapértelmezett `languages` csak `["H"]` - vedd fel
oda az `"E"`-t (vagy a német `"X"`-et), vagy add meg a `--lang H E X` kapcsolót, ha a többi kiadást is el akarod
készíteni. A lead sheetek (152-164) azon tap fájljait, amelyek nem illenek pontosan egy másik kiadás hangjaira
(például a német 156-ban eggyel több hang van), a kottabeli pozíció alapján képezi le rá a program, és az éneket
„check”-nek jelöli. A tap fájlok minden kiadásnál a magyarok (lásd „Melyik felvétel”). Minden felvételnek van egy
hash fájlja, `data/mp3/sjjm_H_###.mp3.sha256` (ez a repositoryban van, az mp3-ak nem): ha egy mp3 valaha megváltozik,
az `sjj_rs.py`, a `tap_check.py` és a `download_mp3.py` figyelmeztet, hogy a tapok már nem biztos, hogy illenek rá
(`python tools/mp3_hashes.py --check`; az `--update` elfogad egy új felvételt, miután a tapokat újra ellenőrizték).

**Ütésfeszesség.** A `data/mp3/sjjm_H_NNN_beat.json` (a repositoryban van) azt értékeli 0-100 között, mennyire
feszes / pattogós egy felvétel üteme (`tools/beat_tightness.py`: két módszer, a librosa harmonikus/perkusszív
szétválasztása és a Demucs modell dobsávja; a pontszám a kettő közül a nagyobb). Puha, dob nélküli felvételeken a
tapok később jönnek, mint pattogósakon, ezért a tap-kalibráció használja. A fájl
tartalmazza az mp3 SHA-256-ját: ha egy felvétel megváltozik, a `make_all.py` `beat` lépése újra elemzi, ehhez pedig
Demucs kell (PyTorch, kb. 1 GB, nincs a `requirements.txt`-ben) egy saját venv-ben; ennek Pythonja az
`sjj_config.json` `beat.python` bejegyzése:

    py -3.11 -m venv .venv_demucs
    .venv_demucs/Scripts/python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
    .venv_demucs/Scripts/python -m pip install demucs librosa soundfile

NVIDIA kártyával a PyTorch CUDA-s változata kb. ötször gyorsabb: a második sorban `cpu` helyett `cu126` kell.
Enélkül a lépés ezekkel a sorokkal leáll, amíg valamelyik éneknek nincs naprakész beat-fájlja; az új `_beat.json` fájlokat
commitold.

Ugyanez a Demucs-futás megtartja a felvétel **basszussávját** is (`beat.bass_stem` az `sjj_config.json`-ban, alapból igaz;
`data/mp3/sjjm_H_NNN_bass.flac` + `.json`, gitignore-olt, sosem kerül a csomagba): ebből lesz a `bass_stem`, a
`rhythm_stembass`, a `bass_arp_expr` és a `bass_arp_high_expr` minden olyan énekben, amelynek nyomtatott basszusa belefér a basszusgitárra. Az a felvétel, amelynek a
beat-fájlja már naprakész, még egy csak-basszus futást kér (percnyi hangonként kb. 25 s CPU-n, az egész könyvre néhány óra,
egyszer). A venv nélkül, naprakészen nem tartott beat-fájl nélkül a lépés csak figyelmeztet a hiányzó sávokra és megy
tovább; azokból az énekekből csak ez a négy változat hiányzik. Az ablak Requirements dobozában van egy opcionális
**Demucs** sor (mit ad: a beat-fájlokat és a basszussávokat; nélküle: sáv nélküli énekek és nincs új beat-elemzés); az ott
választott Python az `SJJ_BEAT_PYTHON` környezeti változón át jut el a pipeline-hoz.

## Melyik felvétel

**Döntés (2026-11-03): egyelőre minden kiadáshoz a magyar felvételeket és a rajtuk készült tapokat használjuk.**
A felvételek *nem* azonosak minden nyelven, ahogy korábban feltételeztük. A jw.org média-API által közölt
hosszakat a magyarokkal összevetve: az angol felvételek 151-ből 138 énekben eltérnek (legfeljebb 5,5 s-mal,
általában 1-3 s-mal hosszabbak, pl. 1. ének: +1,65 s, 19. ének: +3,0 s), a németek 151-ből 39-ben (legfeljebb
2,5 s-mal; a 162. és a 164. ének az API szerinti hossz alapján egyenlő; a 164. magyar fájlja hosszabb, 330 s a 270 s
ellen, de a közös hanganyag azonos). A 162. és a 164. magyar felvételének nincsenek jelzői az API-ban: a
`jwpub_paragraph_notes.fallback_markers` az azonos hosszúságú angol vagy német felvételét használja (azt, amelyik
jobban illik a tap fájlhoz). Egyetlen fájlnak sincs két nyelven azonos ellenőrzőösszege. A tap fájlok a magyar
felvételen belüli abszolút időket tartalmaznak, így ha a felvételeket egy másik nyelvre cserélnénk, az 1-107. énekek
tapjai másodpercekkel elcsúsznának. Egy tap fájl ezért ahhoz a felvételhez tartozik, amelyen tappolták
(`sjjm_H_NNN`). Az Android app nyelvválasztója csak a címeket és a dalszöveget változtatja meg, a hangot soha. Egy
másik nyelv hangjára tappolt ének (pl. a 162. és a 164., a német szöveggel tappolva) csak azért használható, mert a
hossza egyenlő a magyaréval. Lehetséges későbbi változtatás: nyelvenként külön felvétel és tap fájl
(`sjjm_<lang>_NNN_marks.txt`); ehhez az énekeket minden nyelvre újra kell tappolni.

## Tappolás

Egy ének hangkezdeteit fül alapján, egyszer tappolják, és a `data/mp3/sjjm_H_NNN_marks.txt` tárolja
(tapenként `  N  mm:ss.mmm  (s.sss s)`). A szabályok:

* **különálló hangkezdetenként egy tap**, az éneklés sorrendjében, a teljes felvételen (minden versszak, minden
  refrén);
* az ugyanarra a pozícióra eső két szótag (egy összevont „s a”) egyetlen tap;
* a hangszeres bevezetőt vagy közjátékot nem kell tappolni;
* egy sorban egy fölösleges tapot a program magától kijavít (azt hagyja el, amelyik elrontja az időzítést); egy
  **hiányzó** tap hiba, amely megnevezi a sort, és az éneket újra kell tappolni.

Két eszköz:

* **PC**: a főablak (`start.cmd`) tapablaka: kattints egy ének **Tap File** oszlopában a ✔ / ✘ jelre
  ([a tap- és a kalibrációs ablak feliratozott képe](https://liptga.github.io/sjj-rocksmith/docs/wireframe-tapping.hu.html),
  [mit csinálnak a részei](docs/wireframe-tapping.hu.md)). A tapok nélküli
  ének az elejénél nyílik meg; a tapokkal rendelkező ének először rákérdez: **Continue** (2 s-mal az utolsó tap
  előtt), **Edit** (az elejénél), **Start over** vagy Cancel. Ez a telefon tapképernyője (spektrogram a zöld „most”
  vonallal, a tapok vonalakként, kattanás a korábbi tapoknál, a dalszöveg, egy tekerősáv, ugyanazok a szerkesztő
  gombok), kiegészítve egy **Speed** választóval. Lejátszás közben a **szóköz vagy egy egérkattintás** a képen egy tap
  (a hallható pozíció, a kimeneti késleltetést kompenzálva); megállítva húzással vagy az egérgörgővel lehet mozogni az
  énekben. Semmi nem mentődik automatikusan: a **Save** megírja a tap fájlt és bezárja az ablakot, a **◀ Back** / az
  Escape / a bezáró gomb mentés nélkül zárja be (ha valami változott, előtte rákérdez).
  **Tap-kalibráció** (minden hangkimeneten először): az első tapablak előtt egy olyan kimeneten (hangszóró,
  fejhallgató, Bluetooth-headset ...), amelynek még nincs kalibrációja, a kalibrációs ablak nyílik meg: négy rövid
  darab (kb. 4 perc), mindegyiket ugyanazon a tapképernyőn az elejétől végigtapolod: Play (vagy Space), és rögtön
  tapolhatsz; bármelyik darabot akárhányszor újrakezdheted a sorszám gombjával. Ha minden darab kész, megmutatja a tap-késésedet ms-ban (pozitív = a hang után tapolsz) a standard
  hibájával és a darabonkénti számokkal; a **Save** eltárolja az adott kimenethez a `data/tap_calibration.json`-ba
  (csak ha elég jó, különben **Repeat failing pieces**). A tapablak minden Play előtt ellenőrzi a kimenetet, és ha
  egy kalibráció nélküli kimenetre váltott, kalibrációt kér. A Tap File tipp melletti **Calibration** gomb listázza a
  tárolt kalibrációkat, és kalibrálja az aktuális kimenetet. **Minden tap korrigálva mentődik** annak a kimenetnek
  a kalibrációjával, amelyen készült (a tap fájlok a valódi hangkezdeteket tartalmazzák): ha a késésed egyértelműen
  függ attól, mennyire pattogós az ütem, akkor az ének saját értékével (ütemfeszességi pontszáma,
  `calibration/song_beat_scores.json`), különben a kimenet egyetlen késésével. Az ablak címe mutatja a használt
  korrekciót.
* **Android**: az `android/` egy kis app (`hu.sjj.tapmarker`, függőségek nélkül), amely letölti a felvételeket,
  bármilyen sebességgel lejátssza őket 0,1 és 1,0 között, kis késleltetéssel, az érintési eseményből veszi a tap
  idejét, elmenti a tap fájlt (megállításkor és a végén; egy meglévő fájlt újra betölt: folytatás az utolsó tap
  után, újrakezdés vagy szerkesztés: megállítva húzd az éneket, a vonal alatti tap 10/50 ms-mal elmozdítható, vagy
  törölhető, egyedül / az összes későbbivel / mind; lejátszás közben a korábbi tapok kattannak), és megosztja az
  összes tap fájl zipjét (az ablak **Export zip** / **Import zip** gombja a Tap File tipp mellett ugyanezt a zipet írja
  és olvassa a PC-n; az importálás előbb rákérdez, megmondva, hány tap fájlt ír felül). A nyelvválasztó (magyar /
  angol / német) az énekcímeket és a dalszöveget állítja be: a Download letölti az adott nyelv daloskönyv-EPUB-ját (egy fájl; a hiányzó énekeket az oldalukról olvassa, kb. 1 s különbséggel, és a hiányzó szöveget a dal megnyitásakor is letölti) és a
  bekezdésjelzőit, a tapképernyő pedig az előző, az aktuális és a következő nyomtatott bekezdést mutatja egy
  haladás- / tekerősáv fölött (a felvételek és a tap fájlok a magyarok maradnak). Az appban ugyanaz a **tap-kalibráció** van, mint a PC-n,
  hangkimenetenként (beépített hangszóró, vezetékes vagy Bluetooth-fejhallgató ...): az első TAP (full screen), vagy
  egy Play egy kalibráció nélküli kimeneten, a kalibrációs képernyőt nyitja meg ugyanazzal a négy darabbal; az
  eredményablak mutatja a tap-késést, a **Save** eltárolja az appban; a főképernyő **Calibration** gombja listázza a
  tárolt kalibrációkat, és újra kalibrál. A tapok korrigálva mentődnek, ugyanúgy, mint a PC-n (egy régebbi APK, amelynek
  Calibration listája nem írja, hogy "saved corrected", korrigálatlanul menti őket: azzal már ne tappelj). Fordítás: egy Java 17-21 JDK és az
  Android SDK 36 (az ablak Requirements dobozának opcionális sorai), aztán az énekliszta alatti „Android Tap app:” melletti **Build** gomb vagy
  `python tools/build_apk.py` (`JAVA_HOME` / `ANDROID_HOME` beállítva); az APK a
  `data/V<verzió>/apk/sjj_tap_marker_V<verzió>.apk`, programverziónként egyszer készül el (a `--force` újraépíti).

Tappolás után a **`python tools/tap_check.py N`** (vagy `--with-marks` minden tappolt énekre; a `make_all.py`
`align` lépése magától lefuttatja az általa igazított énekekre) megírja a `data/V<verzió>/tap_check/H/NNN/index.html`
oldalt (az ablak Debug linkje, angolul): a javított tapok, soronként egy hangtérkép, soronkénti mp3-szeletek és
arrangement-előnézetek a szintetizált dallammal és basszussal a felvétel fölött. A lap tetején lévő széles lejátszó minden
hangszerelés előnézetét is lejátssza a felvétellel együtt, külön hangerővel (a böngésző két külön lejátszót
használ, ezért néhány tíz ezredmásodpercet elcsúszhatnak egymáshoz képest; az ablak arrangement-előnézet-lejátszója
mintapontos). Hallgasd meg őket; a helyes tapok
változatlanul kerülnek az `sjj_rs.py`-ba.

Mennyire jó egy tap fájl? Az `sjj_rs.py` jelenti (`NNN_report.json`, `RESULTS.md`): hány tapot javított, egy
esetleges ritardandót a sor végén, és egy könnyű hangellenőrzést (a hangok a felvétel hangkezdeteire esnek? van-e
állandó, egytized másodperces vagy nagyobb eltolódás, azaz tappolási késleltetés?). Egy „check” állapotú éneket
érdemes meghallgatni.

**Kalibrációs anyag** (a tap-kalibrációhoz): a `calibration/` mappában
négy rövid darab van, amelyet a tap alkalmazások lejátszanak - mind közismert és közkincs: az SOS Morse-kódja,
Beethoven Für Elise-e (lassú, halk), az Örömóda (pergő kisdobbal) és egy Petzold-menüett -, mindegyik egy MP3 pontosan
ismert referencia tap fájllal (`cal_NN_<név>_marks.txt`), a lista `calibration.json` (cím, mit kell tappolni, tempó,
ütemfeszesség) és a források és licencek a `LICENSES.md`-ben. Mindez saját szintézis (semmi hang a jw.org-ról), és a
repóban van; a `python tools/make_calibration.py` bájtra pontosan újra előállítja (csak fejlesztéshez:
`pip install mido`, `pip install --no-deps tinysoundfont` és a GeneralUser GS SoundFont, lásd a modul docstringjét).

## Használat

**A szokásos út: az ablak.** Kattints duplán a `start.cmd` fájlra (vagy futtasd egy konzolból), és menj végig az
ablakon fentről lefelé (minden vezérlőt lásd a „Gyors kezdés” részben):

1. fogadd el a személyes használati megállapodást;
2. javítsd ki, amit a **Requirements** doboz pirossal jelöl (az ⓘ gombja megmondja, hogyan kell telepíteni);
3. válaszd ki a nyelvet (**Language**), és nyomd meg a **Download resources** gombot (egyszer; eltart egy darabig);
4. jelöld ki az énekeket, a **Package for** mellett (a ⚙ Packages gombnál) válaszd a PC-t és/vagy a Mace-t (legalább az egyik kell), és nyomd meg a **START** gombot, aztán az **Open Rocksmith folder** gombot, és másold a
   `.psarc` fájlokat a Rocksmith 2014 `dlc` mappájába.

Minden ének tap fájlja a programmal együtt jön, így semmit nem kell tappolni. Két opcionális lépés:

* **Egy ének pontatlannak bizonyul**: javítsd ki a tapjait a tapablakban (kattints a ✔ jelre a **Tap File**
  oszlopban, lásd „Tappolás”) vagy a telefonon (aztán **Import zip**). Ezt bárki megteheti; kérlek, küldd el a
  javítást a fejlesztőnek: nyomd meg az **Export zip** gombot, és csatold a zipet egy új issue-hoz a
  https://github.com/liptga/sjj-rocksmith/issues oldalon.
* **Az időzítés meghallgatása Rocksmith nélkül** (tapjavítás után vagy kíváncsiságból): jelöld ki az énekeket, nyomd
  meg a **Generate Arrangement Preview** gombot, aztán egy sor lejátszás ikonját: a felvétel a szintetizált szólamokkal (a lejátszó
  **Recording** és **Part** hangerejével).

**Parancssorból** (amit az ablak futtat, lépésről lépésre; fejlesztéshez és hibakereséshez):

    pip install -r requirements.txt                                      # egy beépített ffmpeg-et is tartalmaz (OGG/MP3 kódolás)
    python tools/sjj_extract.py data/sjjls_H.pdf -o data/V<version>/musicxml_H   # a kották kinyerése (Windows: set PYTHONUTF8=1)
    python tools/sjj_extract.py data/sjjls_E.pdf -o data/V<version>/musicxml_E   # angol kiadás
    python tools/sjj_extract.py data/sjjls_X.pdf -o data/V<version>/musicxml_X   # német kiadás
    python tools/validate.py data/sjjls_H.pdf data/V<version>/musicxml_H         # ellenőrzés a PDF-fel szemben
    python tools/compare_editions.py data/V<version>/musicxml_E data/V<version>/musicxml_H   # a kiadások hangról hangra való összevetése
    python tools/download_mp3.py                                         # az 1-164. énekek felvételei a data/mp3 mappába
    python tools/tap_check.py 24                                         # egy tappolt ének jelentése
    python tools/sjj_rs.py 24 1-23                                       # a tappolt énekek Rocksmith-fájljai (data/V<version>/rs/H/)
    python tools/sjj_rs.py --all --jobs 4                                # minden tapokkal rendelkező ének; a többit listázza
    python tools/check_rs.py data/V<version>/rs/H                        # a generált XML fájlok szerkezeti ellenőrzése
    python tools/build_dlc.py 24                                         # a kijelölt énekek Rocksmith-csomagjai (.psarc)

Windowson a magyar kinyeréshez `PYTHONUTF8=1` kell (a konzol kódolása miatt).

## Mit készít az `sjj_rs.py`

Minden tappolt énekhez, a `data/V<verzió>/rs/<lang>/<NNN>/` mappában (minden címben az ének száma áll elöl, pl.
`136 - <az ének címe>`):

| Fájl | Tartalom |
|---|---|
| `NNN_lead.xml` | szólógitár: a jobb kéz felső szólama (a dallam) |
| `NNN_rhythm.xml` | ritmusgitár a nyomtatott akkordokkal (perjeles akkordok, szeptimek, sus, add9 ...), ütésenként egy pengetés |
| `NNN_rhythm_simple.xml` | ritmusgitár egyszerű dúr / moll hármashangzatokkal; javasolja azt a kapót, amellyel az akkordok a legkönnyebbek |
| `NNN_rhythm_power.xml` | ritmusgitár power chordokkal (alaphang, kvint, oktáv) a nyomtatott akkordok alaphangjain, ütésenként egy pengetés |
| `NNN_rhythm_finger.xml` | ujjal pengetett ritmusgitár: a nyomtatott akkord (a `rhythm` kapójával) arpeggióként, a basszushúrral kezdve, a 4/4-es ütem 3. ütésén váltakozó basszussal |
| `NNN_bass.xml` | basszus egy oktávval lejjebb (a szokásos basszushangzás); a mély E alatti hangok egy oktávval feljebb kerülnek. Kimarad, ha a hangok több mint 30 %-át át kellene tenni |
| `NNN_bass_high.xml` | basszus, ahogy le van írva; a ritka mély E alatti hang egy oktávval feljebb kerül |
| `NNN_bass_chords_low.xml`, `NNN_bass_chords.xml` | mint a `bass` / `bass_high`, plusz a bal kéz kvintjei és oktávjai együtt megszólaltatva (csak ahol vannak ilyenek) |
| `NNN_bass_melody.xml` | a dallam (a jobb kéz felső szólama) basszusszólóként, olyan mélyen, ahogy a hangszerre még ráfér |
| `NNN_bass_melody_chords.xml` | ugyanez a dallam alatti kvintekkel és oktávokkal, amelyek a jobb kézben megvannak (csak ahol vannak ilyenek) |
| `NNN_bass_dropd.xml` | mint a `bass`, a mély húr D-re hangolva (csak ahol a drop D legalább két áttett hangot megspórol) |
| `NNN_bass_walk.xml` | az akkordjelekből készült basszusvonal: alaphang, kvint, alaphang, és az akkordváltás előtti utolsó ütésen a rávezető hang (egy félhanggal a következő alaphang előtt) |
| `NNN_bass_boomchick.xml` | kétütemes basszus az akkordjelekből: alaphang az 1., kvint a 3. ütésen, közte semmi (a boom-chick basszusfele; a kvint az alaphang alatt, ahol elfér; 3/4-ben csak az 1. ütés, ütemenként váltakozva alaphang és kvint) |
| `NNN_bass_arp.xml` | arpeggio basszus az akkordjelekből: az akkord ütésenként egy hangra bontva (4/4: alaphang, kvint, oktáv, kvint; 3/4: alaphang, kvint, oktáv; 6/8: nyolcadonként egy hang, alaphang, kvint, oktáv, a terc egy oktávval feljebb, oktáv, kvint), minden hang ujjrendjével |
| `NNN_bass_walk_expr.xml` | a `bass_walk`, ahogy egy játékos díszíti: ahol a következő akkord alaphangja egy-két lépésnyire van, a vezetőhang üteme két nyolcaddá vagy (hosszú szakaszváltás előtt) skálahangokból álló triolává válik, hammer-on / pull-off fogással, és néha egy csúszás fel egy akkord alaphangjára (legfeljebb négy ütemenként egy), bundonként egy ujj |
| `NNN_bass_arp_expr.xml` | leválasztott basszussávval: a `bass_arp` hangjai (alaphang, kvint, oktáv, a minta sorrendjében) azon a ritmuson, amelyet a felvétel basszusa ütemenként játszik (mint a `bass_stem`), így az arpeggio már nem négy egyforma negyed; csúszások felfelé az akkordhangok között, hammer-on / pull-off, ahol két szomszédos akkordhang egy húron 1-4 bundnyira van (legfeljebb három ütemenként egy), fall-off a szakaszok végén |
| `NNN_bass_arp_high.xml` | a `bass_arp` egy oktávval feljebb: a legmélyebb oktávban az alaphang és a kvint összemosódik, egy oktávval feljebb az arpeggio énekel. A 21. bund (**Short-scale bass** mellett a 19.) fölé eső hang egy oktávval lejjebb kerül |
| `NNN_bass_arp_high_expr.xml` | a `bass_arp_expr` egy oktávval feljebb, ugyanazzal a bundhatárral (csak leválasztott basszussávval); néhány hosszú hang természetes flageoletként |
| `NNN_lead_expr.xml` | a dallam hammer-onokkal és pull-offokkal a kötőíves hangokon és a melizmákon (egy szótagra énekelt több hang), csúszásokkal, ahol egy énekes is csúsztatna (felfelé ugrás egy fontos hangra, nyomtatott soronként legfeljebb egy), fall-offal (hangmagasság nélküli lecsúszás a nyakon) minden szakaszváltás előtti utolsó hangon és a dal végén, bundonként egy ujjal, a hosszú hangokon vibrátóval. Példa dalok: csúszás 132, 137, 60, 19, 44; fall-off 60, 141, 27, 137, 9; pull-off 74. Néhány hosszú hang (nyomtatott soronként legfeljebb egy, énekenként öt) azonos magasságú természetes flageoletként szól. |
| `NNN_rhythm_arp.xml` | az ujjas (fingerstyle) szólam arpeggio-fogásokként, minden pengetett hangon az ujjával |
| `NNN_rhythm_pattern.xml` | a nyomtatott akkordok ütemfajtánként egy pengetési mintával (4/4: D-DU-UDU, 3/4: D-DUDU, 6/8: D-UD-U; a nyomtatott ritmusperjelek elsőbbséget kapnak), a felfelé pengetések csak a felső húrokon, az 1. ütés hangsúlyos; a bevezető megnevezi a mintát |
| `NNN_rhythm_full.xml` | a nyomtatott akkordok az akkordkönyvek teljes fogásaival (szomszédos húrok, legalul a basszushang), akkordváltáskor a helyben maradó ujjakkal; a hármashangzatába oldódó sus / add9 hammer-on / pull-off |
| `NNN_rhythm_boomchick.xml` | boom-chick: a fogás basszushangja az 1., a kvint a 3. ütésen, a többi ütésen a felső húrok pengetése |
| `NNN_rhythm_triads.xml` | minden akkord három hangja a G-H-E húrokon, mindig az előzőhöz legközelebbi fordításban |
| `NNN_rhythm_voices_simple.xml` | a kotta két belső szólama, az alt és a tenor (lead sheeten generálva, lásd lent), kéthangú fogásként, ütésenként kitartva; csak ütésre vagy akkordváltáskor vált |
| `NNN_rhythm_voices.xml` | az alt és a tenor úgy, ahogy le van írva (lead sheeten generálva), minden hangjuk (az átmenő hangok is, az egyik szólam egyedül is mozoghat); az egyedül szóló szólam vagy az uniszónó egyetlen hang |
| `NNN_rhythm_voices_bass.xml` | az alt, a tenor és a kotta basszusszólama (lead sheeten: a generált szólamok és a himnuszbasszus) a mély húrokon, minden hangjuk; ahol a fogás nem fér egy kézbe, a basszus egy oktávval feljebb kerül vagy kimarad |
| `NNN_bass_melody_expr.xml` | a basszus-dallamszóló ugyanezzel a kifejezéssel: hammer-onok és pull-offok a kötőíves hangokon és a melizmákon, csúszások, fall-offok, a hosszú hangokon vibrátó, alsó fekvésben Simandl-ujjrenddel (1-2-4). Példa dalok: csúszás 132, 119, 136, 48, 60; fall-off 20, 27, 60, 141, 2; pull-off 74; egyes énekekben egy-egy hosszú hang természetes flageoletként |
| `NNN_bass_expr.xml` | a `bass` kifejezéssel: hammer-onok és pull-offok a basszushang kötőíves hangjain, csúszás felfelé az ütem első ütemrészén álló akkordalaphangra (soronként legfeljebb egy), fall-off minden szakasz végén, bundonként egy ujjal. Példa dalok: hammer-on 10, 59, 1, 50, 63; pull-off 15, 97, 28, 16, 32; csúszás 23, 69, 61, 148, 5; fall-off 27, 10, 20, 29, 30 |
| `NNN_bass_high_expr.xml` | ugyanez a kifejezés a `bass_high`-on (a basszus ahogy le van írva); néhány hosszú hang természetes flageoletként, mint a `lead_expr`-ben |
| `NNN_bass_hymn.xml` | minden énekben: énekeskönyv-stílusú basszusvonal a dallamból és az akkordjelekből (minden akkordváltáskor az akkord basszushangja, közte akkordhangok és átmenőhangok, a dallammal ellentétes mozgásban); a négyszólamú énekeken a nyomtatott basszus alternatívája, gyakran simább (2., 3., 11., 12. ének: 89, 60, 41, 39 nagy ugrás a nyomtatottban, 25, 17, 17, 13 a hymn-basszusban) |
| `NNN_bass_stem.xml` | minden énekben, ahol a felvétel basszussávja le van választva (a `beat` lépés, Demucs; `tools/bass_stem.py`): ütemenként a felvétel basszusának ritmusa, a nyomtatott basszus (lead sheeten és ahol a nyomtatott basszus túl mélyen fekszik, 17 énekben: a hymn-basszus) hangmagasságain |
| `NNN_rhythm_bassline.xml` | a basszusszólam **gitármásolata** `bass` (a basszusszólam hangjai egy oktávval magasabban, a gitár mind a hat húrján újrafogva, a 0–4. bundon, ahol a hangok engedik; minden gitármásolat így készül; itt ritmusként, a basszusvonal kíséretként) |
| `NNN_rhythm_bassline_dropd.xml` | `bass_dropd` gitármásolata (egy oktávval a basszus fölött), drop D: a mély E húr D-re hangolva; csak ahol a drop D elég hangot megtakarít |
| `NNN_rhythm_bassline_chords.xml` | `bass_chords_low` gitármásolata: a basszusvonal kvintekkel és oktávokkal, kettősfogásként |
| `NNN_rhythm_walk.xml` | `bass_walk` gitármásolata: a sétáló basszusvonal ritmusként |
| `NNN_rhythm_walk_expr.xml` | a `bass_walk_expr` gitármásolata: a sétáló basszus a díszítéseivel, hammer-onjaival / pull-offjaival és csúszásaival, ritmusként |
| `NNN_rhythm_walk_comp.xml` | jazzkíséret: a sétáló basszusvonal a gitár mély húrjain (0-4. bund) az 1. és a 3. ütésen, a 2. és a 4. ütésen egy rövid akkordütés (az akkord három hangja a G-H-E húron, a basszushangtól legfeljebb öt bundnyira), mert a sétáló vonal magában vékony a gitáron |
| `NNN_rhythm_hymnbass.xml` | minden énekben: `bass_hymn` gitármásolata, a korálbasszus |
| `NNN_rhythm_stembass.xml` | leválasztott basszussávval (a legtöbb ének): `bass_stem` gitármásolata, a felvétel basszusának ritmusa |
| `NNN_lead_low.xml` | `bass_melody` gitármásolata **szólóként** (a dallam szóló): a dallam egy oktávval mélyebben |
| `NNN_lead_low_expr.xml` | `bass_melody_expr` gitármásolata szólóként: a díszített dallam egy oktávval mélyebben, bundonként egy ujjal (gitár); a forrás flageolettjei sima hangként szólnak (a mély gitárfogásban nincs azonos magasságú) |
| `NNN_rhythm_bassline_expr.xml` | a `bass_expr` gitármásolata (a díszített basszusvonal egy oktávval magasabban) |
| `NNN_lead_melody_chords.xml` | a `lead` dallama a saját oktávjában, azzal a kvinttel vagy oktávval, amelyet a basszus jobb keze a dallamhang alatt indít, kettősfogásként (lead sheeten az akkord alaphangja, akkordonként egyszer); saját fogáskeresés a gitár hangolásán |
| `NNN_lead_melody_chords_low.xml` | `bass_melody_chords` gitármásolata szólóként: a dallam mélyen, a kettősfogásokkal |
| `NNN_rhythm_travis.xml` | Travis-pengetés: a hüvelykujj minden ütésen váltakozva üti a fogás két legmélyebb húrját, a többi ujj közöttük szinkópásan pengeti a felső húrokat (néha a hüvelykujjal együtt, csipetként) |
| `NNN_rhythm_carter.xml` | Carter-stílus: a fogás basszushangja, pengetés, a váltóbasszus, pengetés; akkordváltás előtt rövid skálafutam (2-4 hang) a mély húrokon a következő akkord basszushangjába (legfeljebb minden harmadik váltásnál) |
| `NNN_rhythm_roll.xml` | bendzsó-rollok: nyolcadok a hüvelykujj húrján és a fogás két felső húrján, előre roll (3-3-2 csoportosítás), a legalább két ütemig tartó akkord utolsó ütemében hátra roll |
| `NNN_rhythm_chug.xml` | rock: power chordok egyenletes nyolcadokban, tenyérrel tompítva (palm mute); minden akkord és minden ütem első ütése nyitott és hangsúlyos |
| `NNN_rhythm_bossa.xml` | bossa nova kíséret: hüvelykujj-basszus az 1. és a 3. ütésen (az alaphang, majd a váltóbasszus), közöttük az akkord a szinkópás nyolcadokon (kétütemes figura; 3/4-ben jazzkeringő-figura) |
| `NNN_rhythm_bossa_expr.xml` | a `rhythm_bossa`, ahogy egy zenész színezi: időnként az utolsó ütésen a következő akkord fél hanggal feljebb (ritkán lejjebb), és belecsúszik, itt-ott pedig egy finom 6-os, 9-es vagy maj7-es hang, amely sosem súrlódik a dallammal |
| `NNN_rhythm_ska.xml` | a ska skank: rövid, elfojtott felütéses hármashangzatok csak a hangsúlytalan helyeken - gyors éneknél minden ellenütemen, lassúnál a 2. és 4. ütésen (a felvétel tempója szerint) |
| `NNN_rhythm_funk.xml` | a funk „chicken scratch”: rövid, hangsúlyos akkordütések néhány szinkópált tizenhatodon, köztük bal kézzel tompított kaparások, a szakasz második felében és a refrénben sűrűbben (gyors éneknél nyolcadok) |
| `NNN_rhythm_harmonics.xml` | természetes flageolettek: az akkord hangjai flageolettként a 12., 7., 5. és 4. / 9. bundon, akkordonként két-három szomszédos húr egy bundon kitartva; ahol ilyen nincs, egyetlen flageolett |
| `NNN_rhythm_arp_expr.xml` | a `rhythm_arp` fingerstyle díszítésekkel: hammer-on skálahangról akkordhangra, pull-off vissza, csúszás egy hangba akkordváltáskor, vibrato egy szakasz utolsó hosszú hangján (legfeljebb minden második ütemben); néha egy záró üres húr a 12. bundi flageoletjeként cseng |
| `NNN_lead_harmony.xml` | a dallam az alatta levő diatonikus terccel kettősfogásként (ahol a terc nem fogható le, az alatta levő szexttel): country tercek és szextek |
| `NNN_lead_ska.xml` | a `lead_harmony` tercei és szextjei röviden játszva, mint egy ska fúvósszekció (staccato); a sor utolsó hangja, a hosszú hangok és a koronák ki vannak tartva |
| `NNN_lead_chord_melody.xml` | akkord-dallam: felül a dallam, minden ütésen vagy akkordváltáskor induló dallamhang alatt az akkord két-három hangja |
| `NNN_lead_descant.xml` | felső szólam (deszkant): a dallam fölé generált második szólam, többnyire hosszabb hangokkal, ellenmozgásban, az ütéseken akkordhangokkal, párhuzamos kvintek és oktávok nélkül |
| `NNN_lead_tremolo.xml` | a dallam tremolós pengetéssel a hosszú hangjain (két ütés vagy több, összetett ütemben egy pontozott negyed, és a koronák): mandolinstílus |
| `NNN_lead_fills.xml` | a dallam rövid pentaton kitöltésekkel (3-6 nyolcad, hammer-on / pull-off) ott, ahol egy sor hosszú hangon végződik, a következő sorba vezetve (kérdés-felelet) |
| `NNN_bass_eighths.xml` | az akkord alaphangja egyenletes nyolcadokban: a rockbasszus alapja, a legkönnyebb basszusvonal |
| `NNN_bass_octaves.xml` | oktávbasszus: az alaphang és az oktávja nyolcadokban váltakozva (disco / pop), az oktávfogásban két húrral és két bunddal feljebb |
| `NNN_bass_octaves_expr.xml` | a `bass_octaves` felélénkítve: szellemhang-oktávok, fél hangos rávezetések, rövid futamok a következő sorba, ahol a dallam pihen, néha csúszás egy szakasz első hangjára, fall-offok |
| `NNN_bass_bossa.xml` | a bossa nova basszus: alaphang (pontozott negyed), kvint (átkötött nyolcad), kvint, alaphang |
| `NNN_bass_bossa_expr.xml` | a `bass_bossa`, amely fél hangról vezet rá az új basszushangra, néha rá is csúszik |
| `NNN_bass_slap.xml` | az oktávbasszus slap (az alaphang, hüvelykujj) és pop (az oktáv, ujj) technikával |
| `NNN_bass_slap_expr.xml` | tizenhatodos funk slap-pop groove halott hangokkal és szünetekkel, a második félben és a refrénben sűrűbben, rövid kitöltések, ahol a dallam pihen, néha kis-nagy terc hammer-on (gyors éneknél nyolcadok) |
| `NNN_bass_melody_octaves.xml` | a basszusdallam minden hangja a felső oktávjával kettős fogásban, a dallam saját ritmusában (a rövid kötött hangok egyesek maradnak) |
| `NNN_bass_melody_octaves_expr.xml` | ugyanez, takarékosan: az egész fogás csúsztatása, hammer-on és pull-off a magányos melizmahangokon, sor végi tartott hangnál előbb a mély hang, majd az oktáv válaszol |
| `NNN_bass_melody_slap.xml` | a dallam hüvelyk slappel; hosszú vagy hangsúlyos hang után a felső oktáv pop |
| `NNN_bass_melody_slap_expr.xml` | a slappelt dallam funkosabban: szellemhangok, rövid popok, felütések és popos válaszok a szünetekben, csúsztatás a szakasz elejére és fall-off a végén |
| `NNN_vocals.xml` | a dalszöveg szótagonként (a hosszú ő / ű ö / ü-ként van írva; a Rocksmith fontjából hiányoznak); a néma bevezető felsorolja, milyen szólamok vannak a csomagban, mindegyiket a hangszíne zenei stílusával (pl. „Basszus: dallam szólóban / 60s soul pop”; egy hangszer második szólama „Lead2”, „Ritmus2”, „Basszus2”); ha a bevezető ehhez rövid, először a csomag címsora marad ki. A többi csomaghoz `NNN_vocals_<mappa>.xml` |
| `NNN.ogg` | a felvétel egy kezdő csenddel (a DLC Builder hanganyaga: ezt használd, ne az MP3-at) |
| `NNN_check_recording.mp3` | a felvétel, énekenként egyszer |
| `NNN_check_lead.mp3` ... | metronóm (hangsúly az ütemvonalon) + egy szintetizált szólam, a felvétel nélkül, de az idővonalán: a `NNN_check_recording.mp3` fájllal együtt lejátszva hallgasd meg, illik-e |
| `NNN_beatmap.csv`, `NNN_report.json`, `NNN_paragraph_notes.json` | ütésvonalak; szerkezet, tap- és időzítési mérőszámok, kapójavaslat, figyelmeztetések; a szöveg és a hangok egyeztetése |

**Technikák.** A hammer-on, pull-off, csúszás, fall-off és vibrato mellett a szólamok tenyeres tompítást (palm mute, `rhythm_chug`), természetes flageolettet (`rhythm_harmonics`, a 12., 7., 5., 4. és 9. bundon, ritkán díszítésként a díszített szólamokban is; a 7. bundi flageolettnek nincs kitartása, ahogy a DLC Builder kéri), tremolós pengetést (`lead_tremolo`), slap / pop technikát (`bass_slap`, `bass_slap_expr`), akkordcsúszást (`rhythm_bossa_expr`) és bal kezes tompítást (a `bass_slap_expr` halott hangjai, a `rhythm_funk` kaparásai) is használnak; az arrangement-előnézet lejátssza őket, a `tools/check_rs.py` pedig a DLC Builder szabályaival ellenőrzi őket.

**Ujjszámok.** Minden arrangement minden lefogott egyes hangja mutatja a játszó ujjat (gitáron bundonként egy ujj, basszuson ahol a szólam kéri, Simandl); az akkordok és arpeggiók a fogásuk ujjait mutatják.

Egy előadás szerkezete: [bevezető] + a versszakok, ahogy elhangzanak. A bevezető mindig néma: az ütemek és az
ütésvonalak megvannak, hangok nincsenek, a dalszöveg pedig szóról szóra felsorolja, milyen szólamok vannak a
csomagban (amennyi sor elfér). Két versszak között az utolsó akkord kitartva szól; egy hosszú szünetet (több mint
három ütem) lehetséges közjátékként jelent a program (a 17., 57. és 81. éneknek van valódi közjátéka).
A `RESULTS.md`, a `summary.md` / `summary.json` és az `index.html` (egy szinttel feljebb) mutatja, hogyan sikerült
az egyes énekek (jó, ellenőrizendő, még nincs tap, sikertelen); a HTML-ben lejátszók vannak az ellenőrző fájlokhoz.

A DLC Builderben add hozzá az XML fájlokat szólamként (Lead, Rhythm, Rhythm (a második bónusz szólamként van
jelölve), Bass, Vocals), és hanganyagnak az `NNN.ogg`-t használd. Egy csomag minden szólama a hangzáskatalógus egy
hangzását játssza (lásd „Színek”), amely a csomagbeállításban szólamonként ki van írva; minden változatnak van
alapértelmezett hangzása egy új bejegyzéshez. Kapóval az XML a
Rocksmith szabályát követi: az üres húrok a 0. bund, a lefogott hangok abszolút bundszámok; a `<capo>` értéke a kapó
helye.

**Színek.** A játékban hangszerenként csak egy fő és egy bónusz hely különböztethető meg könnyen, ezért az
arrangementek énekszámonként több teljes dalban (csomagban) vannak szétosztva, stílusonként egyben, a borító színe (és a
cím egy szava) különbözteti meg őket. Minden csomagnak van neve, saját színe és hangszerenként egy sorrendbe rakott
arrangementlistája; egy arrangement egy változat *és* egy hangzás. Az alapkészlet (`tools/sjjrs/packages_default.json`,
17 csomag; `változat:hangzás`, elöl a fő és a bónusz, utána a tartalékok; részletesen, a hangzáskatalógussal és azzal,
hogy melyik elem hány énekben szerepel: [az alapcsomagok és hangzásaik](https://liptga.github.io/sjj-rocksmith/docs/default-packages.hu.html)):

| Csomag | Szóló | Ritmus | Basszus | Mappa / DLC-kulcs / cím (H) |
|---|---|---|---|---|
| Blue | `lead:lead_clean` | `rhythm:rhythm_clean`, `rhythm_simple:guitar_acoustic` | `bass:bass_default`, `bass_high:bass_pick`, `bass_hymn:bass_vintage` | `NNN/`, `sjjhNNN`, nincs utótag |
| Orange | `lead_expr:lead_warm` | `rhythm_pattern:guitar_acoustic`, `rhythm_full:guitar_12string` | `bass_expr:bass_default`, `bass_high_expr:bass_round`, `bass_high:bass_default` | `NNN/orange/`, `sjjhNNNo`, " [akusztikus]" |
| Yellow | `lead:guitar_fingerpick` | `rhythm_voices:guitar_fingerpick`, `rhythm_voices_simple:guitar_acoustic`, `rhythm_voices_bass:lead_jazz` | `bass_hymn:bass_vintage`, `bass_dropd:bass_default`, `bass:bass_default` | `NNN/yellow/`, `sjjhNNNy`, " [kórus]" |
| Red | `lead_harmony:guitar_chorus` | `rhythm_voices_bass:guitar_tremolo`, `rhythm_hymnbass:rhythm_clean`, `rhythm_voices:guitar_fingerpick` | `bass_chords:bass_round`, `bass_chords_low:bass_pick`, `bass_hymn:bass_vintage` | `NNN/red/`, `sjjhNNNr`, " [orgona]" |
| Purple | `lead_melody_chords_low:lead_drive`, `lead_low:lead_jazz` | `rhythm_bassline:rhythm_clean`, `rhythm_bassline_dropd:rhythm_clean`, `rhythm_hymnbass:rhythm_clean` | `bass_melody:bass_mellow`, `bass_melody_expr:bass_chorus` | `NNN/purple/`, `sjjhNNNp`, " [cserélt szerepek]" |
| Brown | `lead_low_expr:lead_warm` | `rhythm_stembass:rhythm_clean`, `rhythm_bassline_expr:rhythm_clean`, `rhythm_hymnbass:rhythm_clean` | `bass_stem:bass_default`, `bass_arp_expr:bass_round`, `bass_hymn:bass_vintage`, `bass_arp:bass_round` | `NNN/brown/`, `sjjhNNNb`, " [felvétel]" |
| Green | `lead_fills:lead_blues` | `rhythm_power:rhythm_crunch`, `rhythm_chug:rhythm_crunch` | `bass_octaves:bass_default`, `bass_slap:bass_round`, `bass_eighths:bass_pick` | `NNN/green/`, `sjjhNNNg`, " [rock]" |
| Teal | `lead_melody_chords:lead_drive` | `rhythm_bassline_chords:rhythm_crunch`, `rhythm_power:rhythm_crunch` | `bass_melody_octaves:bass_pick`, `bass_melody_octaves_expr:bass_chorus`, `bass_melody_chords:bass_pick`, `bass_octaves:bass_default` | `NNN/teal/`, `sjjhNNNt`, " [oktávok]" |
| White | `lead_expr:lead_echo` | `rhythm_finger:guitar_fingerpick`, `rhythm_arp:guitar_12string` | `bass_arp:bass_round`, `bass_arp_high:bass_round` | `NNN/white/`, `sjjhNNNw`, " [fingerstyle]" |
| Lavender | `lead_descant:lead_clean` | `rhythm_arp_expr:guitar_fingerpick`, `rhythm_harmonics:guitar_chorus` | `bass_arp_high_expr:bass_chorus`, `bass_melody_chords:bass_pick`, `bass_arp_high:bass_round`, `bass_melody:bass_mellow` | `NNN/lavender/`, `sjjhNNNv`, " [kamarazene]" |
| Khaki | `lead_harmony:lead_twang` | `rhythm_travis:guitar_fingerpick`, `rhythm_carter:guitar_acoustic`, `rhythm_boomchick:rhythm_clean` | `bass_walk:bass_vintage`, `bass_walk_expr:bass_vintage`, `bass_boomchick:bass_twobeat` | `NNN/khaki/`, `sjjhNNNa`, " [country]" |
| Olive | `lead_tremolo:lead_tremolo` | `rhythm_roll:guitar_12string`, `rhythm_boomchick:rhythm_clean` | `bass_boomchick:bass_twobeat`, `bass_walk:bass_vintage` | `NNN/olive/`, `sjjhNNNe`, " [bluegrass]" |
| Pink | `lead_low:lead_jazz` | `rhythm_walk:lead_jazz`, `rhythm_walk_comp:lead_jazz`, `rhythm_walk_expr:lead_jazz` | `bass_walk_expr:bass_vintage`, `bass_walk:bass_vintage` | `NNN/pink/`, `sjjhNNNm`, " [dzsessz]" |
| Mint | `lead_chord_melody:lead_jazz` | `rhythm_bossa:lead_jazz`, `rhythm_bossa_expr:lead_jazz` | `bass_bossa:bass_mellow`, `bass_bossa_expr:bass_mellow`, `bass_boomchick:bass_twobeat` | `NNN/mint/`, `sjjhNNNn`, " [bossa nova]" |
| Coral | `lead_ska:lead_twang` | `rhythm_ska:rhythm_clean`, `rhythm_walk_expr:lead_jazz`, `rhythm_walk:lead_jazz` | `bass_walk_expr:bass_vintage`, `bass_eighths:bass_pick`, `bass_walk:bass_vintage` | `NNN/coral/`, `sjjhNNNc`, " [ska]" |
| Lime | `lead_fills:lead_echo` | `rhythm_funk:rhythm_clean`, `rhythm_triads:guitar_chorus` | `bass_slap_expr:bass_round`, `bass_octaves_expr:bass_default` | `NNN/lime/`, `sjjhNNNi`, " [funk]" |
| Slate | `lead_ska:lead_clean` | `rhythm_funk:rhythm_clean`, `rhythm_ska:rhythm_clean` | `bass_melody_slap:bass_round`, `bass_melody_slap_expr:bass_round`, `bass_slap:bass_round` | `NNN/slate/`, `sjjhNNNl`, " [slap]" |

Minden alapcsomag mind a 164 énekben **egy lead, két ritmus- és két basszus** arrangementet tartalmaz: ötöt, ennyit
enged legfeljebb a Rocksmith 2014 Remastered egy csomagban (az ének nem számít bele; hattal az énekből kilépve
összeomlik, vagy elrejt egyet). Csomagonként és hangszerenként az első olyan arrangementek kerülnek az énekbe, amelyek
abban megvannak (fő, majd bónusz); a hiányzó kimarad, és a következő lép a helyére (nincs `bass`: a következő tartalék;
`bass_stem` csak leválasztott basszussávval). Egy saját, ötnél több arrangementes csomag elhagy egy bónuszt, amelyet a
csomagszerkesztőben lehet megadni (**Over 5 arrangements, drop the bonus of**).

**Egyenértékű arrangementek.** Egy hangszer (a lead és a rhythm útvonal egyaránt gitár) két arrangementje egyenértékű,
ha a hangjaik, időzítésük, kitartásuk, technikáik, ujjrendjük és akkordfogásaik azonosak; a hangzás nem számít. Minden
generálás összehasonlítja, amit éppen megírt, és csoportonként csak az elsőt tartja meg (a regiszter sorrendjében, tehát
a sima előbb, mint a `_expr`). Ahol egy csomag kiesettet nevez meg, a megtartott lép a helyére tartalékként; egy csomag
soha nem játssza kétszer ugyanazt, két hangzással sem. A kiesetteket az ének riportja és a `summary.md` felsorolja, és
egy ének minden különböző arrangementje benne van legalább egy csomagjában (ellenőrzés; ahol nem, az ének
"ellenőrizendő" státuszt kap).

E verzió csomagjainak új arrangement-azonosítói vannak, így a játék statisztikái (pontszámok, mastery) nulláról
indulnak: az új csomagok bemásolása előtt töröld a program régi csomagjait a játék `dlc` mappájából.

**Hangzások.** A hangzáskatalógus a program része: 22 hangzás, 15 gitárra (szóló és ritmus) és 7 basszusra, egymáshoz
igazított hangerővel, így egyik szólam sem sokkal halkabb az ének többi részénél. Az ének bevezetője minden szólam
hangzását megnevezi (pl. „tiszta”, „akusztikus, pengetve”).

| # | Hangzás | Hang | Stílus |
|---|---|---|---|
| 1 | `lead_clean` | tiszta dallam | indie pop |
| 2 | `lead_warm` | meleg, tiszta | 70-es évek déli rockja |
| 3 | `lead_drive` | éneklő overdrive | 70-es évek latin rockja |
| 4 | `lead_echo` | tiszta, lágy visszhanggal | 80-as évek pop rockja |
| 5 | `lead_tremolo` | tiszta, tremolóval | 60-as évek folk rockja |
| 6 | `lead_blues` | meleg blues-szóló | 60-as évek bluesa |
| 7 | `lead_twang` | fényes twang | 70-es évek soulja |
| 8 | `lead_jazz` | sötét, tiszta jazz | jazz rock |
| 9 | `rhythm_clean` | tiszta elektromos pengetés | 70-es évek reggae-je |
| 10 | `rhythm_crunch` | crunch | 70-es évek hard rockja |
| 11 | `guitar_acoustic` | pengetett akusztikus | 60-as évek folk rockja |
| 12 | `guitar_12string` | 12 húros akusztikus | 90-es évek grunge-a |
| 13 | `guitar_fingerpick` | ujjal pengetett akusztikus | indie pop |
| 14 | `guitar_chorus` | tiszta chorus | 80-as évek new wave-je |
| 15 | `guitar_tremolo` | tiszta tremoló | 60-as évek swamp rockja |
| 16 | `bass_default` | kerek, ujjal játszott basszus | 70-es évek soft rockja |
| 17 | `bass_vintage` | vintage csöves basszus | 70-es évek country rockja |
| 18 | `bass_mellow` | lágy, meleg basszus | 60-as évek soul popja |
| 19 | `bass_pick` | erőteljes, pengetős basszus | 90-es évek alternatív rockja |
| 20 | `bass_chorus` | basszus chorusszal | 80-as évek new wave-je |
| 21 | `bass_twobeat` | feszes, ütős kétütemes basszus | 70-es évek folk rockja |
| 22 | `bass_round` | kerek, nyitott basszus | 80-as évek pop rockja |

**Csomagbeállítás és -szerkesztő** ([feliratozott kép](https://liptga.github.io/sjj-rocksmith/docs/package-editor-wireframe.hu.html),
[mit csinálnak a részei](docs/package-editor-wireframe.hu.md)). Az elrendezés egy beállítófájl: a saját
`data/packages.json` (útvonala: `rocksmith.packages_file` a `sjj_config.json`-ban; gépenkénti, nem megosztott), vagy ha
nincs ilyen, a beépített alapértelmezés. Csak a csomagok vannak benne (tetszőleges számú, legalább egy: név, szín,
mappa, DLC-kulcs-utótag, kiadásonként a cím kiegészítése és a bevezető címsora, a szóló / ritmus / basszus szólamok
sorrendes listái a hangzásukkal); más sémájú fájlt nem fogad el (törölve visszajönnek az alapcsomagok).
Az ablak **⚙ Packages** gombja megnyitja a szerkesztőt: csomagok hozzáadása, törlése és átrendezése, név és tetszőleges
szín megadása (a színes téglalapra kattintva nyílik a színválasztó; két csomagnak nem lehet azonos a neve vagy majdnem
azonos a színe, és egy új csomag csak mindkettővel menthető), változatok és hangzások behúzása a listákba (minden sor
mutatja a hangzását, szürkén, ha az a változat saját alapértelmezése; egy infógomb elmagyarázza az egyes változatokat
és hangzásokat), vagy visszaállítás az alapértelmezésre. A **Save as...** gomb a saját elrendezésedet egy általad
választott fájlba menti, a **Load...** gomb pedig visszatölti egy ilyen fájlt a szerkesztőbe (a Save-vel lép életbe).
Minden lista megmutatja, hogy a kiválasztott nyelv hány
énekében ad két szólamot, minden sor, hogy hány énekben használják. **Mentéskor** a szerkesztő felsorolja a
megváltozott csomagokat (új, törölt, szín, egy hangzás, a szólamok, a szövegek), és egy kérdés után csak az ő generált
fájljaikat törli (projektek, borítók, ének-XML-ek és csomagok, minden nyelven); ha csak a nevek vagy a sorrend
változott, semmi sem törlődik. A következő START csak a hiányzókat generálja újra: a többi csomag és a közös
szólamfájlok megmaradnak. A kézzel szerkesztett fájlt ugyanígy követi (az énekek frissülnek, csak a megváltozott
fájlok íródnak újra, csak azok a csomagok épülnek újra, amelyeknek a fájljai megváltoztak).
Minden csomagmappának saját DLC Builder projektje van (`NNNg.rs2dlc` ...), amely az egy szinttel feljebb lévő fájlokra
mutat. A csomagok közösen használják a szóló-, a ritmus- és az ének-XML fájlokat, de minden szólam csomagonként saját
azonosítót kap (`make_projects.ids`): a Rocksmith a szólamokat az azonosítójuk alapján kezeli az összes telepített
csomagban, így egy közös azonosító miatt csak egyetlen csomag éneke látszott.

### 152-164. ének: lead sheetek (egy kottasor)

A 152-164. énekek nem kétkezes zongorakották, hanem egy dallam két akkordsorral
(`data/V<verzió>/musicxml_lead_<lang>/`, a `tools/leadsheet.py` olvassa). Nincs jobb és bal kéz, ezért a szólamok
a következőképpen készülnek (`SongScore.is_lead_sheet`).

| Szólam | Lead sheetből |
|---|---|
| `lead` | a dallam (az egyetlen szólam), mint mindenhol |
| `rhythm`, `rhythm_simple` | a megszólaló akkordok (az alsó akkordsor). A kapó az, amelyet a kotta **nyomtatva** megad (`Kápó a 3. érintőn`, `Capo fret 3`, `Capo 3. Bund`: a felső sor tartalmazza a vele játszandó fogásokat), akkor is, ha a számított legjobb kapó más; a fogás az adott akkord és kapó általános fogása, magukat a nyomtatott fogásokat nem olvassa ki a program. Az az ének, amely két kapót nyomtat (156), azt kapja, amelyik a legjobban illik az akkordjaihoz. Nyomtatott kapó nélkül a számított legjobb kapót (0-5) használja, mint a többi éneknél |
| `rhythm_power` | power chordok az akkordok alaphangjain (kapó nélkül) |
| `rhythm_finger` | a nyomtatott akkord arpeggiója a `rhythm` kapójával |
| `bass`, `bass_high` | nincs bal kéz, ezért az akkordjelekből egy **ál-bal kéz** készül (`arrange.chord_bass_notes`): minden akkord basszushangja (az alaphang, perjeles akkordnál a basszushangja), minden ütemben újra megpengetve. A `bass` úgy helyezi el, hogy egy oktávval lejjebb az E1-D#2 tartományba essen (a mély E húr); a `bass_high` az A1-G#2-be (17 bundon semmi nem kerül át) |
| `bass_chords_low`, `bass_chords` | ugyanez az ál-bal kéz, minden basszushang fölötti oktávval és - ahol akkordhang - a kvinttel, együtt megszólaltatva, ha a fogás kijön (húronként egy, 3 bundon belül) |
| `bass_melody` | a dallam basszusszólóként, olyan mélyen, ahogy ráfér (mint mindenhol) |
| `bass_melody_chords` | a dallamszóló, alatta a hang feletti akkord alaphangjával, ahol az egy kvinttel vagy egy oktávval a dallam alatt van (a dallam az akkord kvintjén vagy alaphangján), akkordonként az első ilyen hangon (`arrange._lead_sheet_under`): jobb kéz nincs, amiből a kvinteket / oktávokat venné |
| `bass_dropd` | **nem készül**: az ál-basszus soha nem megy a mély E alá, így a drop D semmit nem nyerne |
| `rhythm_voices_simple`, `rhythm_voices`, `rhythm_voices_bass` | nincsenek nyomtatott belső szólamok, ezért a dallam és a himnuszbasszus közé egy alt és egy tenor **generálódik** (`tools/sjjrs/hymnvoices.py`): a dallammal és a basszussal együtt szólalnak meg, és egy keresés az énekeskönyvi szólamvezetés szerint választja az akkordhangokat (köztük átmenőhangokat): szűk fekvés, kis lépések, nincs keresztezés, kevés párhuzamos kvint és oktáv. A táblázatait és súlyait az 1-151. ének nyomtatott altján és tenorján mérték, csak a dallamukat és az akkordjaikat megadva (leave-one-out): a nyomtatott belső szólamhangok kb. 40 %-a ugyanazt a hangnevet kapja. A `rhythm_voices_bass` alattuk a himnuszbasszust játssza |
| `bass_walk` | a sétáló basszus az akkordjelekből, mint mindenhol |
| `bass_boomchick`, `bass_arp` | a kétütemes és az arpeggio basszus az akkordjelekből, mint mindenhol |
| `bass_walk_expr`, `bass_arp_high`, `rhythm_walk_comp`, `rhythm_walk_expr` | az akkordjelekből, mint mindenhol (a `bass_arp_expr` és a `bass_arp_high_expr` basszussávot kér) |
| a stílusszólamok (`rhythm_travis` ... `rhythm_arp_expr`, `lead_harmony` ... `lead_fills`, `bass_eighths` ... `bass_slap`, valamint `lead_ska`, `rhythm_ska`, `rhythm_funk`, `rhythm_bossa_expr`, `bass_bossa_expr`, `bass_octaves_expr`, `bass_slap_expr`) | az akkordjelekből és a dallamból, mint mindenhol |
| `vocals` | a dalszöveg a hangokon, minden versszak (az egymás után nyomtatott versszakok külön zenei részeknek számítanak) |

Minden csomag minden énekben elkészül, és ahol egy másik basszus hiányzik, a `bass_hymn` a tartalék.
**Ritmusperjelek** (a szöveg nélküli részekben nyomtatott rombusz alakú hangfejek, pl. 153., 154., 157. ének) a
MusicXML-be szünetként kerülnek, mindegyik egy `slash` utasítással, így soha nem számítanak énekelt hangnak (nincs
hozzájuk tap). A ritmusszólamok (`rhythm`, `rhythm_simple`, `rhythm_power`) ott **a perjeleken** pengetnek minden
ütés helyett (az akkord továbbra is megszólal, ahol változik); a `rhythm_finger` megtartja az arpeggióját.

## A csomagok kötegelt építése

A DLC Buildernek nincs parancssora, ezért a `tools/RsBuild` egy kis konzolprogram a
[Rocksmith2014.NET](https://github.com/iminashi/Rocksmith2014.NET) könyvtáraira építve (amelyeket a DLC Builder is
használ). Azt teszi, amit a DLC Builder Release Buildje PC-re: Wwise hangkonverzió, automatikus hangerő, dinamikus
nehézségi szintek, alapértelmezett hangzások, showlightok, csomagolás. A `tools/make_projects.py` megírja minden ének
DLC Builder projektjét (`NNN.rs2dlc`), a `tools/build_dlc.py` pedig mindkettőt lefuttatja, és összegyűjti a
csomagokat a `data/V<verzió>/dlc/<lang>/` mappába, a fájlnevükben a program verziójával
(`<név>_V<verzió>_p.psarc`: a verzió a `_p` elé kerül, ezt az utótagot igényli a Rocksmith; Mac-re `_m.psarc`, a `--platforms pc,mac` kapcsolóval, alapból csak PC). Azok az énekek,
amelyeknek a csomagja újabb a projektje fájljainál, kimaradnak, így egy megszakított futás megismételhető. Egyszeri
beállítás:

1. .NET 10 SDK (`winget install Microsoft.DotNet.SDK.10`)
2. Rocksmith2014.NET (https://github.com/iminashi/Rocksmith2014.NET): a setup lépés az `sjj_config.json`-ban rögzített
   commitot (`rocksmith2014net_commit`) tölti le a `data/rs2014net/Rocksmith2014.NET` mappába (a `data/` verziófüggetlen
   része, a program mappáján belül; máshová a `rocksmith2014net_dir` vagy az `RS2014NET` környezeti változó irányítja), és
   figyelmeztet, ha egy meglévő klón más commiton áll
3. telepített Wwise 2021.1-2023 a Visual C++ futtatókörnyezeteivel (lásd a „Gyors kezdés” részt; futtasd egyszer, hogy a
   hangkonverzió működjön)

A `.psarc` fájlok a Rocksmith `dlc` mappájába kerülnek. Az `.rs2dlc` projektek a DLC Builderben is megnyithatók (máshoz nem kell: a legújabb
Windowsos telepítője a https://github.com/iminashi/Rocksmith2014.NET/releases oldalon van; a DLC Builder 3.5 a .NET 8
futtatókörnyezettel fut, amit a .NET 10 SDK nem tartalmaz: `winget install Microsoft.DotNet.Runtime.8`).
A `dotnet tools/RsBuild/bin/Release/net10.0/RsBuild.dll --list <csomag>` kilistázza egy csomag tartalmát.

## Tesztek

    pip install pytest pytest-cov pytest-xdist mido markdown-it-py   # markdown-it-py: csak a tools/make_release.py-hoz
    python tests/run_coverage.py                         # a teljes csomag + lefedettség-ellenőrzés (kb. 3 perc)
    python -m pytest -m "not slow and not real_data"     # csak a gyors tesztek (kb. 30 s)
    python -m pytest tests/test_integration_score.py -m real_data   # a magyar, az angol és a német kiadás kottája és szövege (kb. 2,5 perc)

**Lefedettségi célok** (a `pyproject.toml`-ban, `[tool.sjj.coverage]`, a `tests/run_coverage.py` kényszeríti ki):
legalább **90 % sor-** és **80 % ág**lefedettség a `tools/` mappára (a Python-kódra; a `tools/RsBuild` F#, nem
mérjük). Jelenleg: 99,6 % / 98,7 %. Az Android appnak ugyanezek a céljai (ugyanazokból a `pyproject.toml`
bejegyzésekből olvassa), lásd lent.

* A logikát egy kis szintetikus ének (music21-gyel épített MusicXML), szintetikus bekezdés-hang egyeztetések és
  taplisták, valamint szinuszhangos audió teszteli, így a folyamat, a Rocksmith-fájlok és a szkriptek szerzői
  jogvédett anyag nélkül futnak. A szkriptek hálózati, `dotnet` és `ffmpeg` hívásait hamisítványok helyettesítik; a
  Tk ablakok (`sjj_gui.py`, a `tap_marker.py` tapablaka) rejtve futnak, hamis hangfolyammal.
* A `tests/test_integration_svg.py` (`real_data`, kb. 10 perc) mindhárom kiadásban kinyeri a jwpub SVG-kből az
  1-151. énekeket, és a PDF-es úttal azonos MusicXML-t követel meg; a `tests/test_svg_score.py` szintetikus SVG-ken
  teszteli az SVG-olvasót.
* A `tests/test_extract_pdf.py` és a `tests/test_integration_score.py` (`real_data`) a valódi PDF-eket, a JW Library
  fájlokat és a sorjelzőket használja, a gitignore-olt `testData/` mappába letöltve / kinyerve (a hiányzó fájlok oda
  töltődnek le, a hiányzó MusicXML oda nyerődik ki) - soha nem a valódi `data/` mappába, amelyet maga a folyamat
  használ, így egy tesztfutás soha nem ütközhet a saját generált fájljaiddal, és nem is zavarhatják össze. Az
  integrációs teszt **mindhárom kiadásra (H, E, X)** ellenőrzi a kinyerést a PDF-fel szemben, a jwpub szövegét a
  kottával szemben, a versszakokat egymással szemben, azt, hogy minden énekelt hang pontosan egy sorhoz tartozik
  (így a hangkezdetenként egy tap jól definiált), és hogy a kiadások ugyanazt a zenét tartalmazzák. A `testData/`
  megmarad a futások között, így a lassú letöltő / kinyerő / tanuló lépések csak egyszer futnak le; bármikor
  törölhető, hogy egy tiszta újrafutást kényszeríts. A lefedettségi számok ezeket a teszteket is tartalmazzák.

### Telepítési teszt (Windows Sandbox)

Amin egy új felhasználó gépe keresztülmegy - a `start.cmd` felajánlja a Python (és a Sandboxból hiányzó winget) telepítését, a `.venv`, és a
`tools/install_requirements.py` (az ablak **Install missing...** gombja) - azt egy tiszta Windowson teszteljük, a
[Windows Sandboxban](https://learn.microsoft.com/windows/security/application-security/application-isolation/windows-sandbox/):

    python tools/make_release.py --no-git                  # a tesztelt zip: dist/sjj-rocksmith-<verzió>.zip
    python tests/sandbox/run_sandbox.py                     # a dotnet git wwise tételeket telepíti (alapértelmezés)
    python tests/sandbox/run_sandbox.py --items dotnet git wwise jdk demucs   # az opcionálisakat is

A Sandbox ablaka megnyílik és magától dolgozik (`tests/sandbox/bootstrap.ps1`: kicsomagolás,
`start.cmd --cli --help` „Y” válasszal, a telepítések, az ablak követelmény-keresői); a szkript megvárja, kiírja minden
lépés és követelménysor eredményét, bezárja a Sandboxot, és 0-val lép ki, ha minden lépés sikerült és minden telepített
tétel sora zöld. Maga a Wwise mindig piros marad (a licencét magad fogadod el; csak a Visual C++ és a DirectX
futtatókörnyezetei települnek, a DirectX-et a teszt egy saját sora ellenőrzi). Minden futás naplói a
`testData/sandbox/<idő>/out/` mappában maradnak. A Sandboxon belül a rendszergazdai jóváhagyás kérése ki van kapcsolva
(nincs, aki rákattintson), és az Intelligens alkalmazásvezérlés is (egy valódi felhasználónak is ki kell kapcsolnia, lásd
fent; a Sandboxban a kiértékelő módja ráadásul minden MSI-csomag aláírás-ellenőrzését 2 percig várakoztatta).

Követelmények: Windows 10/11 **Pro vagy Enterprise**, bekapcsolt Windows Sandbox funkcióval (rendszergazdaként:
`Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All`, aztán újraindítás; a BIOS-ban
engedélyezett virtualizáció), internet, kb. 10 GB szabad hely és 8 GB memória a Sandboxnak. Egyszerre csak egy Sandbox
futhat; GPU nincs benne, így a Demucs-telepítés CUDA-s ága nincs tesztelve. Nem része a `run_coverage.py`-nak (a saját
unit tesztjei, `tests/test_run_sandbox.py`, igen).

### Az Android app tesztjei

    cd android
    ./gradlew coverageCheck        # JDK 17: unit tesztek (Robolectric + JUnit 4) + JaCoCo, a fenti célok alatt elbukik
    ./gradlew testDebugUnitTest    # csak a tesztek

A tesztek (`android/app/src/test/`) a JVM-en futnak Robolectric-kel: az activity felépül és végigkattintják, a
lejátszószál az árnyék-`AudioTrack`-en fut, a `decode()` az árnyék-`MediaExtractor` / `MediaCodec`-en (a „kodek”
átengedi a PCM-et), az EPUB-/oldal-szövegértelmező és a gyorsítótára valódi, a jw.org egy hamis `URLStreamHandler`, a zip-export
Downloads providere pedig egy hamis `ContentProvider`. A HTML-jelentés:
`android/app/build/reports/jacoco/coverageReport/html/index.html`. Jelenleg: 99,8 % sor / 97,6 % ág (168 teszt,
kb. 35 s).

### Mutációs tesztelés

    tests/run_mutation.sh                # Linux / WSL; kell egy venv a requirements.txt-vel, mido, pytest-xdist, mutmut>=3
    tests/run_mutation.sh "sjjrs.tapsync*"   # csak néhány mutáns
    FRESH=1 tests/run_mutation.sh        # teljes futás elölről (kb. 4,5 óra)
    cd android && ./gradlew mutationTest # az Android app (PIT; -PpitClasses=hu.sjj.tapmarker.WebText* egy osztályra)

A `run_mutation.sh` a projektet a `~/sjj-mut` mappába másolja (a mutmut `src/`-t vár), a `tools/` minden modulját
mutálja, minden mutánson lefuttatja a gyors teszteket, és kiírja a túlélőket (a `real_data` teszteket nem futtatja,
így a csak általuk ellenőrzött kód - főleg az `sjj_extract.py` - "no tests"-ként jelenik meg). A
`python tests/mutation_report.py --mutmut-dir ~/sjj-mut` (WSL-ben) a két eredményből megírja a
`docs/mutation-report.md`-t és a kis lépésekre bontott munkalistát (`docs/mutation-steps/`), amelyen a
`tests/mutation_agents.py` fej nélküli Claude-ügynökökkel végig tud menni; a kész listát töröljük (a 2026-11-es:
211 lépés, lásd a git történetet). A nem megölhető mutánsok véglegesen a `docs/mutation-equivalent.md`-be kerülnek,
így egy későbbi jelentés már nem sorolja fel őket.

Amire a WSL-ben szükség van (Ubuntu 24.04-et használunk): Python 3.12 egy `~/venv` venv-vel (másikhoz `VENV=`), benne a
`requirements.txt`, a `mido`, a `pytest`, a `pytest-xdist` és a `mutmut>=3`, valamint az Xvfb
(`sudo apt install xvfb xauth`). A GUI-tesztek valódi Tk-ablakokat nyitnak. A szkript a mutmutot `xvfb-run` alatt
futtatja, ez ablakkezelő nélküli kijelző, ahol az ablakok mérete és helye pontos. Xvfb nélkül az ablakok a WSLg
kijelzőjén nyílnak meg, ahol az ablakkezelő a mutációs futás terhelése alatt késve helyezi el és méretezi őket, ezért
ilyenkor az ablakgeometriát mérő tesztek kimaradnak (a szkript kiírja). Két teszt csak a windowsos asztalon működik, ezek
mindig kimaradnak: a valódi git-munkapéldány kiadási tesztje és a teljes méretre nagyított (zoomed) ablakállapoté.

## Kiadás készítése

    python tools/make_release.py              # dist/sjj-rocksmith-<version>.zip és a v<version> tag
    python tools/make_release.py --no-git     # csak a zip elkészítése, hogy meg lehessen nézni

Előbb írd meg a `CHANGELOG.md` `## <verzió>` szakaszát, és commitolj mindent: a szkript megáll, ha a munkakönyvtár nem
tiszta, ha hiányzik a kiadási jegyzet, vagy ha a verziónak már van zipje vagy tagje, ezért minden kiadásnál emeld meg
a `VERSION`-t. A zip csak git által követett fájlokat tartalmaz: azt a Python-kódot, amelyet a start.cmd szkriptjei
importálnak vagy elindítanak (tesztek és fejlesztői segédeszközök, például a `render.py` nélkül), az Android
forrásokat a tesztjeik nélkül, a `data/` követett fájljait (tap fájlok, a felvételek hash-ei), a `start.cmd`, a
`requirements.txt`, a `VERSION`, az `sjj_config.json`, a licencet és ezt a README-t a fordításaikkal (minden dokumentumot HTML oldalként), az áttekintő
diagrammal és az ablakok feliratozott képeivel (`docs/wireframe-*`, `docs/package-editor-wireframe.*`, `docs/default-packages.*`), valamint a kiadási jegyzeteket. Semmi nem kerül feltöltésre: `git push --follow-tags`.

## Részvétel a projektben

Négy területen jól jönne segítség. Az issue-k és a pull requestek helye:
[github.com/liptga/sjj-rocksmith](https://github.com/liptga/sjj-rocksmith/issues).

* **A tap fájlok javítása.** Néhány énekben vannak részek, amelyek Rocksmithben sietnek vagy késnek: ott a tappek
  pontatlanok. A PC-s program tappoló ablakában vagy az androidos appban javíthatók (lásd [Tappolás](#tappolás); az
  **Edit** megnyitja a meglévő tap fájlt, a `tools/tap_check.py`-jal az eredmény meghallgatható). A javított tap fájlokat
  (`data/mp3/sjjm_H_NNN_marks.txt`, vagy az app és az ablak **Export zip** gombja) zippelve egy GitHub issue-ban, vagy
  pull requestben lehet beküldeni. Ha ellenőriztem a javításokat, beteszem őket a következő verzióba.
* **A Python kód review-ja**, ha valaki professzionális Python programozó. A meglátásokat pull requestben vagy szabad
  szöveges issue-ban lehet beküldeni. A projekt vibe coding projekt (Claude Code-dal készült), de mérhető mércéhez
  tartja magát: a tesztek a `tools/` sorainak 99,6 %-át és elágazásainak 98,7 %-át fedik le (a kikényszerített minimum
  90 % / 80 %, lásd [Tesztek](#tesztek)); a mutációs tesztelés a Python kód 29 051 mutánsának 97,9 %-át és az androidos
  app mutánsainak 95,6 %-át ölte meg, a túlélőket azóta végigdolgoztuk ([Mutációs tesztelés](#mutációs-tesztelés)); egy
  helyi SonarQube vizsgálat nem talált hibát (bug), sérülékenységet és biztonsági kockázatos pontot, a 465 code smellt
  pedig mind végigdolgoztuk. Szóval nagyon rossz remélhetőleg nem lehet a kód.
* **Az egyes hangszersávok zenei review-ja**, ha valaki zenész: kottaolvasási hibák, zenei logikátlanságok, javítási
  lehetőségek, bármelyik hangszer szólamában. Ezeket a legjobb GitHub issue-ban, sima természetes nyelven bejelenteni:
  hányas énekről, melyik arrangementről, hányadik taktus hányadik hangjáról van szó, és mi vele a baj, vagy mit
  játszanál helyette. A szerzői jogok miatt lehetőleg **ne tegyél kotta- vagy szövegképet** az issue-ba: az ének-, taktus-
  és hangszám elég.
* **További nyelvek.** A program magyar, angol és német kiadással működik; ha valaki más nyelvet szeretne, igény
  esetén fel lehet venni. Nyiss egy GitHub issue-t a nyelv megnevezésével, és ha szívesen segítenél (szövegek
  ellenőrzése, tappolás, tesztelés), írd meg.

A hibajegyeket igyekszem gyorsan feldolgozni; hogy milyen gyorsan, az attól függ, mennyi van, és hogy mennyi időm van.

## További dokumentumok

* `docs/technicalDecisions.md` - minden, amit kipróbáltunk a kotta és a felvételek összeillesztésére, és hogy miért
  tappolt az időzítés; a törölt kód csak a fejlesztő privát git-történetében van meg.
* `docs/android-tap-marker.md` - az Android tapapp: képernyők, a tap fájl formátuma, hogyan jutnak el a fájljai a
  PC-re.
* `CLAUDE.md` - a projekt rövid térképe a kódoló asszisztens számára; a területenkénti részletek a skilljeiben vannak
  (`.claude/skills/<terület>/SKILL.md`).
