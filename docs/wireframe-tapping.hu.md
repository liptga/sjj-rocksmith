# Tap ablak és tap kalibrálás - drótváz és működés

[English](wireframe-tapping.md) | **Magyar** | [Deutsch](wireframe-tapping.de.md)

A drótváz a `docs/wireframe-tapping.hu.html` (böngészőben nyisd meg; egy piros jelölő fölé víve vagy rákattintva
megjelenik a megjegyzése, a tap ablak fölötti két gombbal „megállítva” és „játszik” állapot között lehet váltani). Ez a
fájl azt írja le, mit csinál az ablak minden része. A kód a `TapWindow`, a `ButtonDialog` és a `choose_start` a
`tools/tap_marker.py`-ban, a `CalibrationWindow`, az `OutputGuard` és a `CalibrationsDialog` a `tools/tap_calibration.py`-ban,
a taplista szabályai a `tools/sjjrs/tapedit.py`-ban, az eltolás kiszámítása a `tools/sjjrs/calibration.py`-ban; a főablak
oldala az `App.open_tap_window` / `App.calibrate` / `App.show_calibrations` a `tools/sjj_gui.py`-ban. A háttér a
`tap-marking-checks` skillben van. Az ablakok feliratait a drótváz úgy mutatja,
ahogy a program (angolul) kiírja.

## Hogyan működik a tappolás

A felhasználó végighallgatja egy ének felvételét, és füllel tappolja minden hangkezdetet (szóköz vagy egérgomb). A
tapek adják az ének Rocksmith-arrangementjeinek időzítését: a folyamat a kotta hangjait rájuk fekteti (`sjjrs.taps`,
`sjjrs.plan`). Egy tap azt a pozíciót kapja, amely a billentyű lenyomásának pillanatában **hallható** volt, nem azt,
amelyet az audio callback elért: a stream DAC-időit pufferenként naplózza és interpolálja
(`sjjrs.playpos.heard_position`), Windowson pedig levonja azt az időt is, amelyet a billentyűesemény a Tk sorában
várt. Ezen felül levonja a felhasználó saját reakcióidejét az aktuális hangkimeneten: ezt a kimenet tárolt
**kalibrációja** és az ének ütésfeszesség-pontszáma (`calibration/song_beat_scores.json`) adja
(`calibration.tap_offset_ms`). A mentett tap fájl ezért abszolút hangkezdeteket tartalmaz. Ugyanez a tap képernyő
megvan az androidos appban is (`docs/android-tap-marker.md`); mindkettő ugyanazon szabályok szerint szerkeszt egy tap
fájlt.

A **tévedésből tappolt tapeket** ez az ablak nem javítja. Egy meglévőtől 20 ms-nál közelebbi tapet dupla tapként
figyelmen kívül hagy (`tapedit.DOUBLE_TAP_S`); minden mást úgy tart meg, ahogy tappolták. A javítás később történik a
folyamatban (`sjjrs.tap_fix`): egy énekelt soron belül a tempó majdnem állandó, ezért az a tap, amely messze esik a
szomszédos tapek (kottapozíció szerinti) egyenesétől, az egyenes értékére cserélődik; egy sor utolsó hangján egy
késő tapet csak jelent (lehet ritardando), és az a fájl, amelyben pontosan egy felesleges tap van, azt a tapet
elveszíti. A `tools/tap_check.py` megmondja, mennyire illeszkedik az eredmény a felvételhez. Egy hiányzó tapet vagy
több felesleges tapet itt kézzel kell javítani.

## A tap ablak (1-18. megjegyzés)

1. **Cím** - „Tap song N: <title>”; kalibrált kimeneten az első Play után kiegészül ezzel: „(taps corrected by -38
   ms, <output>)”: az összes tapből levont korrekció és a kimenet (`outputdev` kulcs: `<host API>: <device>`), amelyhez
   tartozik. Az ablak modális `tk.Toplevel`, először 1200 x 800, legalább 800 x 500.
