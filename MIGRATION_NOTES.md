# Következő változat (a 4.35 után) — minden metódust az AI ír a service-ben, tippekkel; entity és üres repository; valódi mentés, Forms-sorrend

- **Az aláírás nélküli adatbázis-rutin már nem állítja meg a javaslatot: a kód a nevével hívja, TODO-val jelölve.**
  Eddig a modell a MISSING alá írta az olyan eljárást vagy függvényt, amelynek az aláírása nincs a schema.json-ban,
  és a vázlat nem volt beilleszthető. Most a service a rutint a nevével hívja az adatbázisban, ahogy a Forms-kód:
  `DbRoutine.call(entityManager, "PKG.PROC", a, b)` (a hívás utáni paraméterértékekkel, így az OUT paraméter is
  visszaírható) és `DbRoutine.function(entityManager, "PKG.FUNC", a)`.
  - Az új `CommonMigrateTools.DbRoutine` (10. változat) az első hívásnál feloldja a nevet, ahogy a PL/SQL
    (`DBMS_UTILITY.NAME_RESOLVE`: szinonima, aktuális séma), és az `ALL_ARGUMENTS`-ből kiolvassa a paraméterek
    irányát és típusát. A hívás az EntityManager kapcsolatán, a modul többi SQL-jével egy tranzakcióban fut
    (Hibernate). A PL/SQL BOOLEAN eredmény és bemenő paraméter is működik (`IF ank_jog.irhat THEN`).
  - Ha a rutin nincs az adatbázisban (például a form csatolt könyvtárában van), a hívás érthető hibát ad (501), és
    megnevezi a rutint. Túlterhelt, BOOLEAN kimenő vagy JDBC-n át nem átadható típusú paraméternél ugyanígy.
  - A migrátor minden ilyen hívás fölé TODO-sort ír (`// TODO: ellenőrizetlen adatbázis-rutin: …`); ha a form
    csatolt könyvtárat használ, a nevét is (a Forms előbb ott keresi a rutint). A felület külön dobozban mutatja
    őket, a javaslat beilleszthető.
  - Ha a modell kihagyja a rutin hívását, vagy a hívás helyett a MISSING alá írja, pontos javítási kérés megy
    vissza. A reviewed aláírású rutin (dictionary-import) továbbra is típusos hívást kap, TODO nélkül.
  - Az SQL-utasításon belül hívott függvény (`SELECT pkg.f(x) … FROM …`) eddig hiányzó forrásnak számított, pedig
    az SQL-lel együtt az adatbázisban fut. Most nem kerül a hiányzók közé.
  - A felületen a hiányzó források listája egyszer jelenik meg (eddig a figyelmeztetések között is).
- **Az AI nem adhat le olyan kódot, amely létre nem hozott változót használ.** Ez eddig csak a céges projekt
  fordításakor derült ki (`cannot find symbol`): a migrátor csak a szintaxist ellenőrizte. Most a végső kódban (a
  helyi javítások után) metódusonként és blokk-hatókörrel megkeresi a deklarálatlan neveket és a meg nem írt
  metódusok hívását. Ilyen például egy lefordított PL/SQL-változó (`lekSql`), egy `if`-ben deklarált, utána használt
  név, vagy egy segédmetódusba át nem adott érték (`values`).
  - Ha az érték egyértelmű, helyben deklarálja az első használat elé, abba a blokkba, amely minden használatot
    tartalmaz. Ilyen a java-variables.json változója, vagy a gomb képernyőértéke, amelyet a feladat Forms-kódja
    olvas (`ubiIgkod` → `PlsqlValues.text(values, "V_MY_ADLAP", "UBI_IGKOD")`).
  - Minden mást pontos javítási kéréssel küld vissza a modellnek (a név és a metódus).
  - A javítási körök alapszáma 2 helyett 3 (a pontosság fontosabb a sebességnél). A webes beállításban már elmentett
    érték marad; a **Próbálkozások** mezőben 3-ra állítható.
  - A system prompt egy rövid, általános szabályt kapott: minden változó abban a metódusban és blokkban legyen
    deklarálva, ahol minden használata van; a segédmetódus paraméterként kapja meg az értékeit.
  - A gomb válaszának ellenőrzése mostantól a képernyő összes értékének típusát ismeri (eddig csak a lekérdezett
    blokkét), így a `:BLOKK.MEZŐ` kötése is pontos típust kap.
- **A lekérdezőgomb lefut akkor is, ha a lekérdezett blokknak nincs elsődleges kulcsa.** AI módban a kulcs nélküli
  blokk eddig semmilyen adatvégpontot nem kapott, ezért a gomb sima akció lett. Az AI a WHERE-t parancsként küldte
  vissza (`SET_BLOCK_PROPERTY`, `EXECUTE_QUERY`), a képernyő ezt nem tudta lefuttatni, így lekérdezés sem indult. Az
  olvasáshoz nem kell kulcs: a blokk most megkapja a listáját (keresését), a gomb a sorait adja vissza
  (`PageResult<Row>`). Új rekordhoz, módosításhoz, törléshez és a JPA Domainhez továbbra is kulcs kell.
  - A képernyő a WHERE-szövegben hivatkozott mezőket is elküldi (például `:V_MY_ADLAP.ubi_igkod` egy futáskor
    összerakott `DEFAULT_WHERE`-ben). A Forms ezeket a lekérdezéskor köti; eddig kimaradtak, így a szűrő `NULL`-lal
    futott volna.
  - Az AI az eredeti Forms-kódot PL/SQL-megjegyzések nélkül kapja. A kikommentezett régi változatot (`/* … */`)
    eddig élő kódként fordította le (például egy már nem használt kódátalakítást). A prompt így rövidebb is; a
    Java-fájl régiója szó szerint megmarad.
  - A migrátor által pótolt `setParameter`-hívások a lánc saját soraiba kerülnek, ha a lánc a következő sorban
    folytatódik, vagy a sor túl hosszú lenne (PMD: 120 karakter).
- **Céges módban a képernyő a válaszborítékból olvas: a LOV-lista nem üres.** A WBS a választ `RestResponseDto`
  borítékban adja, az adat egy szinttel lejjebb van. A képernyő a `res.rows`-t olvasta, ezért a LOV-lista üres
  maradt, holott a `WFF.debug` kiírta a sorokat. A lekérdező gomboknál ezt eddig csak egy TODO jelezte. Most minden
  válaszolvasás (lekérdezés, LOV, mentés, gombválasz) a `migrationData` segéden megy át. Ez a boríték alatti
  objektumot adja, amelyben a válasz várt mezői vannak, a boríték mezőneveitől függetlenül; boríték nélkül maga a
  válasz. A Java asszisztensnél új ellenőrzés figyeli, hogy a LOV-metódus pontosan azokkal az oszlopnevekkel adja a
  sorokat, amelyekkel a képernyő olvassa (`LovQuery.rows(rows, "KOD", "NEV")`); eltérésnél javítási kérés megy
  vissza.
- **A LOV-os mező lenyíló lista, autocomplete nincs.** Az autocomplete kikerült a választható widgetek közül (a
  modell, a widgettérkép, a képernyő-felülbírálás és a régi generátorok is). A LOV-os mező `select` (`type: 'dropdown'`),
  az opciói a LOV-végpont sorai. A `load<Mező>Options` kéri le őket beírt szöveg nélkül, legfeljebb 500 sort, amikor a
  mező régiója elkészül, és újra, ha a LOV egy paraméterként olvasott képernyőmezője változik. Újra csak változott
  paraméterrel kér, ezért az űrlapblokk újrakibocsátott FormGroupja nem okoz ciklust. Az opciókat az `FBU.modifyStructure`
  teszi a mezőre. Egy korábbi `autocomplete` felülbírálás vagy widgettérkép-bejegyzés `select`-ként érvényes. A
  migrációs jegyzet a LOV-végpontot már hívottnak mutatja, a mező hosszkorlátját pedig teljesítettnek (csak a lista
  értékei választhatók).
- **A LOV-lista elemei tényleg megjelennek a mezőben.** A LOV-végpont válasza megjött, a lista mégis üres
  maradt. Az űrlapblokk csak a teljesen felülírt struktúrát veszi észre, a benne módosított mezőt nem (az új tömb
  sem volt elég). Most a céges `FBU.modifyStructure` (`wf-structure`) cseréli le a régió struktúráját. Az `FBU` a
  `java-imports.json`-ból kapja az importját, vagy a többi céges névvel együtt TODO-sorban áll. A frontend
  AI-átírás szabálya is kimondja, hogy ezek a hívások maradnak.
- **Az AI-metódus kommentje többet mond el a Forms-kódról.** A gomb kommentje a képernyő értékeit típussal adja
  (`RENDELES.ID (szám)`), és külön sorban felsorolja, mit ír vissza a képernyőre. A hívott helyi eljárások
  értékadásai is benne vannak: ezt a modell a csomag kódjából eddig gyakran nem rakta össze. A gomb és a hook
  kommentje megnevezi a modulon kívüli hívásokat is: adatbázis-rutin vagy nem csatolt könyvtár, zárójel nélküli
  csomagfüggvény is (`IF ank_jog.irhat THEN`). Ezeknek a kódja nem látszik, a modell ne találja ki a működésüket.
  Megnevezi a Forms-csomagváltozókat is (`RENDELES_PKG.G_UTOLSO (írja)`), amelyeket a Forms a hívások között
  megőriz, a Java-szolgáltatás nem. A felderítés az `INSERT INTO t alias (…)` aliasát már nem veszi hívásnak, és
  több Oracle SQL-függvényt (`ADD_MONTHS`, `GREATEST`, `REGEXP_*`, `LISTAGG`, `RAISE_APPLICATION_ERROR` …)
  beépítettként ismer.
