# Főablak - drótváz és működés

[English](wireframe-main.md) | **Magyar** | [Deutsch](wireframe-main.de.md)

A drótváz a `docs/wireframe-main.hu.html` (böngészőben nyisd meg; egy piros jelölő fölé víve vagy rákattintva
megjelenik a megjegyzése, az ablak fölötti két gomb a „Resources downloaded” és a „Before the download” állapot között
vált). Ez a fájl azt írja le, mit csinál az ablak minden része. A kód az `App` a `tools/sjj_gui.py`-ban, a dallista a
`tools/sjjgui/songtable.py`-ban, az arrangement-előnézet panelje a `tools/sjjgui/playerpanel.py`-ban, a követelmények
ellenőrzése a `tools/sjjgui/requirements.py`-ban, a sorok tartalma a `tools/sjjgui/songs.py`-ban, a párbeszédablakok
pedig a `tools/sjjgui/dialogs.py`-ban. Az ablak feliratait a drótváz úgy mutatja, ahogy a program (angolul) kiírja.

## Képernyőfolyamat

1. **Megállapodás -> Követelmények -> Nyelv -> Download resources -> Dallista -> START -> Open Rocksmith folder.**
   Minden indításkor a személyes használati megállapodás jön először ([wireframe-agreement.hu.html](https://liptga.github.io/sjj-rocksmith/docs/wireframe-agreement.hu.html));
   ha elutasítod, a program véget ér. Ezután a követelmények ellenőrzése következik; ha minden kötelező teljesül, a
   nyelvgombok engedélyezettek lesznek (az utoljára választott nyelv visszaáll). Az a nyelv, amelynek az anyaga még nincs
   letöltve, csak a „Download resources” gombot engedélyezi; ha megvan, megjelenik a dallista, a START megépíti a
   kijelölt énekeket, az „Open Rocksmith folder” pedig megmutatja a kész csomagokat, amelyeket a játék `dlc` mappájába
   kell másolni.

## Az ablak megjegyzései

2. **Cím és ablakméret** - „sjj-rocksmith (V&lt;version&gt;)”. Az ablak először 1280 x 760; a pozíciója, mérete és
   maximalizált állapota bezáráskor mentődik, és a következő indításkor visszaáll (`place_window` / `save_window`, kulcs:
   `main`). A legkisebb mérete a vezérlőkhöz igazodik: a felső rész sosem alacsonyabb, mint amennyit a bal oszlop
   igényel, a dallista sosem keskenyebb 500 pixelnél, a konzol sosem alacsonyabb három sornál.
3. **Követelmények** - egy sor követelményenként: Audiokinetic Wwise, .NET SDK, Git (magára a DLC Builderre nincs
   szükség). Zöld ✔ és a név a talált verzióval, vagy piros ✘ és a hiba oka („not found”, „too old”, „too new”,
   „version unknown”, mindegyik a szükséges verzióval). Az utolsó kötelező sor, a **Smart App Control**, Windows-beállítás,
   nem program: teljesül, ha ki van kapcsolva, értékelési módban van, vagy ezen a Windowson nincs; piros, ha be van
   kapcsolva (blokkolná a csomagépítőt; az infója elmondja, miért és hogyan kell kikapcsolni). Minden eredmény a
   konzolra is kiíródik. Amíg egy olyan sor piros, amelyet a `tools/install_requirements.py` telepíteni tud, egy
   **Install missing...** gomb áll a doboz alján: felsorol minden ilyen tételt azzal, hogy mit tölt le, honnan és
   mekkora (a kötelezők és a Demucs be van pipálva, a többi opcionális nincs), és a kipipáltakat a konzolban
   telepíti; utána a sorokat újra ellenőrzi. Magát a Wwise-t (a felhasználó saját Audiokinetic-fiókja) soha nem
   telepíti; az Android SDK-t (Android Studio nélkül) csak ha be van pipálva, ami elfogadja a licencét.
4. **Android app (optional)** - a Java JDK és az Android SDK (build-tools) sora, egy szürke felirat alatt. Csak az
   androidos tap app megépítéséhez kellenek; a hiányuk soha nem blokkolja a Rocksmith-folyamatot (a szövegük így
   végződik: „- optional, only for the Android app”, és a konzol kiírja, hogy az app nem építhető meg).
   **Recording's bass (optional)** - a Demucs (Python venv) sor: a `beat.python` `python.exe`-je (vagy a gombbal
   választott), amely importálni tudja a demucs, librosa és soundfile csomagokat. Nélküle a felvétel basszus
   arrangementjei (`bass_stem`, `rhythm_stembass`) kimaradnak; az infószövege elmagyarázza a Demucsot, a telepítő
   parancsokat (CPU és CUDA), és hogy mi hiányzik nélküle. A START sosem vár rá; a választott Python
   `SJJ_BEAT_PYTHON` néven jut el a folyamathoz.
5. **Info gomb ⓘ** - csak olyan soron, amely nem teljesül. Megnyitja a követelmény infóablakát (24. megjegyzés).
6. **Nyelv** - magyar, angol, német, egy sorban. Le van tiltva, amíg minden kötelező követelmény nem teljesül. A
   választás megállítja az arrangement-előnézet lejátszóját, ha a nyelv változik, megjegyzi a választást, és megmutatja az
   adott nyelv dallistáját (vagy a „nincs letöltve” állapotot).
7. **Letöltöttség jelei** - minden nyelv után egy zöld ✔ (az adott nyelv minden anyaga le van töltve) vagy egy piros ✘;
   a rámutatáskor megjelenő buboréksúgó megmondja, melyik: „All resources of this language are downloaded.” vagy „Not
   (completely) downloaded yet: press "Download resources".”
8. **Download resources** | **Generate Arrangement Preview** (egy sorban) - az első futtatja a `make_all.py`-t a `pdf`-től a
   `jwpub` lépésig (az énekeskönyv PDF-je és a JW Library fájl), majd az `mp3`-tól a `text`-ig (a felvételek, a
   metaadataik és az énekek szövege); a kész fájlokat megtartja, ezért egy félresikerült letöltést egyszerűen újra el
   lehet indítani. A második csak újra igazítja a kijelölt énekeket a tap fájljaikhoz, és újraépíti az ellenőrző
   hangsáv hangját (`make_all.py --to-step align`), a lassú ellenőrzéseket és a csomagolást kihagyva: ha egy tap fájl
   javítása után rögtön újra meg akarod hallgatni. Kell hozzá az anyag és legalább egy kijelölt ének.
9. **⚙ Packages** és **Package for** (egy sorban) - a ⚙ Packages megnyitja a modális csomagszerkesztőt
   ([package-editor-wireframe.hu.html](https://liptga.github.io/sjj-rocksmith/docs/package-editor-wireframe.hu.html)); a lefedettségi szövegei a választott nyelv
   generált jelentéseiből jönnek. Egy megváltoztatott elrendezés mentése csak a megváltozott csomagok generált fájljait
   törli, megírja a felhasználó csomagfájlját, és újraépíti a csomagoszlopokat (18. megjegyzés). Le van tiltva, amíg egy
   feladat, a tap ablak vagy egy kalibrálás fut. Package for: PC és/vagy Mac (a `_p.psarc` / `_m.psarc` csomagok),
   megjegyzi. A START-hoz legalább az egyik kell.
9a. **Short-scale bass** - rövid skálahosszú basszushoz (alapból ki van kapcsolva, megjegyzi, futó feladat alatt szürke;
   `make_all.py --bass-short-scale`): a basszusszólamokat olyan kézre fogja ki, amely a 7. bund alatt is négy bundot
   fog át (különben hármat), az ujjazottak (`bass_melody_expr`, `bass_arp`) pedig ott bundonként egy ujjat írnak
   Simandl 1-2-4-e helyett; a magas arpeggiók a 19. bundig mennek (különben a 21.-ig). A mellette levő ⓘ ikon
   elmagyarázza ezt (rámutatva buboréksúgó; kattintásra, Enterre, szóközre vagy F1-re kis ablak Close gombbal). A
   változtatás újragenerálja az énekeket.

11. **START** | **Open Rocksmith folder** (egy sorban) - a START lefuttatja a teljes folyamatot (`make_all.py
    --lang=<lang> --platforms=<platforms> <songs>`: kották, igazítás a tapekből, ellenőrzések, Rocksmith-csomagok) a
    kijelölt énekekre. Kell hozzá az anyag, legalább egy kijelölt ének és egy platform (különben üzenetablak, 26.
    megjegyzés). A kész lépéseket kihagyja, így csak az készül el, ami hiányzik vagy megváltozott. Az Open Rocksmith
    folder megnyitja a `data/V<version>/dlc/<lang>/` mappát az Intézőben; akkor engedélyezett, ha van benne `.psarc`.
    Egy sikeres START után a konzol kiírja, hol vannak a csomagok.
13. **Playing Arrangement Preview** - egy énekes sor lejátszás ikonja (17. megjegyzés) lejátssza a lead arrangement-előnézetét; a
    felirat az ének számát és címét mutatja, egy legördülő lista az ének minden arrangementjének előnézetét
    (a választás ugyanazon a helyen vált sávot, a szünet állapotát megtartva), két hangerőskála (0 - 100 %, mindkettő
    hangszóró ikonnal): **Recording** (először 70 %) és **Part** (a metronóm és a szintetizált hangszer, először 100 %),
    ezek azonnal hatnak, sávváltáskor megmaradnak és megjegyzi őket - hangosítsd fel a szólamot és halkítsd le a
    felvételt, hogy jobban halld az arrangementet, vagy vedd a szólamot 0-ra, hogy csak a felvételt halld -, aztán az
    idő, egy tekerőskála, szünet / folytatás és leállítás. A sávlista, a tekerőskála és a gombok le vannak tiltva, amíg
    semmi sem szól. Egy régebbi verzióval generált énekhez nincs külön felvételfájl: a sávja magában szól.
14. **Build** / **Show** (a dallista alatt, az „Android Tap app:” és az Export zip között) - programverziónként egyszer
    megépíti az androidos tap appot (`tools/build_apk.py`, a `data/V<version>/apk/` mappába), és megnyitja a mappáját. A
    Build akkor engedélyezett, ha a választható JDK és Android SDK megvan (a drótvázban le van tiltva: a JDK hiányzik).
    Ha az app már megépült, a gomb neve Show, nem kell hozzá eszköz, és csak a mappát nyitja meg.

### A dallista

Soronként egy ének (1-164) a választott nyelven. A sor színe az állapota: zöld `ok`, narancs `check`, piros `error`,
szürke `no taps`, lila `stale taps`; minden második sor háttere szürke.

15. **Jelölőnégyzet-oszlop** - melyik énekekre dolgozik a START és a Generate Arrangement Preview (először mind, nyelvenként
    megőrzi). A fejléce háromállapotú jelölőnégyzet (☐ egy sem, ☑ mind, ⊟ néhány); egy kattintás mindet kijelöli, vagy
    törli a kijelölést, ha mind ki volt jelölve. Szürke, amíg egy feladat fut.
16. **Tap File** - ✔, ha az énekhez van tap fájl, ✘, ha nincs; egy kattintás (kéz kurzor) megnyitja az ének tap
    ablakát: a felvétel a háttérben töltődik be, aztán Continue / Edit / Start over kérdés jön, ha már vannak tapek.
    Olyan hangkimeneten, amelynek nincs tap kalibrációja, először a kalibráló ablak nyílik meg. Lásd a tappolás
    drótvázát ([wireframe-tapping.hu.html](https://liptga.github.io/sjj-rocksmith/docs/wireframe-tapping.hu.html)). A lista frissül, amikor a tap ablak bezárul.
17. **Play** - ▶, ha az ének arrangement-előnézete megvan (elavult tapeknél nem); egy kattintás lejátssza a panelben
    (13. megjegyzés).
18. **Csomagoszlopok** - egy oszlop minden beállított csomagnak, a beállítás sorrendjében, a csomag nevével a fejlécben
    (a drótváz a beépített alapkészletet mutatja: Blue, Orange, Yellow, Red, Purple, Brown, Green, Teal, White, Lavender, Khaki, Olive, Pink, Mint, Coral, Lime, Slate).
    A cella a csomag színéhez legközelebbi Unicode színes négyzetet mutatja, ha az ének adott csomagjának `.psarc`-ja ott
    van a DLC mappában (elavult tapeknél üres). Egy négyzetre kattintva (kéz kurzor) megnyílik a csomag-felugró (25.
    megjegyzés).
19. **Title, Arrangements, Status, Problems** - a cím (a drótvázban álcímek), az ének jelentésének arrangement-számai
    („lead, 9*rhythm, 8*bass, vocal”: a folyamat által elkészített változatok), az állapot, és a `check` / `error` /
    `no taps` / `stale taps` állapot okai. A Title és a Problems az ablakkal nyúlik; a lista oldalra görgethető, ha
    keskenyebb az oszlopainál.
20. **Debug** - „open”, ha az ének tap-ellenőrző oldala létezik; egy kattintás megnyitja a böngészőben.
21. **A lista alatt** - a „Click ✔ / ✘ in the Tap File column ...” tipp, a **Calibration** (felsorolja a hangkimenetenként
    tárolt tap kalibrációkat, és kalibrálja az aktuálisat; tappolás drótváz), és az „Android Tap app:” **Export zip**
    (minden tap fájl egy zip gyökerébe, előtte fájlablak) / **Import zip** (egy zip gyökerében levő tap fájlok, a 27.
    megjegyzés megerősítése után).

### Konzol

22. **Elválasztó** - húzással osztható meg a magasság a felső rész és a konzol között; egy zsugorodó ablak csak három
    sorig veszi el a magasságot a konzoltól.
23. **Konzol** - az ablak minden üzenete (követelmény-eredmények, melyik feladat fut, hol az eredmény) és az általa
    futtatott parancssori eszközök kimenete, amelyek külön folyamatként futnak egymás után. Amíg egy feladat fut, az
    ablak foglalt: az infógombokon, a nyelv- és platformválasztáson és a jelölőnégyzeteken kívül minden gomb le van
    tiltva; a lista 5 másodpercenként magától frissül. A szöveg időponttal együtt a `data/logs/sjj_<dátum>_<idő>.log` fájlba is
    bekerül (`tools/sjjgui/logfile.py`); egy sikertelen feladat után a konzol megnevezi a fájlt.

## Párbeszédablakok

24. **Követelmény infó** (`InfoDialog`, 620 x 440, a cím a követelmény neve) - a félkövér állapotsor, a telepítési
    segítség (a linkek a böngészőben nyílnak meg, minden parancssor mellett van egy Copy gomb, amely a vágólapra másolja
    és 1,5 másodpercig „Copied”-et mutat), **Choose location...** (a Smart App Control soron nincs; fájl- vagy
    mappaablak; a választott útvonalat megjegyzi, és a követelményeket újra ellenőrzi), **Check again** és **Close**.
25. **Csomag-felugró** (`PackagePopup`, 560 x 360, a cím „&lt;name&gt; package”) - „Song N - title”, a csomag neve, majd
    minden arrangement, amelyet ez a csomag az énekhez játszik (Lead, Bonus Lead, Rhythm, Bonus Rhythm, Bass, Bonus
    Bass, a változata leírásával) és a Vocal; a feliratok félkövérek. **Close**.

### Üzenetablakok

26. **Nothing selected** (START vagy Generate Arrangement Preview kijelölt ének nélkül) és **No platform** (START PC vagy Mac
    nélkül).
27. **Export / Import** - Export: mentés ablak (alapértelmezés: `sjj_tap_files_<date>_<time>.zip` a Letöltések
    mappában), aztán egy infóablak, ha nincs tap fájl, vagy egy hibaablak, ha a zip nem írható. Import: megnyitás ablak,
    hibaablak olvashatatlan zipnél, infóablak, ha a gyökerében nincs tap fájl, különben az Igen / Nem kérdés arról,
    hány meglévő tap fájlt ír felül (és ezek közül hány különbözik).
28. **Packages** - egy csomagszerkesztő-mentés után, ha egy megváltozott csomag néhány generált fájlját nem lehetett
    törölni (használatban van); a mentés folytatódik.
29. **Song N** - az éneket nem lehet megnyitni tappoláshoz (hiányzó vagy nem dekódolható felvétel); a hiba naplózódik is.
30. **Quit** - az ablak bezárása futó feladat közben: az Igen leállítja a feladat teljes folyamatfáját és bezárja az
    ablakot, a Nem nyitva hagyja. Egy nyitott tap vagy kalibráló ablak előbb a mentetlen tapjeiről kérdez.
31. **Install missing requirements** (`InstallDialog`, 680 x 560, az **Install missing...** gomb) - minden hiányzó, a program
    által telepíthető követelményhez egy jelölőnégyzet, hogy mit tölt le és honnan, és mekkora; a kötelezők és a Demucs be
    vannak pipálva, a többi választható (Java JDK, Android SDK) nem. Alatta megjegyzés, hogy minden további kérdés nélkül
    települ (a winget a licenceket elfogadja, néhány telepítő rendszergazdai jogot kér, magához a Wwise-hoz saját fiók kell,
    az Android SDK pipálása elfogadja a licencét). **Install** (letiltva, amíg nincs semmi bepipálva) a konzolban lefuttatja
    a telepítést és újra ellenőrzi a követelményeket; **Cancel**.

## Nincs szerzői jogvédett tartalom

A drótvázban minden énekcím álcím („Song title 001”, ...), az állapotszövegek pedig a program sajátjai. Nem tartalmaz
dalszöveget, a jw.org-tól származó szöveget, logót vagy képet; ezt a `tests/test_wireframes.py` minden drótvázra
ellenőrzi.

---

Ha a drótváz változik, mindhárom nyelven át kell írni: `wireframe-main.html`, `.hu.html`, `.de.html` és a hozzájuk
tartozó `.md`, `.hu.md`, `.de.md` fájlokat.

## Folyamatjelző

32. **Folyamatjelző** - egy sor a konzol fölött, az ablak teljes szélességében, a **Download resources**, a
    **Generate Arrangement Preview** és a **START** (és a telepítők) minden munkájához. Balra: mit csinál éppen a program,
    pl. "Step 10/12: Arrangements from the taps - song 62 (60/164)"; a kitöltött rész és a százalék azt mutatja, a gomb
    TELJES munkájának hányad része kész; jobbra: mennyi ideje fut, és néhány százaléktól kezdve a hátralévő idő durva
    becslése. A parancssori eszközök a kimenetükön `##PROGRESS <arány> <szöveg>` sorokkal jelzik a haladásukat
    (`tools/sjjrs/progress.py`), ezeket a `JobRunner` kiveszi a konzol szövegéből; az eszköz a saját haladását a
    szülőjétől kapott sávrészbe képezi le (`SJJ_PROGRESS_RANGE`). Minden eszköz tudja, hány dalt kell elvégeznie, ezért egy
    lépésen belül a sáv pontos; a lépések aránya egy lemért teljes futásból becsült (`STEP_FIXED`, `STEP_PER_SONG` a
    `tools/make_all.py`-ban). Parancssorból indítva az eszközök nem írnak ilyen sorokat.