2. **Az első gombsor** - **&#x25C0; Back** (bezárás mentés nélkül, 18. megjegyzés), **Play / Stop**, **Save** (14.
   megjegyzés), **Click: on / off** (lejátszás közben minden korábbi tapnél egy rövid, 1,8 kHz-es kattanás, alapból be
   van kapcsolva: ebből hallja a felhasználó, hogy a tapek a hangokon ülnek-e), és a **Speed** skála 0,1 - 1,0 között
   0,05-ös lépésekben. Kisebb sebességnél a hangmagasság is változik (sima újramintavételezés); a tapek ettől még
   pontosak, mert a pozíciót a falióra alapján számolja. A vége közelében a Play az elejéről indul; az ének végén a
   lejátszás leáll, és a pozíció visszamegy az elejére.
3. **A második sor** - **Continue** (az utolsó tap előtt 2 másodperccel indul), **Start over** (rákérdez, 16.
   megjegyzés, aztán minden tapet töröl, és az elejéről játszik), **&#x23EE; / &#x23ED;** (ugrás az előző / következő
   tapre), **Delete** (a hatókör tapjei, 7. megjegyzés).
4. **A kép** - a felvétel spektrogramja (a drótvázban általános rajz), csempékre vágva, amelyeket egyszer rajzol meg, és
   görgetéskor csak mozgat. Megállítva a húzása vagy az egérgörgő (lépésenként 0,25 másodperc) mozgatja a pozíciót;
   lejátszás közben egy egérgomb lenyomása tap.
5. **A zöld „most” vonal** - balról egyharmadnál; az ablak szélességében az ének hat másodperce látszik. Ami a vonal
   alatt van, azt hallja.
6. **Tap vonalak** - minden tap egy szürke vonal. Megállítva a „most” vonalhoz legközelebbi tap 0,5 másodpercen belül
   **ki van jelölve** (vastag, sárga): a „this” hatókör erre hat.
7. **Hatókör és eltolás** - a „Scope: this” végigléptet a `this` (a kijelölt tap), `this+next` (az és minden későbbi
   tap) és `all` között. A &minus;50 / &minus;10 / +10 / +50 a hatókör tapjeit annyi ezredmásodperccel tolja el; egy
   eltolt tap sosem lép át a szomszédain. A Delete a `this` hatókörrel rögtön töröl; a többivel előbb rákérdez („5 taps
   will be deleted. Are you sure?”). Kijelölt tap nélkül egy hatókör-szerkesztés ezt írja a tippsorba: „Drag the view
   so that a tap lies on the green line.”
8. **Tippsor** - sárga szöveg a gombok alatt 2 másodpercig, pl. „Editing works only while playback is stopped.”, ha
   lejátszás közben nyomnak meg egy szerkesztő gombot (a drótváz „játszik” állapota).
9. **Infódoboz** - a tapek száma, a pozíció (mm:ss.mmm), a „&#x25B6; #87” a kijelölt tapre (csak megállítva), és az
   utolsó három tap a tap fájl sorformátumában.
10. **Szövegsorok** - az előző, az aktuális (félkövér, fehér) és a következő sor a pozíciónál, a jw.org sormarkereiből és
    a GUI nyelvének énekszövegeiből (itt álszótagok). Markeradatok nélkül: „(no paragraph sync data for this song)”;
    szöveg nélkül: „(no lyrics text for this song)”.
11. **Tekerősáv** - a pozíciót mutatja; húzása szünetelteti a lejátszást, és az elengedéskor az új pozíciótól játszik
    tovább.
12. **Ablakméret** - a pozíció, a méret és a maximalizált állapot megmarad (`tap` a GUI beállításaiban). Amíg az ablak
    nyitva van, a program magas prioritással és 1 ms-os időzítővel fut, hogy a görgetés sima maradjon.