- **A LOV a beírt szövegre szűr a Forms2XML exportjánál is, és a tipp csak az SQL saját paramétereit nevezi meg.**
  A LOV megjelenített oszlopát a migrátor csak a leképezés `ColumnName` attribútumából olvasta, a Forms2XML viszont a
  `Name`-ben adja. Üres oszloppal a LOV SQL-je nem kapott `:term` szűrést (a LOV nem szűrt a beírt szövegre), a tipp
  mégis `:term = request.term()`-et írt. Az AI ezt kötötte, és futáskor jött a hiba: „Could not locate named
  parameter [term], expecting one of [limit]”. Most:
  - a migrátor a `Name`-et is olvassa, a minősített oszlopnevet a select-lista címkéjére rövidíti;
  - a tipp paraméterei és a „szűrve” fejléc magából az SQL-ből jönnek;
  - a `String sql = LOV_X_SQL;` helyi név is a konstans, így az SQL-ben nem szereplő kötést a javítás törli;
  - a csak a kérést olvasó, használatlan változó (`String term = request.getTerm();`) is törlődik;
  - a `CommonMigrateTools.LovQuery.limit(...)` alakú hívás importot kap.
- **A promptban nincs egy-egy esetre szabott szabály.** A kötés, a `?:` darab és a Forms-hivatkozás javítása
  általános és determinisztikus, ezért a hozzájuk korábban betett promptsorok kikerültek: a feltételes darab
  `Map`-es mintája, a lekérdezőgomb `:ubiKod` példája és a `:BLOKK.MEZŐ`-tipp.
- **A `?:`-tal választott SQL-darab nem akasztja meg a kötéseket.** Egy `.append(e04 != null ? "AIT_E04 = :e04 and " :
  "")` darab miatt a migrátor eddig az egész lekérdezést kihagyta, szó nélkül. A `:ubiIgkod` sem kapott értéket, a
  változója használatlan maradt (PMD). Ugyanez történt, ha a `?:` előtti szöveg paraméterrel végződött
  (`":nev" + (…)`), mert ezt futáskor képzett névnek vette. Most a mondat többi neve a szokásos módon kötődik, az ág
  neve ugyanazzal a feltétellel (`if (e04 != null) { sqlParams.put(…); }`). A teljesen minősített típusú változót
  (`java.math.BigDecimal x = …`) is felismeri. Amit nem tud végigkövetni, arról figyelmeztet.
- **A Forms `:BLOKK.MEZŐ` hivatkozása a Java SQL-ben nevesített paraméter lesz, a képernyőérték változójával
  kötve.** A modell a `DEFAULT_WHERE` szövegét szó szerint átvette (`AIT_ILLIGAZ_KOD = :v_elek_adlap.ubi_igkod`).
  Ezt a Forms tölti ki, az Oracle és a JPA nem; a kiolvasott változó pedig használatlan maradt (PMD). Most a
  hivatkozás neve az a változó, amelybe a modell az értéket kiolvasta (`:ubiIgkod`), és onnan kötődik. Ha nincs
  ilyen, az érték helyben jön (`PlsqlValues.text/number(values, "BLOKK", "MEZŐ")`, `:GLOBAL.X`-nél a kérés
  paramétere, hookban a `row` mezője). Korábban a migrátor a `:V_ELEK_ADLAP`-ot paraméternek vette, és ilyen nevű
  változót kért a modelltől.
- **A Java asszisztens csak azon akad el, ami tényleg hibás.** Újabb AI-hívást (és két hívás után hibás vázlatot)
  csak az okoz, ami nem fordulna le, biztosan hibát adna futáskor, vagy biztonsági kérdés. A többit a migrátor
  helyben javítja vagy figyelmeztetéssel mutatja:
  - a service saját mezői és a java-variables.json `autowired` mezői (`formsCommonsRepository`) ismert mezők;
    korábban „ismeretlen repository” hiba lett belőlük, akkor is, ha a migrátor saját cseréje írta a kódba;
  - a metódus mellé írt literál-konstans (`private static final String SQL = "…"`) értéke a kódba kerül; korábban
    szó nélkül kimaradt, és a kód nem fordult volna le;
  - a megírt SQL-ben nem szereplő névre hívott `setParameter` törlődik (figyelmeztetéssel);
  - a hookok sorrendje csak figyelmeztetés; a `// REPOSITORY` blokk `service` módban és a modell saját
    rutin-metódusa kimarad; a literálon hívott `.formatted(x)` `String.format`-ra javul.
- **Gyorsabb és pontosabb prompt.** Minden feladattól független szabály (Java 11/PMD, Oracle-szemantika, az
  adatbázis-szabály, a kódstílus) a system promptba került. Azt az Ollama modellbetöltésenként egyszer dolgozza fel,
  így a feladatonként feldolgozandó rész 25–43%-kal rövidebb. Az adatvégpontok szabályai a művelethez igazodnak: a
  lista és a LOV nem kap mezőellenőrzési és zárolási utasítást. A konstansok SQL-jét a prompt nem ismétli, csak
  megnevezi, így nincs mit újragépelni. A gombok képernyőérték-szabálya a null-biztos `PlsqlValues`-t ajánlja.
- **A LOV `:term` tippje érthető, és a projekt régi `CommonMigrateTools.java`-jára figyelmeztet a migrátor.** A
  `:term` a mezőbe gépelt szöveg; a tipp most ezt mondja, és nem kér hozzá segédet. A `LovQuery` (és a
  `SqlValues.bind`/`text`) a `CommonMigrateTools` 7–9. változatában jelent meg. Ez a közös fájl nem települ a
  modulokkal, így egy korábban letöltött példány mellett a kód nem fordul le. Ha a projekt mappái be vannak
  állítva, a Java asszisztens minden javaslatnál szól, ha a projektben régebbi változat van; a friss a modul
  `backend/CL/CommonMigrateTools.java` fájlja.
- **A LOV javaslatai megjelennek a mezőben.** A lekérdezés jó volt, de a javaslatok a struktúratömbön belül
  módosultak, az űrlapblokk signal-inputja ezt nem vette észre. Most új tömb kerül vissza, az érintett elem új
  objektumként.
- **A natív SQL minden `:név` paramétere ott kap értéket, ahol a darabja az SQL-be kerül: általánosan, nem egy
  esetre.** A kis modell az SQL-t jól írja, de a paraméterek könyvelését elrontja, főleg ha a Forms `DEFAULT_WHERE`-jéhez
  hasonlóan darabokból rakja össze. Elfelejti a `setParameter`-t (a változó használatlan marad, PMD), a feltételes
  darab paraméterét mindig köti (hamis feltételnél Hibernate-hiba), vagy fordítva. A migrátor most minden
  lekérdezésnél végigköveti az SQL darabjait: literál, konstans, `String` / `StringBuilder` / `List<String>`, egymásból
  építve is (`sql.append(where)`, `String.join(" AND ", feltetelek)`). Mindegyiknél tudja, milyen feltétel alatt kerül
  az SQL-be, és látja a kötéseket is (`setParameter` a láncon vagy a változón, `Map`-be tett értékek). A rossz vagy
  hiányzó kötést helyben javítja, AI-hívás nélkül:
  - a mindig jelen lévő darab paraméterét a lekérdezésen köti;
  - a feltételesét egy `Map`-ben, közvetlenül a darab mellett (`sqlParams.put(...)`, majd
    `sqlParams.forEach(query::setParameter)`). Ez sima Java, segédosztály nélkül.

  Az érték forrása, sorrendben: a modell saját kötése (ha ott elérhető), az azonos nevű változó, a java-variables.json
  bejegyzése. Ha egyik sincs, a modell pontos javítási kérést kap. Nem nyúl a futáskor képzett paraméternévhez
  (`":p" + i`), az újrakezdett builderhez és a helyes kötéshez (az if/else ágakban külön értékkel kötöttet is
  helyesnek látja). A használatlan, csak képernyőértéket olvasó változót törli (PMD).
- **java-variables.json az AI által írt metódusokban is.** A térkép eddig csak a determinisztikus kódban működött.
  Most az AI változóját is utólag kicseréli (import és `@Autowired` mezővel), AI-hívás nélkül; ha a modell nem is
  hozott létre változót a paraméterhez, a kötés a bejegyzés kifejezését kapja.

- **A gyorsítótár törlése a Java asszisztens válaszait is törli, az Újrapróbálás új AI-hívás.** Az „AI-gyorsítótár
  törlése” gomb eddig csak a generálás gyorsítótárát (`<adatmappa>/cache`) ürítette, a Java asszisztens tárolt
  válaszait (`<adatmappa>/assistant-cache`) nem, így a végpontok továbbra is a régi válaszokból készültek. Most mindkettőt
  törli. Az AI-munkasor „Újrapróbálás (sikertelenek is)” gombja nem a tárolt választ veszi elő, hanem újra kérdezi a
  modellt; az automatikus futások továbbra is használják a gyorsítótárat.

- **A gyorsítótárból jövő válasz is a mai ellenőrzéseken megy át, és a felület jelzi.** Ugyanarra a kérésre (azonos
  prompt, modell, beállítás) a migrátor nem hív AI-t, hanem a korábbi választ adja: a futás azonnal „kész” lett, és
  ezt semmi nem jelezte. A gyorsítótár ráadásul a korábban *feldolgozott* választ adta vissza, így egy frissítés után
  az új ellenőrzések és javítások le sem futottak rajta. Most a modell nyers válasza fut újra az aktuális logikán; ha
  így nem fogadható el, új AI-hívás történik. A befejezett futások listája („gyorsítótárból, nem volt AI-hívás”) és
  a javaslat panelje is kiírja.

- **Az SQL-konstans nem ismétli az SQL-t.** A konstans fölé nem kerül a migrátor saját kommentje, és beillesztés után
  a megtartott `//region AI-feladat` tippekben az SQL helyén a konstans neve áll (a hosszú sor újratördelve). Így a
  metódus SQL-je egyszer szerepel a fájlban. A region kommentek egyébként változatlanok maradnak.

