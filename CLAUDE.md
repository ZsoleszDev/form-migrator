# Forms migrátor: fejlesztői jegyzet Claude-nak

Oracle Forms (Forms2XML export, FMB/XML) → Angular képernyő + Java (Spring, Java 11) backend. AI módban
(`"backend_trigger_mode": "ai"`) a DPS ServiceImpl **minden metódusát a helyi AI írja**: Ollama, jellemzően
qwen3-coder:30b, egy CPU-s laptopon. A migrátor determinisztikus része adja a keretet és a kikommentezett
tippeket (`//region AI-feladat …`, `//region Eredeti Forms-kód: …`). Ellenőrzi és helyben javítja a választ; az
üzleti logikát az AI írja.

## Alapelvek (a tulajdonos kérése, mindig érvényesek)

- **Csak általános megoldás.** Soha ne kerüljön a promptba egy-egy esetre szabott szabály vagy példa: „ilyet még
  véletlenül se csinálj egyszer se, hogy egy valamiért beégetünk valamit az ai-ba … rengeteg féle még ennél jóval
  bonyolultabb dolgokat kell majd átalakítania”. Ami egy esetben elromlik, azt determinisztikusan, általánosan kell
  javítani (tipp, ellenőrzés, helyi javítás), nem promptsorral.
- A `//region` blokkok maradnak: az eredeti Forms-kód és a tippek a generált Java-ban.
- A Java karcsú, idiomatikus Java 11, PMD/Checkstyle-tiszta, és nem „Forms-szagú”.
- A lekérdezés, a módosítás és a beszúrás pontosan úgy működjön, mint a Formsban. Törlést a képernyő nem küld.
- A CPU-idő számít: a prompt minden bájtját a laptop olvassa. A system prompt adatelérési módonként állandó (a
  modell prefix-cache-eli), a feladatfüggő rész a user promptban van. A méretkorlátokat teszt őrzi
  (`tests/test_backend_assistant.py`: user < 4400, system < 2700 bájt).
- Biztonságos, de az AI-nak elég szabadságot adó „arany középút”; ne bonyolítsd túl.

## Felépítés (a fő út)

| Lépés | Modulok (`frm_forms/`) |
| --- | --- |
| XML → modell | `xmlmodel`, `ui_model`, `plsql_passthrough` (`local_units`: programegységek, csatolt könyvtárak) |
| Felderítés | `discovery` (`scan`: hívások, bindek, SQL; `build_map`: akciók, elérhető kód) |
| Java-keret + tippek | `compact_backend` (`ai_action_method`: gombok), `ai_triggers` (`hook_body`: rekordtriggerek), `ai_frames` (SQL-tippek, `code_facts`: típusok, visszaírt mezők, modulon kívüli hívások, csomagváltozók), `frame_sql`, `backend_lovs`, `jpa_crud` |
| Prompt | `backend_assistant` (feladatok, `preview`), `assistant_context` (`system_prompt`, szabályok), `dto_dialect` (céges DTO-nevek) |
| Válasz | `assistant_reply` (sorrend: `use_constants` → `forms_refs` → `sql_binding.bind` → `drop_extra` → `answer_checks.bind` → `unused`), `sql_binding`, `answer_checks`, `java_lint`, `reply_repair` |
| Képernyő | `angular_screen`, `screen_code` (metódusok: LOV, gombok, mentés), `presentation`, `ts_imports` + `java_imports` (importok a `java-imports.json`-ból) |
| Frontend AI | `frontend_assistant` (opcionális átírás signalokra) |
| Web | `python -m frm_forms.web --port 8000`; AI-napló: `/ai-log` |

A hibák három szintje a válaszon: **javítás** helyben, AI-hívás nélkül; **figyelmeztetés**; **hiba**. Hiba csak
az, ami nem fordulna le, biztosan elszállna futáskor, vagy biztonsági kérdés; ilyenkor pontos javítási kérés
megy vissza a modellnek (alapból legfeljebb 3 hívás: a tulajdonosnak a pontosság fontosabb a sebességnél). A
létre nem hozott változót és a meg nem írt metódust a `java_names` találja meg a végső kódban (metódusonként,
blokk-hatókörrel); az egyértelmű értékűt (java-variables.json, a gomb képernyőértéke) helyben deklarálja.