13. **Billentyűzet** - a szóköz az ablak minden elemére rá van kötve, és sosem nyomja meg a fókuszban levő gombot:
    lejátszás közben tap, megállítva nem csinál semmit. Escape = &#x25C0; Back.
14. **Save** - leállítja a lejátszást, megírja a `data/mp3/sjjm_H_NNN_marks.txt` fájlt (mindig a magyar felvétel tap
    fájlja, amelyet minden kiadás használ), és bezár; a főablak frissíti a dallistáját, és naplózza: „Song N: tap file
    saved (K taps).”. Semmi sem mentődik automatikusan (a telefonnal ellentétben).
15. **Egy tapekkel rendelkező ének megnyitása** (`choose_start`) - „Song N: K taps / Last tap: ...”, a **Continue**
    (az utolsó tap előtt 2 másodperccel nyit), **Edit** (az elejénél nyit), **Start over** (rákérdez: „All K taps will
    be deleted (the file changes only when you press Save). Are you sure?”, Delete / Cancel; a tapek csak az ablakban
    törlődnek) és **Cancel** (nem nyílik meg) gombokkal. A tap nélküli ének kérdés nélkül az elejénél nyílik meg.
16. **Start over / Delete kérdések** - `ButtonDialog`: egy kis modális kérdés saját gombfeliratokkal (az első kapja a
    fókuszt; a bezárása vagy az Escape = nincs választás).
17. **Bezárógomb** - ugyanaz, mint a &#x25C0; Back.
18. **Elvetési kérdés** - a &#x25C0; Back, az Escape vagy a bezárógomb megváltozott tapekkel rákérdez: „Discard the
    changes of song N?” (Discard / Cancel); változás nélkül az ablak rögtön bezárul, és a főablak naplózza: „Song N:
    closed without saving.”.

## Előbb kalibrálni (19-20. megjegyzés)

Hogy egy tap mennyivel késik, a felhasználótól és a hangkimenettől (annak késleltetésétől) függ, ezért minden kimenetet
egyszer kalibrálni kell, és az eredmény kimenetenként tárolódik (`data/tap_calibration.json`, kulcs: `<host API>:
<device name>`).

19. **A főablakból** - egy Tap File jelre kattintva először beolvassa az aktuális kimenetet; ha annak nincs
    kalibrációja, a konzol ezt kiírja, megnyílik a kalibráló ablak, és egy elmentett kalibráció után az ének a szokásos
    módon megnyílik (egy megszakított nem nyit meg semmit).
20. **A tap ablak Play gombjából** - minden Play újra beolvassa a kimenetet (egy kimenet megváltozhat, amíg az ablak
    nyitva van, pl. fejhallgatót dugnak be). Kalibráció nélküli kimeneten semmi sem szól, és az „Audio output changed”
    kérdés a **Calibrate** (megnyitja a kalibráló ablakot a tap ablak fölött; utána a tap ablak visszakapja a modális
    fogást, és a Play működik) vagy a **Cancel** lehetőséget kínálja.

## A kalibráló ablak (21-28. megjegyzés)

Ugyanaz a tap képernyő, a szerkesztő gombok helyén a kalibrálás folyamatával. Az anyag a `calibration/`
(`tools/make_calibration.py`): egy metronómsáv és három rövid zenekari darab pontosan ismert hangkezdetekkel (a
`_marks.txt`-jeik), mindegyik a saját ütésfeszesség-pontszámával. A tapeket nyersen rögzíti (csak a Tk sorának
késleltetését vonja le).

21. **Gombok** - **&#x25C0; Cancel** (27. megjegyzés), **&#x25B6; Tap / Stop** (a Stop eldobja a menetet), **Again**
    (újraindítja az aktuális darabot), és a **1..4** darabgombok: a `[n]` a képernyőn levő darab, a &#x2713; egy
    eredménnyel rendelkező darabot jelöl. Bármelyik darab bármennyiszer újra felvehető.