- **Az adatvégpontok és a LOV-ok SQL-je: konstansok, Oracle szerinti összehasonlítás, helyi javítás.**
  - *A hiba:* egy hosszabb LOV-lekérdezés két hívás után is hibás vázlat maradt („A feladat SQL-utasítása hiányzik vagy
    megváltozott”). Az ellenőrzés betűre várta vissza a megjegyzés SQL-jét (csak a szóközt és a kis- és nagybetűt
    hagyta figyelmen kívül). Elutasította a helyes másolatot (elhagyott `--` megjegyzés, `AS` az alias előtt, soronként
    darabolt szöveg), és elfogadta a hibásat: egysoros szövegben a `--` az utána következő SQL-t kikommentezi.
  - *Most:* a végpontok SQL-je a service konstansa (`LOV_INPTIP_SQL`, `UPDATE_X_LOCK_SQL` …). A prompt felsorolja
    őket, a modell név szerint futtatja őket, a migrátor deklarálja a használtakat, a már generált modulokban is. Az
    összehasonlítás tokenenként történik, a megjegyzéseket úgy hagyja el, ahogy az Oracle. Az eltérő, de egyértelműen
    ugyanazt szándékozó újragépelt SQL helyett a konstans fut, AI-hívás nélkül, figyelmeztetéssel. Minden natív
    lekérdezésnél hibának számít, ha egysoros szövegben a `--` megjegyzés után még SQL következik.
  - *Ellenőrzés:* `tests/test_frame_sql.py`. Egy hosszú, megjegyzéses, al-lekérdezéses, bindos rekordcsoport-lekérdezés
    a céges formátumban: a hibás egysoros másolatból egy hívással javaslat lesz, beilleszthető, és a DPS ServiceImpl
    Java 11-ként lefordul. A helyes másolat változatlanul marad; az érdemben eltérő SQL javítási kérést kap. Ugyanez
    egy írási végpont zárolására is igazolt.

- **A Java asszisztens oldal követi az AI-t, és nem ragad a korábbi állapotban.**
  - *A hiba:* az oldal az előzőleg kiválasztott modult mutatta. Amikor a migrálás után az AI rögtön dolgozni kezdett
    az új modulon, a munkasor élő kártyája rejtve maradt (a modulhoz kötött nézet csak a saját futását mutatta),
    és a befejezett futás eredménye sem jelent meg: a frissítés csak akkor töltött javaslatot, ha még egy sem volt
    a képernyőn, a panel elfoglaltsága alatt érkezett „futás kész” jelzés pedig elveszett. A kézi futás követése a
    **Modul frissítése** gombra vagy egy táblamentésre megszakadt, a gomb „fut” állapotban maradt.
  - *Most:* a panel alapból követi a futó AI-feladatot (kikapcsolható): a másik modulra vált, a futó triggert
    választja ki, a végén megmutatja az eredményt. A sor `other_active` mezőben a másik modul futását is élőben
    adja, az élő kártya megnevezi a modult, és egy gombbal odavált. Az ebben az ablakban indított generálás végén
    az asszisztens az új modult nyitja meg. A sor eseményei megvárják, amíg a panel szabad.
  - *A régi felület:* a csomag `web-dist`-je eddig a 4.33.3-as forrásból készült, abban nem volt AI-munkasor és
    élő nézet. Most a jelenlegi forrásból készült. Az API válaszai `no-store`, az `index.html` `no-cache`
    fejlécet kap, így a böngésző nem mutat régi állapotot és régi oldalt.
  - *Ellenőrzés:* `tests/assistant_follow_browser.cjs` (valódi felület, backend és lassan streamelő Ollama-utánzat;
    a régi kódon a bejelentett két hibát adja), a sor és a fejlécek Python-tesztjei.

- **Kódstílus a Java asszisztens promptjában.** A helyi modell kódja nem követte a céges PMD-szabályokat: a több
  soros kifejezésben a `+` és az `&&` a sor végére került, a változókat pedig túl korán hozta létre. A prompt most
  rövid kódstílus-részt kap egy mintával: az operátor az új sor elején áll, a lokális változó legfeljebb 5 sorral az
  első használata előtt jön létre.

- **A LOV-os mező meghívja a saját LOV-végpontját.** Az autocomplete mező eddig üres `suggestions` listát kapott, a
  kész `lov<Név>` metódust semmi nem hívta. Most a mező `completeMethod`-ja (`on<Mező>Complete`) gépeléskor vagy a
  lista lenyitásakor elküldi a beírt szöveget és a rekordcsoport Forms-paramétereit, a sorokból pedig a mező
  javaslatai lesznek (érték: a mezőbe visszaadott oszlop, felirat: a sor oszlopai). A további ReturnItem mezők
  kitöltése továbbra is fejlesztői feladat.

- **Az AI által írt kód megbízhatóbb: futásidejű hibák kiszűrése, generált kód hozzáadása nélkül.** A metódusokat
  továbbra is az AI írja a service-ben. A migrátor azt ellenőrzi és javítja, amit a fordító nem lát.
  - *Null érték natív lekérdezésben:* a típus nélküli null-t a Hibernate 5 bináris értékként küldi, az Oracle ezt
    NUMBER és DATE oszlopnál elutasítja (ORA-00932). Így egy üresen hagyott szám- vagy dátummező mentése hibára futna.
    A `setParameter` értékei ezért `SqlValues.bind(...)`-on át kötődnek (null helyett üres szöveg, amit az Oracle
    NULL-nak olvas). A prompt ezt kéri, és ha a modell kihagyja, a migrátor helyben pótolja, új AI-hívás nélkül.
    Ez a Hibernate ismert viselkedésén alapul; a migrátor tesztjei valódi Oracle-lel nem futtatják.
  - *Paraméterek:* ha az SQL egy `:név` paramétere nem kap értéket, vagy a `setParameter` olyan nevet állít be, amely
    nincs az SQL-ben, a válasz pontos javítási kéréssel megy vissza (`frm_forms/answer_checks.py`).
  - *Adatvégpontok és LOV-ok:* a megjegyzés SQL-jének változatlanul benne kell lennie a kódban, és a megnevezett
    triggereket a megadott sorrendben meg kell hívnia. Az elvárás a `backend-plan.json` `contract` mezője.
  - *Tippek javítása:* egyoszlopos lekérdezésnél a sor maga az érték (nem `Object[]`), ezt a tipp kimondja. A
    CaseRestriction mezők nagy-/kisbetűsítése visszakerült a mentés lépései közé (a 4.35-ös átállásnál kimaradt). Az
    „alapérték, ha üres” lépés kikerült: az alapértéket a képernyő adja, a mentés ne írja felül a szándékosan
    kiürített mezőt.
  - *Közös segédek (`CommonMigrateTools` VERSION 9):* `SqlValues.bind`; a `SqlValues.text` a CLOB oszlopot is
    szövegként adja; a `LovQuery.rows` az egyoszlopos LOV sorait is kezeli (eddig futáskor `ClassCastException`).
  - *`verify-db`:* a megjegyzések SQL-je bekerül az `analysis/db-statements.json`-ba, így az Oracle még az AI futása
    előtt lefordítja (futtatás nélkül).

- **Minden metódust az AI ír, a service-ben; a migrátor tippeket ad, entityt és üres repositoryt készít.**
  A visszajelzés: ne terheljük a kis helyi AI-t a repositoryval, a Java service-ben csináljon meg mindent úgy, ahogy a
  Forms (ugyanaz az SQL, ugyanaz a mentés), a repositoryba a fejlesztő teszi át, ha akarja. Minden végpontban legyen
  rövid, lényegre törő kommentes segítség.
  - *Adatvégpontok és LOV-ok is AI-feladatok* (`frm_forms/ai_frames.py`): a lista, keresés, új rekord, módosítás és
    törlés, valamint a LOV kerete üres, fölötte `//region AI-feladat` megjegyzés. Benne a Forms által futtatott SQL
    (a blokk lekérdezése a `DEFAULT_WHERE`-rel és a lapozással, a `FOR UPDATE NOWAIT` zárolás az original-eltérés
    409-ével, az `INSERT`/`UPDATE`/`DELETE` `:mező` paraméterekkel), az oszlop → mező megfeleltetés, a mezőellenőrzés
    (kötelező, hossz, szám), az alapérték és a szekvencia, a trigger-hookok a Forms-sorrendben (az ON-INSERT/UPDATE/
    DELETE hook helyettesíti a Forms DML-jét), és a visszatérési érték. A korábbi CRUD-gépezet (repository-CRUD,
    `guard`/`normalize`/`validate`/`loadRow` segédek, a hookok elosztói) nem készül; a `commitForm` determinisztikus
    marad, mert csak a végpontokat hívja.
  - *SQL-tipp a triggerekben és a gombokban:* a Forms-kód minden SQL-utasítása natív SQL-ként, nevesített
    paraméterekkel, a forrásukkal (`row.mező`, `BLOKK.MEZŐ`, `GLOBAL.X`) és a `SELECT … INTO` eredményének helyével. A
    lekérdező gomb a célblokk lekérdezését, sorleképezését és POST-QUERY hookjait is megkapja.
  - *Adatelérés: `EntityManager` a service-ben.* A ServiceImpl `@PersistenceContext private EntityManager
    entityManager;` mezőt kap (javax vagy jakarta a `jpa_namespace` szerint); repository-mező, JDBC és konstruktor nincs.
    A `CommonMigrateTools` (VERSION 8) új segédei: `SqlValues.text/number/dateTime(Object)` a natív sorok
    oszlopaihoz, `FormsErrors.translate(RuntimeException)` a `PersistenceException` okláncában lévő Oracle-hibához
    (zárolt rekord 409, `RAISE_APPLICATION_ERROR` 422).
  - *Entity és üres repository:* a blokk táblájának Domain-je a tábla igazolt szerkezetéből (ha van) minden oszlopot
    leképez. A repository üres `JpaRepository`-interfész, magyarázó megjegyzéssel. Az **Adatbázistáblák** panelen
    mentett szerkezetből (PK-val) azonnal elkészül a tábla Domain-je és üres repositoryja; a meglévő repositoryhoz a
    migrátor nem nyúl.
  - *Java asszisztens:* az alapértelmezett adatelérés `service`. A prompt szabálya az `entityManager` natív
    lekérdezése, a repository-rész és a generált repository-metódusok listája elmarad, és nincs AI nélküli
    (determinisztikus) javaslat sem: minden metódust az AI ír. Az adatvégpont/LOV promptja az `AI-feladat`
    lépéseit kéri, a `FormsChecks` és `FormsErrors` használatával. Az adatbázis-rutinok hívását az igazolt
    szignatúrából mondja meg: `SELECT PKG.F(:a) FROM DUAL`, `BEGIN PKG.P(:a); END;`, OUT paraméternél
    `StoredProcedureQuery`. A táblaszerkezet nem tartja vissza a feladatokat, a migrálás után az összes sorba áll.
    Ha a válasz JDBC-t vagy repositoryt hív, javítást kér. A webes felület (a régi `web-dist` is) mindig `service`
    módban fut; a korábbi repository-mód parancssorból elérhető (`--data-access jpa`).
  - *Céges DTO-k (AWU_AZON):* a tippekben a DTO-nevek a céges nevek (`new RtBDto()`), ahogy a kódban.

