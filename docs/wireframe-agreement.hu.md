# Személyes használati megállapodás - drótváz és működés

[English](wireframe-agreement.md) | **Magyar** | [Deutsch](wireframe-agreement.de.md)

A drótváz a `docs/wireframe-agreement.hu.html` (böngészőben nyisd meg; egy piros jelölő fölé víve vagy rákattintva
megjelenik a megjegyzése, a jelölőnégyzetre kattintva az ablak a két állapota között vált). Ez a fájl azt írja le, mit
csinál az ablak minden része. A kód az `agreement_dialog` a `tools/sjjgui/dialogs.py`-ban, amelyet az `App.begin`
hív a `tools/sjj_gui.py`-ban. Az ablak feliratait a drótváz úgy mutatja, ahogy a program magyarul kiírja (az ablak a Windows nyelvén nyílik meg, és a 3. pont
legördülő listájával átváltható).

## Mikor jelenik meg

A program **minden indításakor** (`start.cmd` -> `tools/sjj_gui.py`), mielőtt bármi más történne: a követelményeket
csak az elfogadás után ellenőrzi. A választ soha nem tárolja, ezért a megállapodást a következő indításkor újra
megkérdezi. Modális `tk.Toplevel` (címe magyarul „Személyes felhasználási megállapodás”, `transient` + `grab_set` a főablak fölött), és az
`agreement_dialog` csak az ablak bezárásakor tér vissza.

## Megjegyzések

1. **A megállapodás szövege** - a program saját `AGREEMENT` szövege (`sjjgui.dialogs.AGREEMENT`), a drótvázban teljes
   egészében idézve: mit olvas be és mit állít elő a program, hogy nincs jogi kapcsolata a jw.org-gal, hogyan készült, a
   személyes használat öt pontja (a generált fájlokat semmilyen módon nem szabad megosztani, videóként vagy
   streamként sem), hogy magát a programot szabad megosztani, és a licenc. Csak olvasható, sortöréses `tk.Text`;
   kitölti azt a magasságot, amelyet a lenti sorok meghagynak. A szöveg angolul, magyarul és németül létezik
   (`sjjgui.agreement_texts`); a drótváz a magyart idézi.
2. **Görgetősáv** - automatikusan elrejtőző függőleges görgetősáv (`sjjgui.autoscroll.scrolled_text`): csak akkor
   látszik, ha a szöveg nem fér ki az ablakban (mint a drótvázban az első induláskori méretnél), elrejtődik, ha az
   ablak elég magas. A szöveg alatti sorok kerülnek be először, ezért ha az ablak kisebb lesz, a szöveg zsugorodik és
   görgethető; a link, a jelölőnégyzet és a gombok mindig láthatók maradnak.
3. **Nyelvválasztó** - „Language / Nyelv / Sprache”: English, Magyar vagy Deutsch. Az ablak a Windows nyelvén nyílik meg
   (`sjjgui.agreement_texts.default_language`): magyarul vagy németül, ha a Windows ezek egyikére van állítva,
   különben angolul. Másik nyelv választása azonnal átváltja a fenti szöveget, az ablak címét, a licenclinket, a
   jelölőnégyzetet és a két gombot (a szövegek a `sjjgui.agreement_texts`-ben vannak; az angol szöveg a mérvadó). A
   program többi része nincs lefordítva, a választást nem tárolja. A drótváz a magyar szövegeket mutatja.
4. **„A teljes licenc elolvasása (LICENSE.hu.md)”** - linknek formázott felirat (angolul „Read the full license (LICENSE.md)”, németül „Die vollständige Lizenz lesen (LICENSE.de.md)”);
   kattintásra a választott nyelvű licenc nyílik meg az alapértelmezett böngészőben: a kiadás a `.md` mellé tett
   `LICENSE.html` (`.hu.` / `.de.`) oldalt, git-klónban a `data/LICENSE.html`-be renderelt `.md`-t
   (`sjjgui.settings.license_page`). A megállapodás nyitva marad.
5. **Jelölőnégyzet** „A fájlokat csak személyes célra használom, és senkivel nem osztom meg őket.” - induláskor
   nincs kipipálva. A kipipálása engedélyezi az „Elfogadom, tovább” gombot; a pipa levétele újra letiltja.
6. **Elutasítom** / **Elfogadom, tovább** - az „Elfogadom, tovább” le van tiltva, amíg a jelölőnégyzet nincs
   kipipálva. Az „Elfogadom, tovább” gomb bezárja az ablakot, és a program folytatódik: a konzol kiírja, hogy „Agreement accepted.
   Generated files are for personal use only and must not be shared.”, és elindul a követelmények ellenőrzése
   („Checking the requirements...”). Az „Elutasítom” gomb bezárja az ablakot, a főablak megsemmisül, és a program véget ér.
7. **Az ablak bezárógombja** - ugyanaz, mint az „Elutasítom”.
8. **Megjegyzett ablakméret** - először az ablak 720 x 640 (`AGREEMENT_SIZE`), a képernyő közepén; a legkisebb mérete
   640 x 600 (`AGREEMENT_MIN`, ez a régebbi verziók által megjegyzett 640 x 520-at is megnöveli). Minden bezáráskor
   („Elfogadom, tovább”, „Elutasítom” vagy a bezárógomb) a pozíciója, mérete és maximalizált állapota mentődik a GUI beállításaiba
   (`geometry_agreement` / `state_agreement`, `sjjrs.winpos.save_window`), és a következő indításkor visszaáll
   (`place_window`).

## Billentyűzet

Nincsenek saját gyorsbillentyűk (az Enter és az Escape nem csinál semmit); a szóköz átkapcsolja a fókuszban levő
jelölőnégyzetet, vagy megnyomja a fókuszban levő gombot, mint minden ttk elemnél.

## Nincs szerzői jogvédett tartalom

A drótváz csak a program saját szövegeit mutatja. Nem tartalmaz énekcímet, dalszöveget, a jw.org-tól származó szöveget,
logót vagy képet; ezt a `tests/test_wireframes.py` minden drótvázra ellenőrzi.

---

Ha a drótváz változik, mindhárom nyelven át kell írni: `wireframe-agreement.html`, `.hu.html`, `.de.html` és a hozzájuk
tartozó `.md`, `.hu.md`, `.de.md` fájlokat.