## Céges keretrendszer (a generált kód ezekre épül)

### Frontend

- A komponens `extends ServiceBase` (`this.url(...)`, `this.modName`, `this.router`).
- `WFF` (`wf-package`): `WFF.err(title, error)`, `WFF.debug(name, value)`, `WFF.trim(value, chars?)`.
- `FormBlocksComponent` (`<ank-form-block>`): `[formStructure]` input, `(formGroupGenerated)` output. A régiók
  szerkezete: `protected readonly structures: Record<string, FormBlock.Structure[]>`, a sablonban
  `structures['regio']`.
- Egy `FormBlock.Structure` mezői például: `type` (`'text'`, `'dropdown'`, `'calendar'`, `'button'` …),
  `ownId` (a generátorban a Forms-név: `'BLOKK.MEZO'`), `formControlName`, `labelText`, `col`, `inputInfo`,
  `maxLenght` (sic, a céges interfész így írja), `options`, `optionLabel`, `optionValue`, `onClick`.
- **Autocomplete nincs** (a tulajdonos döntése): a LOV-os mező lenyíló lista (`select` widget, `type: 'dropdown'`).
  Az opcióit a `load<Mező>Options` tölti a LOV-végpontról (`term: ''`, `limit: 500`), az `onFormGroupGenerated`-ből,
  és újra, ha egy paraméterként olvasott képernyőmező változik; újra csak változott paraméterrel kér.
- **Céges (AWU) módban a válasz `RestResponseDto` borítékban jön**, az adat egy szinttel lejjebb, ismeretlen
  mezőnév alatt. A képernyő minden válaszolvasása a `migrationData(response, 'rows' …)` segéden megy át: az a boríték
  alatti objektumot adja, amelyben a várt mezők vannak. Közvetlen `res.rows` céges módban üres listát ad.
- **Az űrlapblokk csak a teljesen felülírt struktúrát veszi észre**, a benne módosított mezőt nem (új tömbben
  sem). Struktúrát mindig az `FBU`-val változtass, és az eredménnyel írd felül a régiót:

  ```ts
  import { FBU } from 'wf-structure';
  this.structures['regio'] = FBU.modifyStructure(this.structures['regio'] ?? [], 'ownId', 'BLOKK.MEZO', 'options', options);
  ```

  Az `FBU` API-ja (statikus metódusok, `FBU.…` a komponensben):

  ```ts
  pushToStructures(itemToPush: FormBlock.Structure, structures: FormBlock.Structure[], searchKey?: keyof FormBlock.Structure, searchVal?: any): FormBlock.Structure[]
  removeFromStructures(structures: FormBlock.Structure[], searchKey: keyof FormBlock.Structure, searchVal: any): FormBlock.Structure[]
  modifyStructure<T extends FormBlock.Structure | FormBlock.Structure[]>(structures: T, searchKey, searchVal, modifyKey, modifyVal): T
  deleteStructure<T extends FormBlock.Structure | FormBlock.Structure[]>(structures: T, searchKey, searchVal, deleteKey): T
  ```

- Importok: a `java-imports.json` (`"FBU": { "ts": "wf-structure" }`, `"WFF": { "ts": "wf-package" }`) adja őket.
  Ha egy név hiányzik a térképből, a generátor `// TODO: importáld a saját csomagodból: …` sort ír. Új céges nevet a
  tesztek csonkjaiba is fel kell venni: `tests/ts_stubs/company.ts`, `tests/ts_stubs/angular/company.ts`,
  `tests/screen_support.py` `COMPANY_NAMES`.

### Backend

- A service metódusa: `return log1x(log, <Modul>Constants.<NÉV>_NAME, user, null, () -> { ... });`, a felhasználó
  `UserDto`. Céges (AWU) modulban a DTO-k a modul saját nevei (`RtActionResultDto`, getterek): lásd `dto_dialect`.