- **Magyar tizedesvessző a UI-modellben is.** A magyar Forms Builder a számpropertyket tizedesvesszővel
  exportálja (`HighestAllowedValue="9999999999,99"`). A backend eddig is elfogadta, a UI-modell `INVALID_NUMBER`-rel
  leállt, így a CLI alapmódja a repó saját replika-űrlapját is elutasította. Most mindkettő ugyanazt az olvasót
  használja (`common.nls_decimal`); ezres elválasztót továbbra sem találgat.
- **Java asszisztens: tippek csak az eredeti Forms-kódból.** Az `original_code()` a migrátor saját megjegyzéseit is
  beolvasta, ezért minden rekordhook promptja `MESSAGE`-tippet kapott. A tippek és a mezősorok most a feladat
  Forms-forrásaiból jönnek, a PL/SQL-megjegyzések nélkül.
- **Pontos Oracle-formátumminták.** A „`TO_CHAR(date, fmt)`: ugyanaz a minta” tipp hibás volt (Oracle `MI`/`DD`/`YYYY`
  = Java `mm`/`dd`/`yyyy`). Az `oracle_formats` a kód minden literál formátummintáját a pontos `java.time`-mintára
  fordítja (`TO_CHAR`, `TO_DATE` az Oracle 1–2 jegyes engedékenységével), és megmondja, ha nincs megfelelő (NLS-nevek,
  AM/PM, RR, hétszám) vagy ha számformátum. Új tipp: `a || b` → `SqlValues.concat` (Oracle-ben a NULL kimarad,
  Javában `"a" + null = "anull"`).
- **Adatbázis-rutinok típusos metódusként.** A Forms-kód tárolt eljárás- és függvényhívásai (pl. PRE-INSERT
  `kod_pkg.check_insert(:B.KOD, :B.DATUM, :B.NEV)`) a schema.json `procedures` aláírásából generált, típusos
  metódust kapnak (pl. `String kodPkgCheckInsert(String pKod, LocalDateTime pDatum)`; pozíciós vagy nevesített
  paraméterek, a kihagyottaknál az adatbázis alapértéke, OUT/IN OUT érték visszatérési értékként vagy kis
  holder osztályban). A prompt ezeket kínálja egyetlen megengedett PL/SQL-hívásként, és megnevezi az aláírás
  nélküli rutinokat (MISSING, sosem újraírás). A beillesztés a hívott metódusokat is hozzáadja (`DbCalls` a
  ServiceImpl `NamedParameterJdbcTemplate`-jén); ha a modell maga írja meg, javítást kér.
- **Zárolás várakozás nélkül.** A rekord zárolása `FOR UPDATE NOWAIT`: ha más munkamenet tartja (ORA-00054,
  ORA-30006), HTTP 409 „A rekordot most más felhasználó zárolja; próbáld újra később.”, mint Formsban — a kérés és a
  kapcsolat nem vár korlátlanul. `CommonMigrateTools.VERSION` = 6: a projekt vegye át az új példányt.
- **Nincs csendes levágás 200 sornál.** A lista-, kereső- és lekérdezőgomb-végpontok eggyel több sort kérnek,
  és a `PageResult.hasMore` jelzi, ha a lap nem fért el (a POST-QUERY a plusz sort nem látja). A képernyő szól
  (`migrationMoreRows`); az űrlapblokk egyetlen rekordot kér (`limit: 1`), és szól, ha több is illeszkedett.
- **Valódi mentés.** A `save()` eddig üres változáslistákat küldött. Most a lekérdezés az űrlap rekordját
  teljesen beírja (`reset`) és megjegyzi (`migrationLoaded`); a mentés blokkonként módosításként küldi, ha a
  képernyő eltér tőle (`updated: [{ original, value }]`), lekérdezés nélkül új rekordként, ha a felhasználó beírt
  valamit. A jelölőnégyzet a képernyőn `true/false`, a rekordban a Forms-érték; a dátum a képernyőn `Date`, a
  rekordban helyi idő másodpercre; az üres szöveg `null`. Mentés után a képernyő a mentett, újraolvasott rekordot
  mutatja (a generált kulccsal), az üzenetek és utasítások az `applyActionResult`-ba mennek. A kérés a mentési
  lánc által olvasott képernyőértékeket is viszi (új detail rekord master-kulcsa, PRE-COMMIT kötései). Törlést a
  képernyő nem küld: a `DELETE_RECORD` megfelelője fejlesztői feladat.
- **Az indítókódból nem lesz Java (nincs `onFormInit`).** A PRE-FORM és a WHEN-NEW-FORM-INSTANCE eddig
  egészében az AI-ra várt (`onFormInit`), keretrendszer-hívással, kurzorbeállítással, statikus értéklistával együtt.
  A webes képernyő megnyitása nem esemény a Java-alkalmazásban, ezért AI-módban nincs indítási végpont és
  AI-feladat. Az indítókód utasításonként a helyére kerül (`frm_forms/startup.py`): az állandó értékadás és a
  konstans mezőtulajdonság a képernyő kezdőállapota (`startValue`, `disabled`, `readonly`), az állandó `:GLOBAL` az
  az érték, amelyet a képernyő a kéréseiben küld, a `GO_BLOCK` + `EXECUTE_QUERY` a konstruktor lekérdezése; a
  `qms$…`, a `SET_APPLICATION_PROPERTY` és az `ALTER SESSION` kimarad; a memóriabeli értéklista, a csomagváltozó és
  az indításkori adatbázismunka (SQL, adatbázis-rutin) a képernyő MIGRATION_NOTES.md-jébe kerül („Nem migrált
  adatbázismunka”, a kóddal), hogy semmi se tűnjön el szó nélkül. A `plsql` mód indítási végpontja megmaradt.
- **Adatbázismunka nélküli gombból nincs Java-végpont.** Az a gomb, amely csak a képernyőn dolgozik (mezőérték,
  ellenőrzés, navigáció, a blokkok lekérdezése és mentése), eddig AI-feladat lett, ha a képernyő nem ismerte fel
  minden lépését, és a backend Forms-utasításokat küldött vissza a képernyőnek. Most a `frm_forms/database_work.py`
  dönt a kódból (a hívott helyi eljárásokkal és a `DO_KEY` key-triggerével együtt): SQL, adatbázis-rutin vagy
  -csomagelem, a blokk SQL-jének módosítása, szerverre nyúló Forms-hívás nélkül a gomb a képernyőé (kétség esetén a
  szerveré marad). A képernyő ehhez több lépést ismer: mezőérték állandóból vagy másik mezőből (`setValue`),
  `VALIDATE` a `FORM_SUCCESS`-ellenőrzésével (`migrationInvalid`), `MESSAGE` (toast); a többi TODO az eredeti
  kóddal, megnevezett okkal. A replika-űrlapon 13 AI-feladatból 9 maradt.
- **A repository-metódusokat a migrátor írja.** A helyi AI leggyakrabban a repositoryn hibázott (EntityManager a
  service-ben, meg nem írt repository-metódus hívása, pl. `ModulRepository.findByWhereClause()`), és minden ilyen
  válasz újabb AI-hívást jelentett. A `frm_forms/jpa_sql.py` a trigger SQL-jéből, amit pontosan lefed (egy tábla;
  `SELECT … INTO`, aggregátum, szekvencia, kurzor és `FOR` ciklus lekérdezése, minden oszlopot író `INSERT`,
  `UPDATE`, `DELETE`; a feltételekben összehasonlítás, `IS NULL`, `LIKE`, `IN`, `BETWEEN`, `UPPER`/`LOWER`/`TRIM`,
  `||`), a tábla repositoryjába Criteria API-s metódust ír, kötött paraméterekkel és az eredeti SQL-lel a
  kommentjében; a `SELECT INTO` a PL/SQL kivételeit adja (`NoResultException` = NO_DATA_FOUND,
  `NonUniqueResultException` = TOO_MANY_ROWS). A prompt ezeket kínálja adatbázis-elérésként, és ha minden SQL-t
  lefednek, csak a service-t kéri; a lefedetlen SQL-t név szerint felsorolja. A generált metódusok Hibernate 5.6-on
  (Oracle-dialektus) is futottak a fejlesztés során.
- **Az egyszerű rekordtriggerekhez nem kell AI.** A szekvenciás kulcs, a kódtábla-megnevezés kikeresése
  (`NO_DATA_FOUND` → `NULL`), az üzenettel megálló ellenőrzés és a master-detail varázsló törlésellenőrzése
  (`frm_forms/hook_java.py`) a migrátortól kap Java-kódot, modellhívás nélkül (`calls: 0`); a javaslat ugyanúgy
  illeszthető be. A replika-űrlap maradék 9 feladatából 4 ilyen.