22. **Egy darab tappolása** - a szóköz vagy a &#x25B6; Tap az elejéről indítja a darabot, és minden tap rögtön számít
    (nincs hallgatós menet); a sebesség 1,00, a kattanás ki van kapcsolva, a kép nem húzható, a tekerősáv csak a
    haladást mutatja. Egy darab, amely a végére ér, megtartja a tapeket eredményként, és a következő eredmény nélküli
    darab jön.
23. **Szövegsorok** - „Piece n of 4 (beat tightness b)”, „(done - tap it again to replace it)”, ha már van eredménye, a
    darab címe, és hogy mit kell tappolni („Tap every note of the melody (clarinet) - Space or a mouse button, from
    the start to the end.”).
24. **Eredmény** - ha minden darabnak van eredménye, a képernyő a kimenetet, a „Your tap delay: +38 ms” sort (pozitív:
    a felhasználó a hang után tappol), a standard hibát és az illesztett tapek számát mutatja, darabonként pedig az
    ütéspontszámát, a tapeket, az illesztett / referenciahangokat, a lefedettséget, a medián eltolást, a MAD-ot, az SE-t
    és hogy érvényes-e.
25. **Jó-e** - jó = minden darab érvényes (hangjainak legalább 80 %-a illesztve és legfeljebb 40 ms MAD) és legfeljebb 5
    ms standard hiba: „The calibration is good. Save stores it for this output.”. Különben az ok sárgával látszik (a
    drótváz alul példaként mutat ilyen sort), és a Save le van tiltva. Ha a darabok eltolásai követik az ütésfeszességüket,
    a „The delay depends on the beat tightness: ...” sor mutatja az énekekhez használt illesztést.
26. **Eredménygombok** - **Repeat failing pieces** (vagy „Repeat all pieces”, ha egy sem hibás, de a hiba túl nagy;
    csak akkor látszik, ha nem jó) eldobja ezeket az eredményeket, és újra végigmegy rajtuk; a **Back to the pieces**
    minden eredményt megtartva visszatér; a **Save** elmenti a kalibrációt a kimenetre, és bezár (a főablak naplózza:
    „Tap calibration saved for ...”); a **Cancel** (27. megjegyzés).
27. **Megszakítási kérdés** - ha már tappoltak valamit, a &#x25C0; Cancel / Cancel / a bezárógomb rákérdez: „Cancel the
    calibration? Its taps are lost.” (Cancel calibration / Go on).
28. **A kimenet megváltozott a kalibrálás közben** - a kalibráció egy kimenethez tartozik: az eredmények elvesznek, és
    az új kimenetre az 1. darabnál kezdődik újra. Ha az anyag nem tölthető be, egy hibaablak ezt közli, és semmi sem
    nyílik meg.

## A Calibration gomb (29. megjegyzés)

29. **Tap calibrations** (`CalibrationsDialog`, a főablak „Calibration” gombja a Tap File tipp mellett) - elmagyarázza,
    miért vannak kalibrációk, megnevezi az aktuális kimenetet, és felsorolja a gép minden tárolt kalibrációját (Output,
    Tap delay, SE, Date; az aktuális kimenet sora félkövér). A **Calibrate the current output** bezárja a listát, és
    megnyitja a kalibráló ablakot; a **Close** / Escape bezárja.

## Nincs szerzői jogvédett tartalom

Az énekcím álcím („Song title 012”), a szövegsorok álszótagok, a képek általános rajzok (nincs valódi felvétel
spektrogramja), a kimenetek nevei példák. A kalibráló darabok címei a program saját anyagai (`calibration/`, a
számára szintetizált közkincs dallamok). A `tests/test_wireframes.py` ezt minden drótvázra ellenőrzi.

---

Ha a drótváz változik, mindhárom nyelven át kell írni: `wireframe-tapping.html`, `.hu.html`, `.de.html` és a hozzájuk
tartozó `.md`, `.hu.md`, `.de.md` fájlokat.