- SQL csak az `entityManager` natív lekérdezéseivel, nevesített paraméterekkel (`SqlValues.bind`). Repository és
  JDBC nincs a service-ben; a JPA Domain és az üres repository a fejlesztőé.
- `CommonMigrateTools` (sablon: `frm_forms/templates/CommonMigrateTools.java.tpl`): `SqlValues`, `RuleContext`,
  `FormsErrors`, `PlsqlValues` (képernyőértékek: `text`/`number`/`datetime`/`put`), `LovQuery`, és AI módban
  `DbRoutine` (aláírás nélküli adatbázis-rutin hívása a nevével; a hívás fölé a migrátor TODO-t ír). Projektenként
  egy példány. Ha változik, emeld a `VERSION`-t: a régi példányra a migrátor figyelmeztet (`project_deploy`). Az
  AI-módú részt `// frm:ai-begin`/`// frm:ai-end`, a régi módokét `// frm:legacy-begin`/`-end` keretezi.
- A `java-variables.json` mezői (például `formsCommonsRepository`) a service-ben használhatók.
- Kulcs nélküli adatbázisblokk (AI mód, `rules.NO_KEY`): olvasható (lista, keresés, lekérdezőgomb), de JPA Domaint és
  írási végpontot (új rekord, módosítás, törlés) csak kulccsal kap.
- A promptban az eredeti Forms-kód PL/SQL-megjegyzések nélkül áll (`ai_triggers.without_comments`), mert a kis modell a
  kikommentezett régi kódot is lefordítaná. A Java-fájl régiója szó szerinti marad.

## Fejlesztés és ellenőrzés

- Python 3.13. Egy tesztfájl:

  ```bash
  python3 -m unittest discover -s tests -p "test_sql_binding.py"
  ```

  Egy osztály: `PYTHONPATH=.:tests python3 -m unittest test_ai_triggers.AiFramesTests`.
- Teljes futás: `python3 -m unittest discover -s tests` (kb. 7 perc). **Alapállapot: 98 bukó teszt**, mind a
  hiányzó `examples/` mappa miatt (`examples/*.xml`, `examples/schema.json`). Új hibát az ezekhez mért eltérés
  jelez: a `FAIL:`/`ERROR:` sorokat vesd össze.
- A tesztek nem olvassák a fejlesztő `java-imports.json`-ját (`FRM_JAVA_IMPORT_MAP=-`).
- TypeScript-ellenőrzés: `tsc` (vagy `FRM_TSC=…`). Az Angular-fordító ellenőrzése csak
  `FRM_NGC=$PWD/node_modules/.bin/ngc` mellett fut (`test_screen_component.test_angular_compiler_strict_templates`).
- A tippek és a promptok átnézése egy valódi formon:

  ```bash
  python3 scripts/review_prompts.py tests/fixtures/felmeres_replika_fmb.xml --out /tmp/review
  ```

  A `prompts/<metódus>.txt` a feladat user promptja, a méretekkel. Egy másik valósághű minta:
  `tests/fixtures/lekerdezo_gomb_fmb.xml` (lekérdezőgomb futáskor összerakott `DEFAULT_WHERE`-rel, kulcs nélküli
  blokkra, kikommentezett régi kóddal; céges beállítással: `--config` `AWU_AZON`-nal). Erre van a `prompt-reviewer` agent is
  (`.claude/agents/prompt-reviewer.md`).
- Dokumentáció minden változásnál:
  - `MIGRATION_NOTES.md`: a legfelső „Következő változat” szakasz elejére egy pont, félkövér címmel, rövid
    magyar mondatokkal (mi volt a baj, mi most a működés);
  - a témához tartozó leírás a `docs/` alatt: `JAVA_ASSISTANT_HU.md` (tippek, prompt, válaszjavítás),
    `FRONTEND_SCREEN_HU.md` (képernyő), `FRONTEND_AI_HU.md` (frontend AI).
- Nyelv: a felhasználónak szóló szöveg magyar (kommentek a generált kódban, tippek, dokumentáció, UI-üzenetek); a
  Python-kód kommentjei és docstringjei angolul. A promptszabályok angolul, a tippek magyarul.
- Git: soha ne force-pusholj; PR-t csak kérésre nyiss.