- **Kevesebb AI-hívás, kevesebb újrakérés.** A helyi modell gyakran 2–3 kérés után sem adott elfogadható választ, és
  minden javító kör egy teljes modellhívás volt. Négy változás:
  - *Több feladat AI nélkül.* Az egyszerű gomb (képernyőérték, ellenőrzés üzenettel, egy `SHOW_ALERT`-kérdés, az SQL
    a generált repository-metódusokon át, mezőérték visszaírása, `GO_BLOCK`/`EXECUTE_QUERY`, `COMMIT_FORM` a végén)
    a migrátortól kap `ActionResult`-törzset (`frm_forms/action_java.py`); a rekordtrigger `INSERT`/`UPDATE`/`DELETE`
    utasítása is a generált metódusán át fut; a lekérdező gomb (DEFAULT_WHERE + EXECUTE_QUERY) AI-módban is a
    migrátor PL/SQL-lel összevetett Java-lekérdezése (`query_java`), és az automatikus AI-sor sem küldi el.
  - *A szokásos apró hibák helyben javítva* (`frm_forms/reply_repair.py`): `request.getBlocks()` → `request.blocks()`,
    `row.getVevo()` / `row.setId(x)` → `row.vevo` / `row.id = x`, a modul előtagja nélküli repository és entity,
    a Spring Data `findById`/`save`/`delete`… egy generált metódus nélküli repositoryn (a migrátor írja,
    find/merge/remove + flush, figyelmeztetéssel), az üres `JpaRepository`-interfész, a generált metódus
    újraírása, a címke nélküli segédmetódus-blokk, és a `record` nevű változó téves elutasítása. Egyik sem kér
    újabb AI-hívást; a javaslat megjegyzése felsorolja, mit javított a migrátor.
  - *Pontosabb javítókérés:* generált metódusok mellett a nem létező metódus vagy az EntityManager hibájánál a
    kérés felsorolja a hívható metódusokat a pontos aláírásukkal, és nem kér repository-blokkot. A gombok promptja
    a törzs vázát is megadja (`values`, `messages`, `commands`, `blocks`, `return new ActionResult(...)`).
  - *A sikertelen futás nem vész el:* ha az utolsó válaszban is maradt hiba, az hibás vázlatként (`draft`)
    megmarad a hibáival — megtekinthető, letölthető, kézzel javítható, de így nem illeszthető be és nem kerül
    cache-be. Hibaüzenet csak akkor jön, ha a válaszban nincs használható kód.

  A replika-űrlapon a 9 AI-feladatból most 5-höz nem kell modellhívás (a megerősítő `PB_LEZAR` gomb is ilyen);
  4 maradt az AI-é (form-csomageljárás, `DO_KEY` key-trigger, adatbázis-rutin, `|| 'x'`-es UPDATE).
- **Üres AI-keret, nincs `MODULE_REVIEWED`, kevesebb komment a DPS-ben.**
  - *A Java asszisztens újra látja a lekérdező gombokat.* AI-módban a lekérdező gombot (DEFAULT_WHERE +
    EXECUTE_QUERY) a migrátor eddig maga írta meg a Forms WHERE-szövegépítés Java-másolataként, és nem adta az
    asszisztensnek; egy ilyen gombokból álló modulnál a lista üres maradt. Most AI-feladat, mint a többi gomb.
  - *A keret üres.* Az AI-ra váró metódusban (gomb, rekordtrigger, mentési hook, kézi gomb) csak az eredeti
    Forms-kód áll kommentben, alatta üres törzs: nincs `TODO(AI)` sor, `NOT_IMPLEMENTED` dobás, „AI-ra vár”
    előtag, félig elkezdett kód. Amíg egy végpont törzse üres, a ServiceImpl nem fordul (a lambda nem ad vissza
    értéket); a hookok üresen is fordulnak. Az üres hookot a kódkarcsúsítás sem törli (a hívásával együtt maradna
    ki az ON-INSERT, és vele a beszúrás).
  - *Nincs modulszintű kapcsoló.* A `MODULE_REVIEWED` és minden hozzá tartozó sor kikerült a DPS-ből (kapcsoló,
    osztályszintű kommentblokk, `if (!MODULE_REVIEWED)` őrök); a modulszintű átnézendő pontok a riportokban
    maradnak, a kódot nem tiltják. A saját okkal tiltott műveletek (például hiányzó LOV-adapter) tiltva maradnak.
  - *Rövid kommentek.* A metódusok fölött egy segítő sor (tiltott műveletnél még egy: az ok); a „Triggerek: …”,
    „SQL és triggerkód: … backend-evidence.md”, a nem generált végpontok listája és a többi státuszsor a riportokban
    van (analysis/backend-plan.json, backend-evidence.md). A replika-űrlap DPS-e 1029 sorról 967-re rövidült.
- **Javítva: az Adatbázistáblák panel nem kínálta fel a kulcs nélküli blokkok tábláit.** A panel a kiválasztott
  végpont SQL-jének tábláit mutatja. A kulcs nélküli blokk táblája ezek között nem volt ott (a blokk JPA óta nem
  kap adatvégpontot, így hookja sincs), pedig éppen a kulcsa kell ahhoz, hogy a blokk Domain-t és végpontokat
  kapjon. Most minden végpontnál ott van, ezzel az okkal: „Elsődleges kulcs kell a(z) … blokk adatvégpontjaihoz”.
  Egyik feladatot sem tartja vissza. Ha a kulcs már el van mentve, a panel azt kéri, hogy futtasd újra a migrálást.
- **Javítva: `StopIteration` a generáláskor, ha a lekérdező gomb blokkja nem kap adatvégpontot.** Ha a
  `SET_BLOCK_PROPERTY … DEFAULT_WHERE` + `EXECUTE_QUERY` gomb cél blokkjának nincs adatvégpontja (például a táblájának
  nincs elsődleges kulcsa, így Domain-je sem), nincs `<Blokk>Row`, amit a gomb visszaadhatna. A generálás eddig itt
  elszállt (`compact_backend.ai_action_method`). Most a gomb sima AI-akció (`ActionResult`), és a keretében egy sor
  megmondja, miért nem lekérdező gomb. Ha a blokk kulcsot kap a schema.json-ban, újrageneráláskor ismét lekérdező
  gomb lesz.
- **Adatbázis-hozzáférés a cég mintájára: Domain + `JpaRepository`, `@Query`; a ServiceImpl-ben nincs SQL és JDBC.**
  (`backend_trigger_mode: "ai"`.)
  - *Táblánként egy Domain és egy Repository, táblanévvel:* `RENDELES_TETEL` → `RendelesTetelDomain` (`@Entity`) és
    `public interface RendelesTetelRepository extends JpaRepository<RendelesTetelDomain, BigDecimal>`. A ServiceImpl
    `@Autowired` mezőn hívja. Ugyanannak a táblának a blokkjai közösen használják, mindegyik a saját lekérdező
    metódusával (`frm_forms/jpa_crud.py`).
  - *A blokk lekérdezése JPQL `@Query`:* a DEFAULT_WHERE és az ORDER BY ugyanabból az elemzésből JPQL-re fordul
    (a Domain mezőivel, a Forms-bindek nevesített paraméterek). Ami JPQL-ben nem írható le (Oracle-függvény, a blokk
    által nem használt oszlop), az az eredeti szöveggel natív `@Query`. A lapozás `Slice` + `PageRequest`
    (`hasNext` = maradt-e ki sor).
  - *Zárolás és írás:* módosítás és törlés előtt `@Lock(PESSIMISTIC_WRITE)` 0 várakozással (Forms `FOR UPDATE NOWAIT`,
    továbbra is 409). Az írás a Domain mentése és törlése (`saveAndFlush`, `delete`). Új rekordnál a létező kulcs
    409, mert a `save` felülírná. A szekvenciás kulcs natív `NEXTVAL`.
  - *Kulcs nélküli tábla:* nem kap Domain-t, a blokk nem kap adatvégpontot (`NO_PRIMARY_KEY`). Nincs ROWID-pótlás:
    a schema.json-ban kell megadni a kulcsot (nézetnél egy egyedi oszlopot).
  - *LOV:* a rekordcsoport lekérdezése natív `@Query` a modul egy repositoryjában (a FROM táblájáé, különben a blokké),
    `List<Object[]>` eredménnyel. A képernyő továbbra is oszlopnév szerint kapja a sorokat: a nevek a lekérdezés
    select-listájából jönnek. Adatbázisblokk nélküli modulban nincs repository: a LOV 501-et ad, és megmondja, miért.
  - *Java asszisztens:* a trigger SQL-jéből generált metódusok is `@Query` metódusok ugyanebben a repositoryban: JPQL,
    `@Modifying` az UPDATE/DELETE-hez, `default` metódus a SELECT INTO-hoz (NO_DATA_FOUND / TOO_MANY_ROWS) és az
    INSERT-hez. A modell is `@Query` metódust ír, `EntityManager` nélkül. A `findById` / `save` / `delete` a
    `JpaRepository` része, ezeket nem kell megírni. A lekérdező gomb egy `@Query` metódus, amely minden feltételt
    tartalmaz, paraméterrel kapcsolva (`(:szuro = FALSE OR d.kod = :kod)`).
  - *Telepítés:* ha a projektben már van ugyanilyen nevű Domain vagy Repository, a migrátor azt használja. A sajátját
    nem másolja be, a modul fájljai a meglévőt importálják; a getter/setter-neveknek egyezniük kell.
  - *Adatbázis-rutinok:* a Forms-kód által hívott tárolt eljárások és függvények a modul rutin-osztályába kerülnek
    (`<Modul>DbRoutines`, `@Repository`), a service `@Autowired` mezőn hívja őket. A hívás JDBC CallableStatement
    (`DbCalls`), így az OUT és IN OUT paraméter, valamint az adatbázisba író függvény is úgy fut, mint a PL/SQL-ben.
    A service-ben nincs JDBC. Ha a modell előtag nélkül hívja a rutint, a migrátor helyben javítja.
  - *Beállítás:* `jpa_namespace` (`javax` vagy `jakarta`), a JPA-annotációk csomagja. `CommonMigrateTools.VERSION` = 7:
    a `LovQuery` JDBC nélküli segédeket kapott. AI-módban a projekt CommonMigrateTools-a nem tartalmazza a régi módok
    részeit (`FormsPlsql`, a PL/SQL-kimenetek olvasása, a JDBC-s `LovQuery.rows`); a `DbCalls` a rutin-osztályé.
  - *A régi `plsql` / `java` mód* megmaradt, de nem ajánlott: a felületen nem választható, csak a configban vagy a
    `FRM_BACKEND_TRIGGER_MODE` változóval.
