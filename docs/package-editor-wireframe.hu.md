# Csomagszerkesztő - mit csinál az ablak minden része

[English](package-editor-wireframe.md) | **Magyar** | [Deutsch](package-editor-wireframe.de.md)

**A 2. revízió megvalósult** (2026-11-27); ez a fájl és a kép a valódi ablakot
írja le (`tools/sjjgui/packageeditor.py`, modell: `tools/sjjgui/packageedit.py`). Az ablak feliratait, a változatok és
hangzások leírásait a kép úgy mutatja, ahogy a program (angolul) kiírja.

Az ablak jelölt képe a [package-editor-wireframe.hu.html](https://liptga.github.io/sjj-rocksmith/docs/package-editor-wireframe.hu.html) (böngészőben nyisd meg - a
GitHub csak a forrását mutatja; egy „i” fölé víve megjelenik egy változat leírása vagy egy hangzás stílusa, a színes
téglalap fölé víve a lebegő állapota). Ez a fájl azt írja le, mit csinál az ablak minden része.

A 2. revízió (2026-11-26) öt ponton változtatta meg az első változatot:

1. Egy csomagnak **neve** van (szabad szöveg, pl. „Hugó”; az alapcsomagokat a színükről nevezték el) és **szabad RGB
   színe** a 9 rögzített palettaszín egyike helyett. A szín egy nagy téglalap a beviteli mezőktől jobbra; egy kattintás
   RGB színválasztót nyit.
2. **Minden arrangement-sor mutatja a hangzását**, és az alapcsomag-készlet minden csomag mindhárom hangszerének mindkét
   helyét kitölti, és minden arrangementhez kiír egy hangzást, amelyet az arrangement stílusához választottak (10.
   megjegyzés). Egy helybejegyzés egy változat és egy hangzás, így ugyanaz a változat kétszer is szerepelhet egy helyen
   két hangzással.
3. **Új hangzáskatalógus**: 22, hangzásukkal és stílusukkal leírt, egymással azonos hangerejű hangzás, amely leváltja a
   kézzel készített hangzásokat, amelyek egy része túl halk volt (2. megjegyzés).
4. Egy **új csomagnak egyedi nevet és egyedi színt kell kapnia**; amíg nincs meg, a változtatások nem menthetők.
5. **A mentés csak a megváltozott csomagok generált fájljait törli**; a többit megtartja, és nem építi újra.

## Megnyitás és bezárás

- A főablak „⚙ Packages” gombja modális `tk.Toplevel`-ként nyitja meg a szerkesztőt (`transient` + `grab_set`), futó
  feladat alatt le van tiltva. A szerkesztő a hatályos beállítást (`data/packages.json`, vagy a beépített alapértelmezés,
  ha az a fájl hiányzik) egy szerkesztőpéldányba tölti; a Save-ig semmi sem íródik ki.
- Az ablak geometriáját a főablakéhoz hasonlóan megjegyzi (`gui_settings.json`).
- A Cancel, az Escape és az ablak bezárógombja eldobja a szerkesztőpéldányt; ha az eltér a betöltött beállítástól,
  előbb egy „Discard your changes?” kérdés jön. Amíg egy csomagnak nincs neve vagy színe, vagy olyan neve vagy színe van,
  mint egy másiknak, ez a kérdés a kép „nem kész” üzenete: megnevezi a csomagot és hogy mi hiányzik belőle, közli, hogy a
  változtatások így nem menthetők, és megkérdezi, eldobja-e őket („Discard and close” / „Back to the editor”, utóbbi az
  alapértelmezett; az Escape és a kérdés bezárógombja a szerkesztőhöz vissza).

## Megjegyzések

1. **Arrangementek (bal oldalt, fent).** A nyilvántartás (`sjjrs/variants.py`) minden változata, Lead / Rhythm / Bass
   szerint csoportosítva, a nyilvántartás sorrendjében, mindegyik a saját alapértelmezett hangzásának számával és egy
   info ikonnal (fölé víve: tooltip; kattintásra, Enterre vagy F1-re: egy kis felugró ugyanazzal a szöveggel), amely a
   nyilvántartás angol leírását, az elérhetőségi szabályát és az alapértelmezett hangzását adja. A lista csak
   húzási forrás; sosem változik.