- **A Forms-paraméter az URL-ből jön, nincs `@Input` a képernyőn.** A generált képernyő eddig
  `@Input() migrationParameters`-t kapott, „a szülő komponens adja át” megjegyzéssel. A képernyő viszont útvonalon
  nyílik, nincs szülője, a migrátor saját navigációja (CALL_FORM / OPEN_FORM / NEW_FORM) pedig `queryParams`-ban küldi
  a paramétereket. Most a `:PARAMETER.<név>` a kérésben alapból `this.migrationParameter('<név>')`: a `ServiceBase`
  routeréből olvasott URL-paraméter, kis- és nagybetűtől függetlenül, ahogy Formsban. A bekötési panel
  „Modulparaméter” forrása „URL-paraméter” lett. A `migrationParameter` és a `migrationInputText` segédmetódus csak
  akkor kerül a fájlba, ha egy kérés használja, és a bekötések mentése hozzáadja vagy kiveszi őket.
- **Frontend AI-átírás (opcionális).** A generált képernyő elküldhető a helyi modellnek: standalone komponens,
  signalok az állapotra (`signal`, `computed`, `input()`, `output()`), olvasható, magyarul kommentezett kód,
  ugyanazzal a működéssel (HTTP-hívások, metódusnevek, lépések). Bekapcsolni a Java asszisztens fül új paneljén vagy
  az `/ai-log` oldalon lehet; sosem fut magától, és csak átnézés után illeszthető be (`frm_forms/frontend_assistant.py`,
  [docs/FRONTEND_AI_HU.md](docs/FRONTEND_AI_HU.md)). A **Teljes fájl** gomb csak akkor aktív, ha a kérés és a válasz is
  belefér a kontextusba és a kimeneti keretbe; ha nem, **részenként** megy: előbb a fej (itt lesz az állapotból
  signal), utána a metódusok csoportokban, mindegyik a fej vázlatával és a signalok listájával, majd a migrátor
  összerakja. A nagy állandók (FormBlock-struktúrák) helyőrzőként mennek, a migrátor visszateszi őket. Ellenőrzés:
  metódusok, selector, helyőrzők, signal-írás, `@angular/core` import, TypeScript-szintaxis (ha van TypeScript a gépen);
  hibánál javítókérés, végül hibás vázlat. A közös AI-beállítás mentése mostantól csak a kérésben szereplő mezőket
  írja (egy kapcsoló nem nullázza a kapcsolatot). A `migrator-app.ts` egy sablonhibája (`collapsedChange` típusa)
  javítva, a felület így a mostani függőségekkel lefordul.
- **A céges Forms-felületkönyvtárak kimaradnak.** Az `ank_ctrl` (képernyőcím, súgósor) és az `ank_menu` (menü)
  rutinjai csak az Oracle Forms futtatókörnyezetben működnek: a keretrendszer-katalógus `forms_runtime_calls`
  listáján vannak, így sem a backendbe, sem az AI-feladatokba nem kerülnek, és a csatolt könyvtárból sem
  töltődnek be. Az adatbázist érintő céges rutinok (pl. `naplo_init`, `ank_jog.irhat`) maradnak.
- **Forms-sorrend a validációban.** A mező saját ellenőrzései (kötelező, hossz, tartomány, listaérték) a
  WHEN-VALIDATE-ITEM/RECORD és a PRE-INSERT/UPDATE előtt futnak, ahogy Formsban; a triggerek által írt értékeket
  utána újra ellenőrzi.
- **Tesztek és CI.** A `tests/java_support.py` importáláskor `plsql`-re állította a `FRM_BACKEND_TRIGGER_MODE`-ot,
  így az eredmény a futtatási sorrendtől függött; most minden modul kimondja a saját módját és visszaállítja a
  környezetet. Az elavult elvárások frissítve, új futtatásos tesztek (Java: lapozás, zárolás, validációs sorrend;
  Node: a mentés változáslistái), GitHub Actions munkafolyamat (`.github/workflows/tests.yml`: Python 3.13, JDK 21,
  Node 22, TypeScript). A tesztek egy része az `examples/` mappát használja, amely nincs a repóban: amíg nem kerül
  be, ezek hibával állnak le.

# 4.35 — Minden szerveroldali trigger az AI-é, automatikus és élő AI-sor

- **Új alapértelmezés: `backend_trigger_mode: "ai"`.** A determinisztikus generátor nem fordítja le a
  triggerek kódját (sem Java-ra, sem PL/SQL-átadásra). Elkészíti a végleges keretet — végpont, DTO,
  controller, `log1x`, `@Transactional`, a CRUD-folyamat hívási pontja —, a metódus közepére pedig a
  kikommentezett eredeti Forms-kódot teszi (`//region Eredeti Forms-kód: TULAJDONOS / ESEMÉNY`), alá egy
  `// TODO(AI)` sort és egy HTTP 501-es helyőrzőt. A régi viselkedés kérhető: `"backend_trigger_mode": "plsql"`
  vagy `"java"` a configban, illetve `FRM_BACKEND_TRIGGER_MODE` környezeti változóval.
- **Mi lesz AI-feladat:** gombok (`WHEN-BUTTON-PRESSED` → `ActionResult` végpont; a saját `DEFAULT_WHERE` +
  `EXECUTE_QUERY` lekérdező gomb → `PageResult<…Row>` a `QueryActionRequest`-tel), induló triggerek
  (`PRE-FORM`, `WHEN-NEW-FORM-INSTANCE` → `onFormInit`), a mentési lánc (`PRE-COMMIT`, `POST-FORMS-COMMIT` →
  privát hook a `commitForm`-ban), és a rekord saját triggerei (`POST-QUERY`, `PRE/POST/ON-INSERT|UPDATE|DELETE`,
  `WHEN-VALIDATE-ITEM/RECORD`, `POST-CHANGE`, `ON-CHECK-DELETE-MASTER` …) → `private void
  trigger<Esemény><Mező><Blokk>(XRow row, RuleContext context)` hook, amelyet a CRUD-folyamat a Forms-pontokon hív.
  Amíg az AI nem írta meg, a hook 501-et dob, így semmi sem fut csendben rosszul.
- **A Java asszisztens a hookokat is kínálja.** A prompt a rekord mezőit (Forms-elem → `row.mező`, típus,
  oszlop, PK), az esemény szabályát (pl. a POST-QUERY nem írhat adatbázismezőt) és csak a kódban ténylegesen
  előforduló Forms-beépítettek egysoros Java-mintáját kapja (`MESSAGE`, `RAISE FORM_TRIGGER_FAILURE`,
  `SHOW_ALERT` két hívással, `:GLOBAL`, `DEFAULT_VALUE`, `COMMIT_FORM`, `SET_ITEM_PROPERTY` …). A válasz
  „csak kód, magyarázat nélkül”. A beillesztés a regiont megtartja, a törzset cseréli.
- **Táblaszerkezet csak ott kell, ahol a kód tényleg táblát használ:** a trigger SQL-jében szereplő táblák
  (a képernyőérték nem kér entityt). A `NEXTVAL`-os `PRE-INSERT` a saját blokkja tábláját kéri.
- **Automatikus AI-sor.** Ha a migrálás kész és van mentett AI-kapcsolat, a backend sorba állítja az összes
  átírandó triggert, amelynek a táblái ismertek; a többi a táblaszerkezet mentése után indul magától.
  Egyszerre mindig egy modellkérés fut (a laptop CPU-ja nem terhelődik túl). Egy automatikusan sikertelen
  feladatot ugyanarra a bemenetre nem ismétel; az **Újrapróbálás (sikertelenek is)** gomb újraindítja.
- **Automatikus beillesztés.** A szintaktikailag ellenőrzött, `MISSING:` nélküli javaslat azonnal bekerül a
  fájlokba; az eredeti fájl mentése és a diff megmarad (`backend-assistant/proposals/<id>/`), a modul ZIP
  frissül. Kikapcsolható (Automatikus beillesztés kapcsoló, vagy `auto_apply: false`).
- **Élő állapot gondolkodás közben.** Az Ollama-hívás streamelt: eltelt idő, fázis (kapcsolódás → prompt
  feldolgozása → gondolkodik → írja a választ), az első tokenig eltelt idő, tokenek száma, tokens/s, a
  kimeneti keret kihasználtsága és a válasz utolsó sorai. A futás bármikor leállítható (a kapcsolat bontásával
  az Ollama is abbahagyja); az időkorlát a néma prompt-feldolgozás alatt is érvényes. A megszakadt válasz
  részlete az AI-naplóban marad.
- **Laptopbarát alapértékek:** `num_ctx` 16384, `num_predict` 4096, időkorlát 900 mp (legfeljebb 3600),
  `keep_alive` 5 perc. A közös beállítások a backend adatmappájában (`assistant-settings.json`) vannak.
- **Képernyő:** a gomb a backend válaszát feldolgozza (`applyActionResult`): a visszaírt mezők a
  képernyőre, az üzenetek toastba, `GO_BLOCK`+`EXECUTE_QUERY` a blokk lekérdezése, `SET_ITEM_PROPERTY …
  ENABLED` a mező tiltása/engedése, `COMMIT_FORM` a mentés, `SHOW_ALERT` kérdés és második hívás a válasszal.
- **Felület:** új AI-munkasor (fejlécjelző minden nézetben, élő kártya, sor, kész/hibás lista,
  triggerállapot-rács), reszponzív táblák és párbeszédablakok (mobilon teljes képernyő), összecsukható
  AI-beállítások. Az újrafordítás nélküli `/ai-log` oldal ugyanezt mutatja.
- Új API: `GET/POST /api/assistant/settings`, `GET /api/assistant/queue`, `POST /api/assistant/cancel`,
  `POST /api/jobs/{id}/assistant/auto`, `GET /api/jobs/{id}/assistant/queue`, `POST /api/jobs/{id}/assistant/cancel`.
- A riport új sora: „AI-ra váró triggerek (Java asszisztens)”; a `backend-plan.json` végpontjain `runs: "ai"`.
- A csomagban lévő kész Angular-felület (web-dist) ebben a változatban sem lett újrafordítva (itt nincs
  npm-hozzáférés): `npm ci` + `npm run build:ui`. Addig a `/ai-log` oldal mindent mutat és vezérel.
  Ellenőrzés: docs/VALIDATION_4_35.md, az XML teljességéről: docs/XML_TELJESSEG_HU.md.

# 4.34.1 — a Végpont lista a kikommentezett Forms-kódot hordozó metódusokat mutatja

- A Java asszisztens pontosan azokat a DPS ServiceImpl metódusokat kínálja, amelyekben még ott van a
  `//region Eredeti Forms-kód` blokk: kézi gombok, Java/PL-SQL lekérdező gombok (pl. `onCgnvW011PbLekerdezes`),
  gated CRUD. A kész, ilyen blokk nélküli metódusok (pl. `listAit`) nem jelennek meg.
- Lekérdező gombnál a célblokk táblája is kap repositoryt; nem `ActionRequest/ActionResult` metódusnál a prompt
  a meglévő visszatérési és kéréstípus megtartását kéri.

# 4.34 — AI-napló, minimális prompt és robusztus válaszfeldolgozás

- A jelentett hiba oka: a modell `needs_context` állapotot adott és közben repository-metódust is
  írt; a 4.33.3 ezt az egész választ eldobta („Hiányzó adat esetén nincs részleges repository/DTO.”),
  sehol nem mentette, és az újrapróbálás nem tartalmazta a modell előző válaszát, így ugyanaz ismétlődött.
- Az AI-nak csak a kiválasztott DPS ServiceImpl metódus megy (benne a kikommentezett Oracle-triggerrel)
  egy ```java blokkban, rövid szabálylista, és a metódusban ténylegesen hivatkozott táblák repositoryjának
  2–3 soros leírása (mezők típussal és oszloppal, PK, a meglévő repository-metódusok szignatúrája).
  Megszűnt a JSON-csomagolás, az entityk teljes forrása és a JSON-séma (format). A mintamodulokon a kérés
  6,4 KB → 3,8 KB, illetve 8,1 KB → 5,2 KB. Széles táblánál csak a PK és a hivatkozott oszlopok mennek.
- A modell Markdown kódblokkokban válaszol: `// SERVICE` (az átírt metódus és privát segédmetódusai),
  `// REPOSITORY <Név>` (csak új metódusok), opcionálisan `MISSING:` és `NOTES:`. Nincs JSON-escape-elt kód,
  nincs kötelező teszteset-lista; a kikommentezett eredeti kódot nem kell visszaküldenie, a migrátor megtartja.
- Új válaszfeldolgozó (`assistant_reply.py`): teljes osztályokat, csak metódustörzset, címke helyett
  címsort, kódblokk nélküli választ, `<think>` részt, lezáratlan utolsó blokkot és a régi JSON-választ is
  elfogad. A saját `em` EntityManager-mezőt `entityManager`-re igazítja, konstruktort és fölösleges mezőt
  elhagy, a meglévő metódussal ütköző nevet a hívásokkal együtt átnevezi, a JDK/JPA-típusokat importálja.
- Hiányzó forrás (`MISSING:`) esetén a vázlat megtekinthető és letölthető, a hiányzó elemek látszanak,
  de beilleszteni nem lehet. A modulkaput (`MODULE_REVIEWED`) és az eredeti Forms-kommentet a migrátor kezeli.
- Pontos javítási kérés: a második hívás tartalmazza a modell előző válaszát és a konkrét hibát angolul
  (nem definiált repository-metódus, Spring Data interfész, ismeretlen repository, `getBlocks()`,
  EntityManager a service-ben, PL/SQL-hívás maradt, Java-szintaktikai hiba sorral). Kimeneti keretnél
  megszakadt válasz után nincs újabb, ugyanúgy megszakadó hívás; a hiba a num_predict növelését javasolja.
- AI-napló (`assistant_log.py`): minden futás menti a küldött system/user promptot, minden nyers választ
  (az elutasítottat is), a gondolkodási szöveget, az Ollama tokenszámait és hogy mit vett át a migrátor.
  A fájlok a modulmappa mellett vannak (`<modul>-ai-log/`), a modul ZIP-jébe nem kerülnek.
- Megjelenítés: Angular **AI-kommunikáció** rész (prompt-előnézet, korábbi hívások, nyers válasz, átvett
  blokkok) és újrafordítás nélkül is működő `http://localhost:8000/ai-log` oldal; a hibaüzenet a linket is
  tartalmazza. Új API: `POST .../assistant/prompt`, `GET .../assistant/exchanges[/{id}]`.
  CLI: `backend-assist MODUL --task ID --show-prompt`.
- JPQL-szöveges lekérdezés csak figyelmeztetés; szekvencia (`SELECT X.NEXTVAL FROM DUAL`) engedélyezett
  natív lekérdezés; minden más natív SQL/JDBC elutasítva. A `TODO` megjegyzés figyelmeztetés, a
  `NOT_IMPLEMENTED`/`UnsupportedOperationException` helyőrző hiba.
- A csomagban lévő kész Angular-felület (web-dist) ebben a változatban nem lett újrafordítva; az új panelhez
  `npm ci` + `npm run build:ui` kell, addig az `/ai-log` oldal mutat mindent. Ellenőrzés: docs/VALIDATION_4_34.md.

# 4.33.3 — automatikus AI-segítség, lapozott szerkesztők és Ollama-diagnosztika

- Eltűnt az „AI segítség generáláskor” módválasztó. A webfelület mindig assist
  módot és legalább egy elemzési kérésnyi keretet küld, régi mentett off/0 mellett is.
  A közös Ollama-cím kötelező. A trigger tényleges átírása a Java asszisztensben történik.
- Az összecsukott haladó bemenetpanel nem hozza létre a mezőit. A séma- és
  bemeneti táblázat tízesével lapozható; minden adat a vázlatban marad.
  Oszlopmódosítás és törlés stabil azonosítót használ, lapozás után is.
- Az AI-kapcsolat mentése a Python backend felől ellenőrzi az Ollama modelllistáját.
  A visszajelzés megkülönbözteti a hiányzó modellt és a hibás szerver-/útvonalválaszt.
- Teljes /api/chat, /api/generate vagy /api végpont beillesztésénél alapcímre
  normalizálás; a proxy előtagja és a port megmarad, nincs dupla /api/chat.
- HTTP-hibánál látható a tényleges kért végpont. Port nélküli 404 esetén 11434-es
  tipp is megjelenik. A modellkiszolgáló saját JSON-hibaüzenete megmarad.
- Fejlesztői Angular-böngészőteszt 600 további bemeneti sorral és 200 oszlopos CSV-vel,
  kapcsolatpróba és a teljes javaslat-/beillesztési folyamat. Részletek: docs/VALIDATION_4_33_3.md.

# 4.33.2 — a kiválasztott metódus és entityk az AI-nak

- Az AI automatikus bemenete a kiválasztott DPS ServiceImpl teljes metódusa,
  benne a kikommentezett Oracle-forrással, és az érintett entityk teljes Java-kódja.
- Nem kerül mellé a modul teljes DTO-/XML-/képernyőleltára, hívásgráfja vagy
  megismételt séma- és triggerforrás. A felhasználó külön megadott forrása megmarad.
- A prompt előírja a meglévő végpont megtartását, a metódustörzs átírását és az
  entity-alapú repository-műveletek elkészítését. Hiányzó üzleti függőséget az AI kérhet.
- Megszűnt a teljes belső feladatcsomag 160 KB-os korlátja. A tényleges AI-bemenet
  és a kimeneti keret becsült tokenigényét ellenőrzi; a forrást nem vágja le.
- Frissített kész Angular-felület és útmutatók. Ellenőrzés: docs/VALIDATION_4_33_2.md.

# 4.33.1 — reaktív mezőletiltás és látható AI-hibák

- A modulválasztó reaktív FormControl mezőjét disable/enable vezérli emitEvent=false
  mellett; megszűnt a sablonbeli disabled + formControl figyelmeztetés. A választó
  futás és mentetlen vázlat közben ténylegesen le van tiltva.
- A hiba közvetlenül a Trigger javásítása gomb mellett, aria-live/alert jelzéssel
  megjelenik, és a konzolba is bekerül a tényleges üzenet.
- HTTP 422 esetén a FastAPI/Pydantic mezőszintű hibák is olvashatók.
  Háttérfeladat-hiba és oldalfrissítés után visszatöltött hiba is megjelenik.
- Üres kivételszövegnél a backend a kivétel típusát adja vissza és naplózza.
- Az Ollama elutasított HTTP-kérésének JSON error üzenete megmarad,
  például a hiányzó modell neve; nincs automatikus ismétlés.
- A 4.33 egyszerű, entity-alapú folyamata megmaradt. Az eredeti felhasználói
  AI-leállás oka a beküldött Angular-figyelmeztetésből nem volt azonosítható.
- Ellenőrzés: docs/VALIDATION_4_33_1.md.

# 4.33 — egyszerű triggerjavásítás, entitykkel és repositorykkal

- Két fő panel: a kiválasztott trigger adatbázistáblái és a Trigger javásítása.
- A képernyőértékek bekötése opcionális, összecsukott haladó részbe került;
  a Java-átírásnak nincs külön frontend-bekötési előfeltétele.
- Az alapfolyamat JPA entityt és saját Spring repositoryt készít táblánként.
  A valódi oszlopok és PK alapján determinisztikus leképezés, összetett kulcsnál IdClass készül.
- Az AI a repository metódusait és a meglévő service-metódus üzleti törzsét adja,
  szükség esetén külön DTO-mezőkkel. Adatbázis-elérés az entitykre épülő repositoryban,
  EntityManager/Criteria API-val; nincs új JDBC/SQL/PLSQL-változat az alapfolyamatban.
- A Controller, az URL, a service-interface és a meglévő request/result szerződés megmarad.
  A repository Spring-bekötését a migrátor illeszti be a ServiceImpl-be.
- A már meglevő repository-metódusok megőrzése és újrahasználata, kiegészítő DTO-k kezelése.
  A javaslat minden érintett fájllal együtt kerül átvételre, módosulásellenőrzéssel.