2. **Hangzások (bal oldalt, lent).** A hangzáskatalógus, 1..22 számozással (gitárhangzások 1-15, basszushangzások
   16-22), mindegyik a hangzása rövid leírásával és egy info ikonnal. Az ikon fölé víve tooltip, kattintásra (vagy egy
   kijelölt hangzáson Enterre / F1-re) egy kis felugró jelenik meg, amely néhány mondatban leírja a hangzás stílusát: mit
   csinál a jelfeldolgozási lánc (erősítő, pedálok, zengető), hogyan szól, mire való, és milyen stílusú énekhez illik
   (pl. „Vintage tube bass: a small vintage tube bass amp into a 1x15: warm, woody, short notes with a soft attack, the
   sound of old country and gospel records. Style: 70s country rock.”). A szöveg a katalógusban a hangzás
   `description`-je. Egy hangzást a fa egy változatsorára húzva beáll a csomag hangzása az adott változathoz; a másik
   hangszer változatára ejtve nem történik semmi (a gitárhangzások a leadhez és a ritmushoz, a basszushangzások a
   basszushoz illenek). Az [alapcsomagok és hangzásaik](https://liptga.github.io/sjj-rocksmith/docs/default-packages.hu.html) oldala (a kép végéről linkelve)
   minden hangzást felsorol a jelfeldolgozási láncával, Volume-jával és stílusával (énekcímek nélkül). A hangzás
   `Volume`-ja egy dB-ben megadott erősítés, amelyet a játék a hangzás kimenetére alkalmaz, és hogy egy hangzás milyen
   hangos, az egész láncon múlik (egy tiszta erősítő 1-2-es gainnel sokkal halkabb, mint egy túlvezérelt ugyanazzal a
   Volume-mal); a katalógus Volume-jai a hangzásokat egymással és az énekkel azonos hangerőn tartják, amelyet a DLC
   Builder -16 LUFS-ra normalizál. A hangzás játékbeli neve a katalógusbeli név.
3. **Eszköztár.** Add package (egy új, nem kész csomagot fűz a kijelölt után, lásd a 8. megjegyzést), Remove package
   (megerősítéssel; le van tiltva, ha csak egy maradt), Up / Down (a kijelölt csomagot mozgatja; a csomagsorokat egymás
   között húzni is lehet), Remove variant (Del és a helyi menü is), Default tone (a kijelölt változatot visszaállítja a
   saját alapértelmezett hangzására). A csomagok száma a jobb végén látszik.
4. **Csomag részletei.** A kijelölt csomagra (vagy a kijelölt hely / változatsor csomagjára):
   - **Name**: egy szabad szöveg, a fában, a dallista oszlopfejlécében és a szerkesztő üzeneteiben látszik. Egyedinek
     kell lennie (levágva és kis-nagybetű nélkül hasonlítva), és nem lehet üres. Az átnevezés nem változtatja meg a
     csomag mappáját és fájlkulcsát (lásd lent), ezért egy átnevezés önmagában semmit sem generál újra.
   - **Színes téglalap**, a beviteli mezőktől jobbra, a négy sor magasságában: a csomag színével kitöltve, a hex kódja
     kicsiben felül. Fölé víve: kék keret, kéz kurzor (`cursor='hand2'`) és a „Click to change” szöveg; egy kattintás
     (vagy Space / Enter, ha fókuszban van) megnyitja a színválasztót (5. megjegyzés).
   - **Title suffix** és **intro heading** H, E és X kiadásra, a régi módon.
   - **Over 5 arrangements, drop the bonus of**: egy csak olvasható legördülő (Lead / Rhythm / Bass, 11. megjegyzés) egy
     szürke tippel mellette.
   - Alatta: a csomag mappa- / fájlkulcsa, csak olvasható. Az első mentéskor rögzül: a név ASCII-vá és kisbetűssé
     téve („Hugó” -> `hugo`, ha foglalt, számmal kiegészítve); a DLC-kulcs-utótagja ennek a legrövidebb szabad
     előtagja, a régi módon. Az arrangement-azonosítók ebből származnak, ezért a név változásakor stabilak maradnak.
   A szerkesztések akkor érvényesülnek, amikor egy mező elveszíti a fókuszt, vagy Enterre, és rögtön frissítik a
   csomagsor szövegét.
5. **Színválasztó.** `tkinter.colorchooser.askcolor(initialcolor=..., title='Colour of "<name>"')`, amely Windowson a
   rendszer színablaka Red / Green / Blue (és Hue / Sat / Lum) mezőkkel és a színképpel; bármelyik szín kiválasztható.
   Egy másik csomag színéhez túl közeli színt (R, G és B mind 24-en belül) üzenettel utasít el, amely megnevezi azt a
   csomagot, és a párbeszédablak újra megnyílik. A színből automatikusan következnek a borító szövegszínei (fehér vagy
   sötét szöveg a szín fénysűrűsége szerint, a címszöveg a szín világos / sötét árnyalata), ezért ezeket nem szerkesztik.
6. **Fa (jobbra).** Három szint: csomag (színes négyzet, név, a H cím és a címutótag a leírás oszlopban) -> a három
   hangszerhelye, Lead, Rhythm, Bass -> a oda ejtett változatok, prioritási sorrendben. A **Tone oszlop minden változat
   hangzását mutatja** (szám és név). Az a sor, amely a változata saját alapértelmezett hangzását játssza, szürke, az,
   amelynek a hangzását ehhez a csomaghoz választották, fekete (egy `ttk.Treeview` nem tud egyetlen cellát színezni,
   ezért az egész sor szürke). Ugyanaz a változat kétszer is szerepelhet egy helyen két hangzással (a Blue lead helye:
   `lead` a `lead_clean`-nel és `lead` a `guitar_12string`-gel); egy olyan helyre ejtett változat, amelyben már van,
   a hangszer következő, a hely által nem használt hangzásával kerül be. Egy összecsukott hely sorban felsorolja a
   változatait a hangzásszámukkal. A sorok színei a régi módon: egy hely első két sora zöld (eljutnak az énekhez: fő,
   bónusz; 1. / 2., ahol az elérhetőség feltételes), a többi sárga („tartalék”, felfelé lép, ha egy fölötte levő
   változat hiányzik egy énekhez). Egy üres hely szürkén ezt írja: „(empty - uses the first package's)”.
   **Lefedettség:** nem minden énekhez van meg minden változat (lead és ritmus változatok: mind a 164 ének; `bass_stem`
   4, `bass_hymn` 13, `bass_dropd` 70, `bass_chords_low` 131, `bass` 147, `bass_chords` 148, `bass_melody_chords` 161).
   Ezért minden helysor megmondja, hány énekhez ad két arrangementet („✔ 2 arrangements in all 164 songs”, a sor zöld,
   vagy pl. „⚠ only 1 arrangement in 149 songs”, a sor narancs), és minden változatsor, hány énekben használják
   ténylegesen („used in 149 songs”; egy tartalék, amelyet sosem érnek el, „never used”). A számok az énekek
   `NNN_report.json` fájljaiból jönnek a főablakban választott nyelven (az egyes énekek `parts`-ja), és minden szerkesztés
   után újraszámolódnak; a még nem generált énekeket kihagyja, és megnevezi a tooltipben. Ha a főablakban nincs nyelv
   választva, nem mutat lefedettséget. Egy hely, amely kevesebbet ad, figyelmeztetés, nem hiba: a Save így is működik (a
   csomagnak ekkor eggyel kevesebb arrangementje van ezekhez az énekekhez, vagy az első csomagéra esik vissza). Az a
   hely, amelynek a bónuszát a csomag elhagyja (11. megjegyzés), ezt a bónuszt hiányzónak számolja, ezért az alapértékekkel
   a legtöbb csomag Lead helye ezt írja: „⚠ only 1 arrangement in 164
   songs”.
7. **Alsó gombok.** Reset to default (a szerkesztőpéldányt a beépített alapértelmezésre cseréli megerősítés után; a
   Save-ig semmi sem íródik ki), Load..., Save as..., Cancel, Save (az alapértelmezett gomb). A Save és a Save as... le
   van tiltva, amíg egy csomag nem kész (8. megjegyzés); az ok pirosan a Cancel bal oldalán áll.
   - **Minimum** megerősítés után a szerkesztőpéldányt egyetlen csomagra cseréli, amelyben csak az alap szóló-, ritmus- és
     basszus-arrangement van (a basszus a magas oktávban is, ez lép a mély helyére, ha egy énekhez az nem készül): énekenként egy fájl, a legkevesebb hely és idő, és a basszussávok (Demucs) sem kellenek
     hozzá. A Save-ig semmi sem íródik ki.
   - **Load...** a szerkesztőpéldányt egy saját csomagfájlra cseréli (kérdés után, ha vannak mentetlen változtatások).
     Az érvénytelen csomagfájlt az ok megadásával elutasítja, és semmi sem változik. A Save-ig semmi sem íródik ki, az
     aztán a szokott módon felsorolja a megváltozott csomagokat.
   - **Save as...** a szerkesztőpéldányt egy általad választott fájlba írja, így több elrendezést is megtarthatsz, vagy
     átadhatsz egyet valakinek. A szerkesztő nyitva marad, és a program csomagjai nem változnak; a program saját fájlja
     (`data/packages.json`) nem választható, azt csak a Save írja. A hangzások nincsenek a fájlban (be vannak építve).
8. **Új csomag.** Az Add package beszúrja a „(new package - needs a name and a colour)” sort egy vonalkázott
   négyzettel, kijelöli, és a fókuszt az üres Name mezőjébe teszi; a színes téglalap vonalkázott, piros szaggatott
   kerettel, és ezt írja: „Pick a colour”. A név beírása kiindulásként kitölti az üres címutótagokat („[<name>]”) és
   címeket („<name>”). A név alatt egy piros sor mondja meg, mi hiányzik még ('Name: "green" is already used by
   "Green"', „Colour: not chosen yet”, 'Colour: too close to the colour of "Blue"'). A mappa- / fájlkulcs sora azt a
   kulcsot mutatja, amelyet a csomag mentéskor kap. A helyei üresen indulnak, ezért az első csomag arrangementjeit
   játssza, amíg változatokat nem ejtenek bele.
9. **Mentés megerősítése**, lásd lent a Save-et.
10. **Az alapcsomag-készlet**: az [alapcsomagok és hangzásaik](https://liptga.github.io/sjj-rocksmith/docs/default-packages.hu.html) táblázata, a kép végéről
    linkelve. Tizenhét, a színéről elnevezett csomag, stílusonként egy (Blue, Orange, Yellow, Red, Purple, Brown, Green, Teal, White, Lavender, Khaki, Olive, Pink, Mint, Coral, Lime, Slate). Mindegyik egy lead, két rhythm és két bass
    arrangementet sorol fel (fő és bónusz), utánuk tartalékokat, amelyek ott kerülnek sorra, ahol egy fő vagy bónusz
    nem készül el egy énekhez, vagy az ének egy másik arrangementjével egyenértékűként kiesett. Egy csomag soha nem
    játssza kétszer ugyanazt: a csak más hangzással ismétlő elem kimarad. Minden arrangementnek ki van írva a
    hangzása, a szólam stílusához választva. Minden alapcsomag énekenként öt arrangementet épít, így egyiknek sem kell
    bónuszt elhagynia (11. megjegyzés); a Lead hely azt mutatja: "only 1 arrangement".
11. **Drop the bonus of** (a Package dobozban, az intro címek alatt).
    A Rocksmith 2014 Remastered csomagonként legfeljebb **öt játszható arrangementet** enged (az ének nem számít); hattal
    összeomlik az ének elhagyásakor (hozzáférési hiba, `c0000005`), vagy elrejti az egyiket az ének listájából (a 11.
    éneknél látták). Egy csomag hangszerenként legfeljebb két arrangementet ad, azaz hatot, ezért ha egy ének hatot kapna,
    a csomag elhagyja az itt választott hangszer bónusz arrangementjét: **Lead** (az alapértelmezés, minden beépített
    csomagé és a beállítás nélküli felhasználói fájlé is), Rhythm vagy Bass. Fő arrangementet sosem hagy el; ha a
    választott hangszernek csak egy arrangementje van egy énekben, a következő hangszer bónusza megy. A választás a csomag
    `drop_bonus`-aként mentődik, és része az ujjlenyomatának, ezért megváltoztatása újragenerálja azt a csomagot (az ok
    „the dropped bonus changed” a mentés megerősítésében). A `tools/make_projects.py` biztonsági hálóként megtagadja egy
    ötnél több arrangementes projekt írását.

## Helyi menü

Egy változatsoron jobb kattintás: Move up, Move down, Remove from slot (Del), Set tone (egy almenü, amely a változat
hangszerének számozott hangzásait sorolja), Default tone, About <variant>. Egy csomagsoron: Add package, Remove package,
Change colour..., Move up / down. Egy helysoron: Remove all variants of the slot.

## Húzás és ejtés

- Az arrangementlistából a fába: a célpont a helysor, egy hely belsejében egy változatsor (elé szúr be), vagy egy
  csomagsor (a húzott változat hangszerének helyéhez fűzi hozzá). Csak a megfelelő hangszer helye fogad el változatot: bármelyik
  más sor fölött a kurzor „nem engedélyezett”-et mutat, és az elengedés nem csinál semmit. Egy kék beszúrási vonal
  mutatja, hová kerül a változat. Egy ejtett változat a saját alapértelmezett hangzását kapja.
- Egy hely egy változatsorának ugyanazon a helyen más pozícióba húzása áthelyezi; ha a listából olyan helyre ejtenek egy
  változatot, amelyben már van, egy második bejegyzést ad hozzá egy másik hangzással (6. megjegyzés). Ugyanaz a változat
  tetszőleges számú csomagban lehet, mindegyikben más hangzással.
- Egy helyen belül: egy változatsor húzása átrendezi (megtartja a hangzását); egy másik csomag ugyanolyan hangszerű helyére
  ejtve oda helyezi át.
- A csomagsorok egymás közti húzása átrendezi a csomagokat. A sorrend számít: az első csomag a forrása az üres helyek
  tartalékának, és a dallista oszlopai követik.
- Hangzások a hangzáslistából változatsorokra, lásd a 2. megjegyzést.
- A húzás közbeni Escape megszakítja.

## Billentyűzet

A Del eltávolítja a kijelölt változatot (egy csomagsoron megkérdezi, eltávolítsa-e a csomagot); a Ctrl+Fel / Ctrl+Le
mozgatja a kijelölt változatot vagy csomagot; az Enter egy arrangement- / hangzássoron megnyitja az infó-felugrót; az
Escape bezárja a felugrókat, megszakítja a húzást, aztán megszakítja a szerkesztőt (a „nem kész” szabály szerint).

## Mentés

1. Ellenőrzés: legalább egy csomag; minden név nem üres és egyedi; minden szín beállítva és nem túl közeli egy másikhoz;
   a mappák és a DLC-kulcs-utótagok egyediek; a címutótagok kiadásonként egyediek (a psarc fájlnév a címből épül); nincs
   üres cím; az első csomagnak mindhárom helyén van legalább egy változat. A hibákat egy üzenetablak sorolja fel a csomag
   és a mező megnevezésével; semmi sem mentődik.
2. Ha az eredmény megegyezik a betöltött beállítással, az ablak egyszerűen bezárul.
3. Különben a szerkesztő kiszámítja, **mely csomagok változtak**, a betöltött és a szerkesztett beállítás csomagonkénti
   ujjlenyomatának összehasonlításával. Egy csomag ujjlenyomata azt fedi le, ami a generált fájljaiba kerül: a színét,
   a címutótagjait és címeit, a helyei változatait (sorrendben) és mindegyik hangzását, e hangzások teljes beállításait,
   és az első csomag helyeit minden olyan saját helyére, amely üres (a tartalék). Nincs benne: a név és a csomagok
   sorrendje (csak a szerkesztőben és a dallistán látszanak). A megváltozott csomagok az újak, az eltávolítottak és azok,
   amelyek ujjlenyomata eltér.
4. Ha egy csomag sem változott (csak a nevek vagy a sorrend), a fájl kérdés nélkül íródik.
5. Különben a megerősítés (a kép „Package layout changed” ablaka) felsorolja a megváltozott csomagokat az okkal (új,
   eltávolított, a szín megváltozott, a <változat> hangzása megváltozott, az arrangementek megváltoztak, a szövegek
   megváltoztak, a fájlkulcs megváltozott: a Load után lehetséges), megnevezi a megtartottakat, és megkérdezi: „Save and
   delete?” (a Cancel visszavisz a szerkesztőhöz).
6. A Save and delete minden nyelven csak a megváltozott csomagok fájljait törli: énekenként az `rs/<lang>/NNN/`-ban a
   csomag projektjét (`<folder>/NNN<suffix>.rs2dlc`, vagy `NNN.rs2dlc` az énekmappában levő csomagnál), borítóját
   (`NNN_cover_<folder>.png`) és vokáljait (`NNN_vocals_<folder>.xml`), és a psarc fájljait a `dlc/<lang>/`-ban (a régi
   címutótag alapján találja meg, ugyanazzal a szabállyal, amelyet a dallista használ). A változat-XML-ek és az
   arrangement-előnézet, amelyeket a csomagok megosztanak, megmaradnak; egy változatot, amelyet korábban egy csomag sem
   használt, a következő START generál. Az üres csomag-almappák megmaradnak. Aztán megíródik a `data/packages.json`, és a
   dallista csomagoszlopai frissülnek.
7. A következő START csak azt generálja újra, ami hiányzik vagy megváltozott: az az ének, amelynek a bemenetei csak a
   csomagbeállításban térnek el, *frissül* (a felvételt nem alakítja át újra, minden szólamot újra felépít, de egy olyan fájlt,
   amelynek a tartalma nem változott, nem ír újra, csak a hiányzó arrangement-előnézetet készíti el; a jelentés „refreshed”-et
   mond), és a `build_dlc.py` csak azokat a projekteket építi, amelyek csomagja hiányzik vagy régebbi a projekt
   bemeneteinél.

## Megvalósítási jegyzetek (Tkinter és a folyamat)

- Az elrendezés a régi: egy `ttk.PanedWindow` a bal kerettel (két `ttk.Treeview`: arrangementek és hangzások) és a jobb
  kerettel (eszköztár, a csomagfa mint `ttk.Treeview` a `('tone', 'desc')` oszlopokkal, a részletek `ttk.LabelFrame`);
  alatta az alsó gombsor.
- Görgetősávok: a csomagfa és mindkét lista automatikusan elrejtőző függőleges görgetősávot kap (`sjjgui/autoscroll.py`;
  a fa jobb szélén vékony sávként rajzolva), csak amíg a soraik nem férnek ki; a fa egy vízszintest is kap alatta, ha az
  oszlopai már nem férnek ki. A húzás és ejtés görgetve is működik: a célsor a látható rész `identify_row`-ja, és a
  fa teteje (vagy a fejléce) / alja néhány pixelén belül tartott húzás soronként görgeti.
- A színes téglalap egy `tk.Frame`, amely egy `tk.Canvas`-t tartalmaz (a szín, a hex kód, a tipp, egy szín nélküli
  csomag vonalkázása) a négy részletsortól jobbra, `cursor='hand2'`; az `<Enter>` / `<Leave>` átkapcsolja a keretét,
  és megmutatja / elrejti a tippet; a `<Button-1>`, `<space>` és `<Return>` hívja a `colorchooser.askcolor`-t. A fa
  színes négyzete egy 12x12-es `tk.PhotoImage` RGB-értékenként, hex kód szerint gyorsítótárazva.
- A dallista nem tud egyedi cellákat színezni egy `ttk.Treeview`-ban; a csomagoszlopa a fejlécben a csomag nevét, a
  cellákban pedig a csomag RGB színéhez legközelebbi Unicode színes négyzetet (kék, zöld, sárga, piros, narancs, lila,
  barna, fekete, fehér) mutatja.
- Séma (`sjjrs/packages.py`, `version: 2`): nincs rögzített paletta; egy csomagnak palettaszín helyett `name`-je és
  `rgb`-je ([r, g, b]) van; egy hely `{variant, tone}` bejegyzések listája (nincsenek csomagonkénti `tones`
  felülírások), és ugyanazon változat második bejegyzésének arrangement-azonosítói a `<variant>#2` szólaméi; a borító
  `text` / `title_text` értékei az `rgb`-ből számolódnak. Egy másik sémájú felhasználói fájlt betöltéskor elutasít (nincs
  átalakítás: csak a beépített alapértelmezés volt valaha használatban). Hangzások: a katalógus minden hangzása
  `in_project: true`-t kap (egy sem támaszkodik többé a DLC Builder beépített alapértékeire). Egy változat arrangement-XML-je
  mindkét bejegyzésnél ugyanaz; csak a projekt hangzása tér el.
- Részleges újragenerálás: a `sjj_rs.code_hash()` nem fedi le a csomagokat; az ének tárolt bemenetei saját hasht
  tartalmaznak a csomagbeállításról, és az az ének, amelynek a bemenetei csak ebben térnek el, frissül (Save 7. lépés):
  minden generált fájl csak akkor íródik, ha a tartalma megváltozott, a már nem beállított csomagok borítói és vokáljai
  törlődnek. A `build_dlc.py` projektenként dönt (a csomagnév, amelyet kap, és a projekt saját bemenetei), így csak a
  törölt vagy megváltozott csomagok épülnek újra.
- Minden szerkesztés a modellen (`tools/sjjgui/packageedit.py`) át megy, amely megmondja, mely sorok „reach” vagy
  „reserve”, mely csomagok nem készek, ellenőriz, kiszámítja az ujjlenyomatokat, és felsorolja a mentéskor törölt
  fájlokat; az ablak csak megjelenít és továbbítja az eseményeket, így az ablaktesztek szintetikus eseményekkel hajthatják
  egy rejtett gyökérben.

---

Ha a drótváz változik, mindhárom nyelven át kell írni: `package-editor-wireframe.html`, `.hu.html`, `.de.html` és a
hozzájuk tartozó `.md`, `.hu.md`, `.de.md` fájlokat.