- Egyszerű Beillesztés a fájlokba gomb; a teljes service fájl az alap előnézet.
  A részletes teszt-/formázási jelentések és a futtatási beállítások összecsukhatók.
- A teljes promptot a backend adja. Az alap kontextus 32768, kimenet 8192 token.
  Csak a kiválasztott trigger táblái és persistence API-jai kerülnek az AI kontextusába.
- Java 11-hez javax.persistence az alap; jpa_namespace=jakarta is beállítható.
- A 4.32.1 CSV-import javítása megmaradt. Friss Angular production build és egyszerűsített útmutatók.
- Ellenőrzés: docs/VALIDATION_4_33.md.

# 4.32.1 — fejléc nélküli, nyolcoszlopos CSV javítása

- A felület SQL-mintájának 8 oszlopa (a végén CHAR_LENGTH, CHAR_USED) fejléc nélkül
  is importálható. A korábbi 6 oszlopos és a fejléces, átrendezett export is működik.
- A felhasználó pontos sora: `OSZLOP_NEVE,VARCHAR2,40,,,N,40,B` → VARCHAR2, 40 BYTE,
  nullable=false. A CHAR hossz külön megmarad; NUMBER esetén a 22 nem lesz precision.
- A hibás CHAR_LENGTH/CHAR_USED és az eltérő mezőszámú sorok teljes egészében
  elutasításra kerülnek; a mentett szerkezet nem változik.
- A felület és az útmutató is jelzi az opcionális fejlécet. A kész Angular-build frissült.
- Ellenőrzés: docs/VALIDATION_4_32_1.md.

# 4.32 — IntelliJ CSV, DUAL és automatikus AI-feladat

- A táblaszerkezet-szerkesztő CSV-fájlból és beillesztett szövegből is kitölthető.
  A hatoszlopos, fejléc nélküli IntelliJ-export mellett fejléces, bővített CHAR/BYTE
  metaadat is támogatott. Típusellenőrzés után vázlat készül; mentés külön gombbal.
- NUMBER storage length nem lesz mezőhossz/precision. A PK-t nem következteti nullable-ből.
  Nem egyértelmű karakterhossznál jelzés vagy célzott adatbekérés marad.
- DUAL és SYS.DUAL nem szerepel hiányzó sémafüggőségként és nem kap repositoryt.
- A backend minden AI-kérésbe teljes átültetési feladatot tesz. A kötelező
  feladatíró mező megszűnt; a hiányzó forrásokhoz továbbra is van Projektminta.
- A bemenetpanel neve: „A triggerhez szükséges értékek forrása”. Konkrét példákkal,
  állapotösszesítővel és közérthető választásokkal magyarázza az adatátadást.
- A kész webfelület ugyanebből a frissített Angular-forrásból készült.
- Használat: docs/CSV_TABLASZERKEZET_HU.md. Ellenőrzés: docs/VALIDATION_4_32.md.

# 4.31 — az asszisztens beépítése az Angular migrátorba

- Egy Angular-alkalmazás, három fül: Generálás, Feladatok, Java asszisztens.
- Közös Ollama alapcím és modell a felület tetején, böngészőben menthető beállítással.
  A generálási AI-mód és a végpontonként indított Java-javaslat ugyanazt a kapcsolatot használja.
- A kész modul részleteiből és a feladatlistából közvetlen átmenet az asszisztenshez.
- Az asszisztensben teljes táblaszerkesztő, bemeneti bekötések, futásjelzés,
  hiányzó kontextus, korábbi javaslatok, diff, átnézett átvétel és friss ZIP-letöltések.
- Tabváltáskor megmaradó vázlatok; modul-/API-váltás és mentetlen vázlatok védelme.
- Aktív AI-futás visszatöltése oldalfrissítés után a Python backend állapotából.
- A korábbi külön HTML/JavaScript-felület megszűnt; a `/assistant` könyvjelző
  az Angular-felület megfelelő fülére irányítja át a modult is megőrizve.
- A kész webes build most az `angular-frontend` komponensekből készül.
  Visszaállított, zárolt függőségekkel újrafordítható npm/Angular workspace.
- A Python backend, a generátor és az AI-kódátvétel ellenőrzési szabályai megmaradtak.

Útmutató: [docs/MIGRALASI_MUNKAMENET_HU.md](docs/MIGRALASI_MUNKAMENET_HU.md).

# 4.30 — determinisztikus Java-formázás és frontend–backend bemenetek

- Az AI-javaslat teljes Java-fájlja és opcionális JDBC segédei a helyi import-
  és formázófolyamaton mennek át. Nincs formázási javítóprompt; bizonytalan
  esetben az eredeti javaslat marad és kézi formázási jelzés készül.
- A meglévő csomagnév és explicit projektimport megmarad. A formázó saját
  beállításállapottal fut; a generálás globális konfigurációját nem módosítja.
- Az előnézet, a diff, a letöltés és az átvétel ugyanazt a formázott eredményt használja.
- Új **Frontend–backend bemenetek** panel a Java asszisztens oldalán. Képernyőmező,
  modulparaméter vagy kézi/szerveroldali megjegyzés rendelhető a felismert bemenethez.
- Az automatikus bekötések valóban módosítják a generált kérés értékeit. A DTO
  szöveges értékeihez pontos decimális szöveg, Forms checkbox-kód és helyi dátum használható.
- Külön állapot a hiányzó érték, a még átadandó modulparaméter, a hívó kód nélküli
  végpont, a bizonytalan bemenetirány és a konstruktorban futó indítás.
- A SYSTEM és szerveroldali lokális változók kézi bekötési feladatok. A panelbe
  írt megjegyzés önmagában nem valósítja meg a szerveroldali kódot.
- A mentett bekötések bekerülnek az AI kontextusába, exportálhatók és webes
  újrafuttatáskor megmaradnak. Mentéshez nem kell Ollama.
- Elavult revízió, kézzel módosított komponens és újrageneráláskor változó
  bemeneti szerződés esetén nincs automatikus felülírás. Az eredeti kódról másolat marad.

Használat: [docs/INPUT_BINDINGS_HU.md](docs/INPUT_BINDINGS_HU.md).
Ellenőrzések: [docs/VALIDATION_4_30.md](docs/VALIDATION_4_30.md).

# 4.29 — triggerből felismert táblák és táblaszerkezet-bekérő

- A csak triggerek/helyi programegységek statikus SQL-jében szereplő táblák is
  bekerülnek a sémabekérőbe és a dictionary-exportba.
- Az asszisztensoldalon új **Adatbázistáblák** panel. Ismeretlen táblánál üres
  szerkesztő, hozzáadható/törölhető oszlopsorok, explicit Oracle-típus és nullable.
- Hossz, BYTE/CHAR, precision/scale, összetett PK, alapérték és megjegyzés.
  A PK/nullable ellentmondást a szerver elutasítja.
- Forrás és sorszám a hivatkozásoknál; CTE-aliasok, al-lekérdezések és normál
  táblák megkülönböztetése. Komment/szövegliterál nem lesz táblabizonyíték.
  Dinamikus, távoli és idézőjeles objektumok külön diagnózist kapnak.
- A hiányos táblát használó Java-feladat AI-hívás előtt megáll. A mentett
  szerkezet és az igazolható oszlophivatkozások a modell kontextusába kerülnek.
- Triggerből ismert tábla is kaphat opcionális JDBC POJO/repository javaslatot.
- schema.json export; webes újrafuttatás és CLI újragenerálás után megmaradó
  kézi metaadat. Új import és korábbi kézi definíció ütközése külön javítandó állapot.
- Verziólenyomat védi a párhuzamos szerkesztést. Sémaváltozás után a korábbi
  AI-javaslat elavult; új javaslat kell.
- Új Python-függőség és Node-build nélkül használható kész felület.

Használat: [docs/JAVA_ASSISTANT_HU.md](docs/JAVA_ASSISTANT_HU.md).
Pontossági fejlesztési sorrend: [docs/TOVABBFEJLESZTESI_JAVASLATOK_HU.md](docs/TOVABBFEJLESZTESI_JAVASLATOK_HU.md).
Ellenőrzések: [docs/VALIDATION_4_29.md](docs/VALIDATION_4_29.md).

# 4.28 — Java fejlesztőasszisztens

- Új, külön helyi weboldal: `/assistant`, a meglévő kész webes felületről megnyitható.
- Végpontonkénti kontextus a triggerből, hívásláncból, DTO-kból, Java-szerződésből és sémából.
- Ollama Java-kódjavaslat, kötött JSON-válasz, cache, méret- és kéréskeret.
- Hiányzó kontextus külön állapotban; félkész siker helyett pontos kérdések.
- Teljes `.java.txt` javaslatok és diffek, letölthető review ZIP.
- Explicit, lenyomatokkal védett átvétel az akció-végpontokhoz; eredeti fájlok mentése.
- Blokkolt CRUD-végpontokhoz kézzel összefésülendő javaslatok, változatlan írási kapukkal.
- Opcionális JDBC POJO és read-only repository igazolt dictionary-metaadatból, összetett kulccsal.
- Telepített JDK-val Java 11 szintaktikai ellenőrzés; strukturális hiba javítására korlátozott újrakérés.
- `backend-assist` és `backend-apply` CLI; a szokásos generálási AI mód változatlan.
- Az új képességhez nincs új Python-függőség. A kész webes oldal nem igényel Node-buildet.

Használat: [docs/JAVA_ASSISTANT_HU.md](docs/JAVA_ASSISTANT_HU.md).

Az új tesztek a generálás → Ollama-próbaválasz → diff → átvétel → friss ZIP folyamatot,
a módosult szerződés elutasítását, a Java 11 fordítást és a megmaradó modulkaput ellenőrzik.
Részletes futási eredmények: [docs/VALIDATION_4_28.md](docs/VALIDATION_4_28.md).

Az eredeti ZIP-ből az `examples` és a `web-ui` projekt hiányzik, miközben több régi
teszt és régi dokumentum hivatkozik rájuk. Ezeket nem pótoltam kitalált üzleti mintákkal.
A korábbi teljes tesztcsomag emiatt nem zöld; az új és módosított részeket külön is ellenőriztem.
