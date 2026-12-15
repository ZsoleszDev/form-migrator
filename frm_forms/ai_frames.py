"""backend_trigger_mode=ai: every DPS method is written by the Java assistant, from a short hint region.

A block's data endpoints (list, search, create, update, delete) and the LOVs get the same frame as a trigger: the
signature, @Transactional and log1x with an empty body, and a //region AI-feladat above it. The region holds only what
the method needs to work like the Forms block: the SQL Forms runs for the operation (the block query, the
INSERT/UPDATE/DELETE, the FOR UPDATE NOWAIT lock), which Row field each column fills, the record's trigger hooks in
the Forms order and what the method returns. The model writes it in the service with native SQL through the
EntityManager; no CRUD machinery, repository or JDBC is generated around it. The Domain entity and the empty
Repository of the table are there for the developer, who may move the SQL into the repository later.
"""
from __future__ import annotations

import re

from .common import decode_line_escapes

# The region title the Java assistant offers a method by (backend_assistant.ORIGINAL_CODE), like "Eredeti Forms-kód".
TITLE = "AI-feladat"
JAVA_TYPES = {"text": "String", "number": "BigDecimal", "datetime": "LocalDateTime", "unsupported": "String"}
OPERATION_TITLES = {"list": "lista", "search": "keresés", "create": "új rekord", "update": "módosítás", "delete": "törlés"}
VALIDATION_EVENTS = ("POST-CHANGE", "WHEN-VALIDATE-ITEM", "WHEN-VALIDATE-RECORD")


WIDTH = 116  # a comment line of the hints stays within the 120-character Checkstyle limit


def region(title: str, lines: list[str], indent: str) -> str:
    """The hints as a foldable comment: the Java assistant offers every method that has one; it stays on apply.
    A long hint goes on to indented lines (an SQL statement too: it is a comment, not code)."""
    result = [indent + "//region " + TITLE + ": " + title]
    for line in lines:
        result += comment(line, indent)
    result.append(indent + "//endregion")
    return "\n".join(result) + "\n"


def comment(line: str, indent: str) -> list[str]:
    """One hint as // lines: a long one goes on to indented lines (an SQL statement too: it is a comment)."""
    import textwrap
    result = []
    width = max(60, WIDTH - len(indent) - 3)
    for part in line.split("\n"):
        part = part.rstrip().replace("\\", "[backslash]")
        if not part.strip():
            result.append(indent + "//")
            continue
        lead = re.match(r"\s*", part).group(0)
        wrapped = textwrap.wrap(part, width, initial_indent="", subsequent_indent=lead + "   ",
                                break_long_words=False, break_on_hyphens=False) or [part]
        result += [indent + "// " + (lead if n == 0 else "") + piece for n, piece in enumerate(wrapped)]
    return result


def hooks(model: dict, b: dict) -> tuple[list[str], dict[str, list[str]]]:
    """The block's trigger hooks (private, the commented Forms code as their body) and their names by Forms event.

    trigger<Event>[<Item>]<Block> (triggerPostQueryOrders, triggerWhenValidateItemCodeOrders): one per trigger; the
    CRUD hints call them by name, in the Forms order.
    """
    from . import ai_triggers
    from .generate import converted_backend_triggers
    taken, sources, calls = set(), [], {}
    on_query = []
    for trigger in converted_backend_triggers(model, b):
        if not trigger.get("ai"):
            continue
        method = ai_triggers.hook_name(trigger, taken) + b["class"]
        calls.setdefault(trigger["event"], []).append(method)
        if trigger["event"] == "POST-CHANGE" and trigger.get("ai_on_query"):
            on_query.append(method)  # Forms fires POST-CHANGE on fetch too (it writes no queried column)
        sources.append(f"    private void {method}({b['class']}Row row, RuleContext context) {{\n"
                       + ai_triggers.hook_body(trigger, model).rstrip("\n") + "\n    }")
    if on_query:
        calls["FETCH"] = on_query + calls.get("POST-QUERY", [])
    elif "POST-QUERY" in calls:
        calls["FETCH"] = list(calls["POST-QUERY"])
    return sources, calls


def call_line(calls: dict, events, row: str = "row") -> str:
    """'triggerA(row, context) (EVENT); ...' of the hooks of the given events, in order."""
    parts = [f"{method}({row}, context) ({event})" for event in events for method in calls.get(event, [])]
    return "; ".join(parts)


def block_sql(model: dict, b: dict) -> dict:
    """The SQL Forms runs for the block, with :field binds (the Row field of the same name)."""
    from .generate import column_sql, key_sql, table_alias
    db, pk = b["db_items"], b["pk"]
    table = b["table"]
    select = "SELECT " + ", ".join(column_sql(i) for i in db) + " FROM " + table + table_alias(b, table)
    key = " AND ".join(key_sql(i) for i in pk)
    order = ", ".join(i["column"] for i in pk) or (db[0]["column"] if db else "1")
    query = b.get("query_plan") or {}
    where = ""
    binds = []
    if query.get("status") == "compiled":
        from .jpa_crud import bind_names
        binds = query.get("binds") or []
        where = bind_names(query.get("where_sql") or "", binds)
        order = bind_names(query.get("order_sql") or "", binds) or order
    inserts = [i for i in db if (i["insert_allowed"] or i["primary_key"]) and not i.get("rowid")]
    updates = [i for i in db if i["update_allowed"] and not i["primary_key"]]
    return {
        "query": select + (" WHERE " + where if where else "") + " ORDER BY " + order,
        "binds": binds,
        "row": select + " WHERE " + key,
        "lock": select + " WHERE " + key + " FOR UPDATE NOWAIT",
        "insert": ("INSERT INTO " + table + " (" + ", ".join(i["column"] for i in inserts) + ") VALUES ("
                   + ", ".join(":" + i["field"] for i in inserts) + ")") if inserts else "",
        "update": ("UPDATE " + table + " SET " + ", ".join(i["column"] + " = :" + i["field"] for i in updates)
                   + " WHERE " + key) if updates else "",
        "delete": "DELETE FROM " + table + " WHERE " + key,
    }


def mapping_line(b: dict) -> str:
    """Column -> Row field (type) in select-list order: the Object[] of a native query row. A query of one column
    returns the values themselves (List<Object>): there is no array to index."""
    if len(b["db_items"]) == 1:
        item = b["db_items"][0]
        return (f"a lekérdezés egy oszlopa maga a sor (Object, nem Object[]): {item['column']} -> {item['field']} "
                f"({JAVA_TYPES[item['type']]})")
    return ", ".join(f"[{n}] {i['column'] if not i.get('rowid') else 'ROWID'} -> {i['field']} ({JAVA_TYPES[i['type']]})"
                     for n, i in enumerate(b["db_items"]))


def check_line(b: dict) -> str:
    """The item properties Forms checks itself (Required, MaximumLength, NUMBER precision): one line."""
    fields = [i for i in b["items"] if i["kind"] != "button" and not i.get("rowid")]
    required = [i["name"] for i in fields if i["required"]]
    lengths = [f"{i['name']} {i['max_length']}" for i in fields if i["type"] == "text" and i["max_length"]]
    digits = [f"{i['name']} {i['precision'] - i.get('scale', 0)} egész, {i.get('scale', 0)} tizedes" for i in fields
              if i["type"] == "number" and i.get("precision")]
    parts = (["kötelező: " + ", ".join(required)] if required else []) + (["max. hossz: " + ", ".join(lengths)] if lengths else []) \
        + (["számjegyek: " + "; ".join(digits)] if digits else [])
    return "Mezőellenőrzés (HTTP 422, FormsChecks): " + "; ".join(parts) + "." if parts else ""


def list_lines(model: dict, b: dict, op: str, calls: dict) -> list[str]:
    sql = block_sql(model, b)
    lines = ["SQL (a Forms-blokk lekérdezése): " + sql["query"] + " OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY"]
    if op == "search":
        lines.append("Feltételek: " + ", ".join(f":{v['field']} = request.criteria().{v['field']}" for v in sql["binds"])
                     + "; lapozás: request.offset(), request.limit().")
    lines.append("Lapozás: offset >= 0, limit 1..200 (különben 422); :limit = limit + 1, a plusz sor jelzi: hasMore = true"
                 " (azt a sort ne add vissza).")
    lines.append(f"Sor -> new {b['class']}Row(): " + mapping_line(b) + ".")
    fetch = call_line(calls, ["FETCH"]) if calls.get("FETCH") else ""
    if fetch:
        lines.append("Minden sorra (POST-QUERY): " + fetch.replace(" (FETCH)", "") + ".")
    lines.append("Vissza: new PageResult<>(rows, context.messages(), hasMore); var context = new RuleContext().")
    return lines


def write_lines(model: dict, b: dict, op: str, calls: dict) -> list[str]:
    sql = block_sql(model, b)
    events = {e for e in calls}
    lines = ["Lépések Forms-sorrendben (var context = new RuleContext()):"]
    step = 0

    def add(text: str):
        nonlocal step
        if text:
            step += 1
            lines.append(f"{step}. {text}")
    key = ", ".join(i["field"] for i in b["pk"])
    if op in {"update", "delete"}:
        record = "value" if op == "update" else "original"
        if op == "update":
            add(f"A kulcs ({key}) nem változhat: original és value kulcsa egyezik, különben 422.")
        add("Zárolás: " + sql["lock"] + f" (:mező = original.mező). Nincs sor: 404; ha egy oszlop eltér az original-tól: 409 "
            "\"A rekord közben megváltozott.\"")
    else:
        record = "row"
    if op in {"create", "update"}:
        # Forms converts the text of a CaseRestriction item as it is typed; the screen does not, so the save does.
        cases = [f"{record}.{i['field']} = SqlValues.{i['case_restriction']}({record}.{i['field']})"
                 for i in b["items"] if i["kind"] != "button" and i.get("case_restriction")]
        if cases:
            add("Kis-/nagybetűs mezők (Forms CaseRestriction): " + "; ".join(cases) + ".")
        add(check_line(b))
    if op == "create":
        if b.get("sequence"):
            add(f"Kulcs a szekvenciából: SELECT {b['sequence']}.NEXTVAL FROM DUAL -> row.{b['pk'][0]['field']}"
                " (a képernyő nem adja meg).")
    validation = [e for e in VALIDATION_EVENTS if e in events] if op in {"create", "update"} else []
    before = {"create": ["PRE-INSERT"], "update": ["PRE-UPDATE"], "delete": ["ON-CHECK-DELETE-MASTER", "PRE-DELETE"]}[op]
    triggers = call_line(calls, validation + before, record)
    if triggers:
        add("Triggerek: " + triggers + ".")
    replacing = {"create": "ON-INSERT", "update": "ON-UPDATE", "delete": "ON-DELETE"}[op]
    statement = {"create": sql["insert"], "update": sql["update"], "delete": sql["delete"]}[op]
    if calls.get(replacing):
        add(call_line(calls, [replacing], record) + ": ez végzi a mentést (a Forms saját " + statement.split(" ", 1)[0]
            + "-ja helyett).")
    elif statement:
        add("SQL: " + statement + f" (:mező = {record}.mező).")
    after = call_line(calls, [{"create": "POST-INSERT", "update": "POST-UPDATE", "delete": "POST-DELETE"}[op]], record)
    if after:
        add("Utána: " + after + ".")
    lines.append({"create": "Vissza: new RowResult<>(row, context.messages()).",
                  "update": "Vissza: new RowResult<>(value, context.messages()).",
                  "delete": "Vissza: context.messages()."}[op])
    return lines


def contract(o: dict, model: dict, calls: dict) -> dict:
    """What the written method must contain, checked on the model's answer (answer_checks): the statements of the
    hints as written, and the hooks in their order. The paging of a list may be written either way (OFFSET/FETCH in
    the SQL or setFirstResult/setMaxResults), so only the block query itself is required."""
    if o["op"] == "lov":
        plan = o["lov"]
        inner = plan["sql"].split("SELECT * FROM (\n", 1)[-1].split("\n) lov", 1)[0]
        # columns: the screen reads the rows by these names (the dropdown's value: the column returned into the item)
        return {"sql": [inner], "calls": [], "columns": lov_labels(plan)} if not plan["blockers"] else {}
    b, op = o["block"], o["op"]
    sql = block_sql(model, b)
    if op in {"list", "search"}:
        return {"sql": [sql["query"]], "calls": list(calls.get("FETCH", []))}
    events = [e for e in VALIDATION_EVENTS] if op in {"create", "update"} else []
    events += {"create": ["PRE-INSERT", "ON-INSERT", "POST-INSERT"], "update": ["PRE-UPDATE", "ON-UPDATE", "POST-UPDATE"],
               "delete": ["ON-CHECK-DELETE-MASTER", "PRE-DELETE", "ON-DELETE", "POST-DELETE"]}[op]
    replacing = {"create": "ON-INSERT", "update": "ON-UPDATE", "delete": "ON-DELETE"}[op]
    statement = {"create": sql["insert"], "update": sql["update"], "delete": sql["delete"]}[op]
    statements = ([sql["lock"]] if op in {"update", "delete"} else []) + ([statement] if statement and not calls.get(replacing) else [])
    return {"sql": statements, "calls": [method for event in events for method in calls.get(event, [])]}


def statements(o: dict, model: dict, calls: dict) -> list[tuple[str, str]]:
    """(label, SQL) of a data endpoint for verify-db: what the hints tell the model to run, compiled in the database
    before anybody writes the method."""
    if o["op"] == "lov":
        return []  # the LOV statement is listed by its plan (compact_backend.db_statements)
    b, op = o["block"], o["op"]
    found = contract(o, model, calls)["sql"]
    if op in {"list", "search"}:
        found = [found[0] + " OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY"]
    return [(b["name"] + " " + OPERATION_TITLES[op], statement) for statement in found]


def crud_frame(o: dict, model: dict, calls: dict, log1x, user_type: str, transaction: str, info: str) -> str:
    """One data endpoint of a block: the empty log1x frame under its hint region."""
    b, op = o["block"], o["op"]
    lines = list_lines(model, b, op, calls) if op in {"list", "search"} else write_lines(model, b, op, calls)
    title = b["name"] + " / " + OPERATION_TITLES[op]
    return (f"    // {info}\n"
            f"    {transaction}\n"
            "    @Override\n"
            f"    public {o['returns']} {o['method']}({user_type} user, {o['args']}) throws Exception {{\n"
            f"        {log1x(o, '() -> {')}\n"
            + region(title, lines, "            ") +
            "        });\n"
            "    }")


def lov_frame(o: dict, log1x, user_type: str) -> str:
    """A LOV endpoint: the record group's query (with the typed-text filter) for the assistant; a LOV without one
    (static or missing record group) answers HTTP 501 and is no task."""
    plan = o["lov"]
    users = ", ".join(plan["users"]) or "—"
    info = f"    // {plan['name']} LOV ({users}; rekordcsoport: {plan['record_group'] or '—'}).\n"
    head = ("    @Transactional(readOnly = true)\n    @Override\n"
            f"    public LovResult {o['method']}({user_type} user, LovRequest request) throws Exception {{\n"
            f"        {log1x(o, '() -> {')}\n")
    if plan["blockers"]:
        reason = "; ".join(plan["blockers"])
        return (info + f"    // Nem futtatható: {reason}\n" + head
                + '            throw new ResponseStatusException(HttpStatus.NOT_IMPLEMENTED, "Ez a LOV ebben a modulban még nem érhető el.");\n'
                + "        });\n    }")
    labels = lov_labels(plan)
    # The parameters the statement really has, nothing else (a :term the SQL lacks would fail at run time): :term, the
    # text typed into the field (a null is bound as '' - "every row"); :limit, the helper gives the default and the cap
    # (the screen sends no limit: a null would fetch no row).
    from .frame_sql import parameters
    present = set(parameters(plan["sql"]))
    params = ([":term = request.term() (a mezőbe gépelt szöveg: az így kezdődő sorok; üres: mind)"] if "term" in present else [])
    params += [":limit = LovQuery.limit(request.limit()) (hiányzó: 50, legfeljebb 500)"] if "limit" in present else []
    params += [f":{b['parameter']} = LovQuery.{b['type']}(request.parameters(), {quote(b['source'])})" for b in plan["binds"]
               if b["parameter"] in present]
    lines = ["SQL (a rekordcsoport lekérdezése" + (", a beírt szövegre szűrve" if "term" in present else "") + "):",
             *plan["sql"].split("\n"),
             "Paraméterek: " + "; ".join(params) + ".",
             ("Vissza: new LovResult(LovQuery.rows(rows, " + ", ".join(quote(label) for label in labels) + "))"
              " (a sorok oszlopnév szerint, a select-lista sorrendjében)." if labels else
              "Vissza: new LovResult(sorok oszlopnév szerint: Map<String, Object>, a select-lista nevei nagybetűvel).")]
    return info + head + region(plan["name"], lines, "            ") + "        });\n    }"


def lov_labels(plan: dict) -> list[str]:
    """The column names Oracle gives the select list (the LOV's screen contract); none when they need an alias."""
    from .jpa_lov import select_labels
    from .plsql import Unsupported
    from .plsql_passthrough import normal_mode_sql
    try:
        return select_labels(normal_mode_sql(decode_line_escapes(plan["query"])), [c["column"] for c in plan["columns"]])
    except Unsupported:
        return []


def quote(text: str) -> str:
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def evidence(o: dict, model: dict) -> str:
    """backend-evidence.md: the same hints, for the developer."""
    b, op = o["block"], o["op"]
    _, calls = hooks(model, b)
    lines = list_lines(model, b, op, calls) if op in {"list", "search"} else write_lines(model, b, op, calls)
    return "AI-RA VÁR: " + b["name"] + " / " + OPERATION_TITLES[op] + "\n\n" + "\n".join(lines)


def sql_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# --- what the Forms code of a button or a hook works with, besides its SQL (hint lines of its region) -----------------

TYPE_WORDS = {"number": "szám", "datetime": "dátum", "date": "dátum"}
CONTEXT = {"GLOBAL", "PARAMETER", "SYSTEM"}
NAME_RE = r"[A-Za-z_][\w$#]*"
REFERENCE = re.compile(r":\s*(" + NAME_RE + r")(?:\s*\.\s*(" + NAME_RE + r"))?")
TARGETED = re.compile(r"\b(?:COPY|DEFAULT_VALUE)\s*\((.+?),\s*'(" + NAME_RE + r"(?:\." + NAME_RE + r")?)'\s*\)", re.I | re.S)


def literal_reads(sources: list[str], model: dict) -> list[str]:
    """BLOCK.ITEM written inside a string literal of the code: a dynamic WHERE (SET_BLOCK_PROPERTY DEFAULT_WHERE,
    ONETIME_WHERE), whose :BLOCK.ITEM Forms binds when the query runs - the screen has to send that value too. Only a
    real item of the form (or a :GLOBAL / :PARAMETER), so a colon in a message text is no read."""
    from .ai_triggers import code_text
    from .plsql_passthrough import scan
    items = {(b["name"].upper(), i["name"].upper()) for b in model.get("blocks", []) for i in b["items"]
             if i.get("kind") != "button"}
    found = []
    for source in sources:
        try:
            literals = [token[1] for token in scan(code_text(source)) if token[0] == "string"]
        except Exception:
            continue
        for literal in literals:
            for match in REFERENCE.finditer(literal):
                if not match.group(2):
                    continue
                key = (match.group(1).upper(), match.group(2).upper())
                name = ".".join(key)
                if (key in items or key[0] in {"GLOBAL", "PARAMETER"}) and name not in found:
                    found.append(name)
    return found


def typed(names: list[str], model: dict) -> list[str]:
    """BLOCK.ITEM (szám / dátum / szöveg): how the Java reads it (PlsqlValues.number / datetime / text)."""
    kinds = {(b["name"].upper(), i["name"].upper()): TYPE_WORDS.get(i.get("type"), "szöveg")
             for b in model.get("blocks", []) for i in b["items"] if i.get("kind") != "button"}
    return [n + (" (" + kinds[tuple(n.upper().split(".", 1))] + ")" if tuple(n.upper().split(".", 1)) in kinds else "")
            for n in names]


def screen_writes(sources: list[str], model: dict, own: str | None = None) -> list[str]:
    """The screen values the code assigns, in order: :B.I := ..., SELECT / FETCH ... INTO :B.I, COPY(x, 'B.I'),
    DEFAULT_VALUE(x, 'GLOBAL.X'). An unqualified :ITEM is the item of `own` (the trigger's block), when it has one."""
    from .ai_triggers import code_text
    items = {(b["name"].upper(), i["name"].upper()) for b in model.get("blocks", []) for i in b["items"]}
    found = []

    def key(block: str, item: str | None) -> str | None:
        pair = (block.upper(), item.upper()) if item else ((own.upper(), block.upper()) if own else None)
        return ".".join(pair) if pair and (pair in items or pair[0] in CONTEXT) else None

    for source in sources:
        code, writes = code_text(source), []
        for match in re.finditer(REFERENCE.pattern + r"\s*:=", code):
            writes.append((match.start(), key(match.group(1), match.group(2))))
        for match in re.finditer(r"\bINTO\b", code, re.I):
            before = re.search(r"(\w+)\s*$", code[:match.start()])
            if before and before.group(1).upper() in {"INSERT", "MERGE"}:
                continue
            stop = re.search(r"\bFROM\b|;|\bWHERE\b", code[match.end():], re.I)
            for ref in REFERENCE.finditer(code[match.end():match.end() + (stop.start() if stop else 0)]):
                writes.append((match.end() + ref.start(), key(ref.group(1), ref.group(2))))
        for match in TARGETED.finditer(code):
            block, _, item = match.group(2).partition(".")
            writes.append((match.start(), key(block, item or None)))
        for _, name in sorted(writes, key=lambda write: write[0]):
            if name and name not in found:
                found.append(name)
    return found


SQL_STATEMENT = re.compile(r"\b(?:SELECT|INSERT|UPDATE|DELETE|MERGE)\b[^;]*", re.I)
ORACLE_PACKAGES = ("DBMS_", "UTL_", "APEX_", "OWA_")
FRAMEWORK_PREFIXES = ("QMS$", "CG$", "CGTE$")


def local_names(code: str) -> set[str]:
    """The names the code declares itself: its procedures, functions, cursors, variables, parameters, loop indexes."""
    names = {m.group(1) for m in re.finditer(r"\b(?:FUNCTION|PROCEDURE|CURSOR)\s+(" + NAME_RE + r")", code, re.I)}
    # a variable, record or collection: t(i) and r.field are no calls
    names |= {m.group(1) for m in re.finditer(r"(?m)^\s*(" + NAME_RE + r")\s+(?!IN\b|OUT\b)[A-Za-z_][\w$#.%]*"
                                              r"(?:\s*\([\d\s,]*\))?\s*(?::=|;)", code)}
    names |= {m.group(1) for m in re.finditer(r"\bFOR\s+(" + NAME_RE + r")\s+IN\b", code, re.I)}
    for header in re.finditer(r"\b(?:FUNCTION|PROCEDURE|CURSOR)\s+" + NAME_RE + r"\s*\(([^)]*)\)", code, re.I):
        names |= {m.group(1) for m in re.finditer(r"(?:^|,)\s*(" + NAME_RE + r")\s", header.group(1))}
    return {n.upper() for n in names}


def dotted_references(code: str) -> list[str]:
    """PKG.NAME without parentheses outside the SQL statements and literals: a package function or variable
    (IF pkg.allowed THEN); calls with parentheses are discovery's (scan)."""
    from .plsql_passthrough import scan as lex
    try:
        text = "".join(" " * len(t[1]) if t[0] == "string" else t[1] for t in lex(code))
    except Exception:
        return []
    text = SQL_STATEMENT.sub(lambda m: " " * len(m.group()), text)
    pattern = r"(?<![\w$#:.%])(" + NAME_RE + r")\s*\.\s*(" + NAME_RE + r")(?![\w$#])(?!\s*[.(%])"
    return [(m.group(1) + "." + m.group(2)).upper() for m in re.finditer(pattern, text)]


def outside_calls(sources: list[str], model: dict, skip: list[str] = ()) -> list[str]:
    """The routines (and package variables) the code uses that are no part of the module: not a Forms or SQL built-in,
    not a program unit of the form or of an attached library, not declared in the code itself, not the framework
    plumbing already noted."""
    from .ai_triggers import code_text
    from .discovery import scan
    from .plsql_passthrough import local_units
    units = local_units(model)
    skipped = {re.match(r"[\w$#.]*", s.strip()).group().upper() for s in skip}
    declared = set().union(*(local_names(code_text(source)) for source in sources)) if sources else set()
    blocks = {b["name"].upper() for b in model.get("blocks", [])}
    found = []
    for source in sources:
        # a function inside a SQL statement runs in the database with the statement: nothing to call or miss
        names = [c["name"].upper() for c in scan(source)["calls"] if c["kind"] == "unresolved" and not c.get("in_sql")]
        names += dotted_references(code_text(source))
        for name in names:
            head = name.split(".")[0]
            if name in units or head in units or name in declared or head in declared or name in skipped:
                continue
            if head in blocks or head in CONTEXT:
                continue
            if "." in name and (head == "SYS" or head.startswith(ORACLE_PACKAGES)) or head.startswith(FRAMEWORK_PREFIXES):
                continue  # Oracle-supplied packages; the Headstart/Designer framework
            if name not in found:
                found.append(name)
    return found


def package_variables(unit: dict) -> list[str]:
    """The variables declared in a package's spec or at the top of its body (not constants, cursors, types)."""
    from .ai_triggers import code_text
    parts = []
    spec = re.search(r"\bPACKAGE\s+(?!BODY\b)\S+\s+(?:IS|AS)\b(.*)\bEND\b", code_text(unit.get("spec", "")), re.I | re.S)
    body = re.search(r"\bPACKAGE\s+BODY\s+\S+\s+(?:IS|AS)\b(.*?)(?=\b(?:PROCEDURE|FUNCTION|BEGIN)\b)",
                     code_text(unit.get("body", "")), re.I | re.S)
    parts += [m.group(1) for m in (spec, body) if m]
    found = []
    for part in parts:
        for statement in part.split(";"):
            statement = statement.strip()
            if re.match(r"(?:PROCEDURE|FUNCTION|CURSOR|TYPE|SUBTYPE|PRAGMA|END)\b", statement, re.I):
                continue
            declared = re.match(r"(" + NAME_RE + r")\s+(?!CONSTANT\b|EXCEPTION\b)[A-Za-z_]", statement, re.I)
            if declared and declared.group(1).upper() not in found:
                found.append(declared.group(1).upper())
    return found


def package_state(sources: list[str], model: dict) -> list[str]:
    """PKG.VARIABLE (írja / olvassa / írja és olvassa) for the package variables the code uses: Forms keeps them between
    the calls of one session, a stateless Java service does not."""
    from .ai_triggers import code_text
    from .plsql_passthrough import local_units
    joined = "\n".join(code_text(s) for s in sources)
    targets = " ".join(joined[m.end():m.end() + (stop.start() if stop else 0)]  # the INTO lists: written
                       for m in re.finditer(r"\bINTO\b", joined, re.I)
                       for stop in [re.search(r"\bFROM\b|;|\bWHERE\b", joined[m.end():], re.I)])
    found = []
    for name, unit in local_units(model).items():
        if unit.get("kind") != "package" or not re.search(r"(?<![\w$#])" + re.escape(name) + r"(?![\w$#])", joined, re.I):
            continue
        shown = any(code_text(unit.get(part, "")).strip() and code_text(unit.get(part, "")).strip() in joined
                    for part in ("spec", "body"))
        for variable in package_variables(unit):
            pattern = r"(?<![\w$#])(?:" + re.escape(name) + r"\s*\.\s*)?" + re.escape(variable) + r"(?![\w$#])"
            uses = len(re.findall(pattern, joined, re.I)) - (1 if shown else 0)  # the declaration is no use
            writes = len(re.findall(pattern + r"\s*:=", joined, re.I)) + len(re.findall(pattern, targets, re.I))
            if uses <= 0:
                continue
            how = "írja és olvassa" if writes and uses > writes else "írja" if writes else "olvassa"
            found.append(f"{name}.{variable} ({how})")
    return found


MAX_OUTSIDE_CALLS = 12


def code_facts(sources: list[str], model: dict, own: str | None = None, framework: list[str] | None = None,
               screen: bool = True) -> list[str]:
    """What the Forms code relies on beyond its own text, one comment line each: the screen values it writes back
    (screen: a plain button), the routines outside the module, the package variables Forms keeps between calls."""
    notes = []
    if screen:
        writes = screen_writes(sources, model, own)
        items = [w for w in writes if w.split(".", 1)[0] not in CONTEXT]
        globals_ = [w for w in writes if w.startswith("GLOBAL.")]
        if items:
            notes.append("A képernyőre visszaírja: " + ", ".join(typed(items, model)) + ".")
        if globals_:
            notes.append("GLOBAL-értéket ír: " + ", ".join(globals_) + ".")
    calls = outside_calls(sources, model, framework or ())
    if calls:
        shown = ", ".join(calls[:MAX_OUTSIDE_CALLS]) + (f" és még {len(calls) - MAX_OUTSIDE_CALLS}"
                                                         if len(calls) > MAX_OUTSIDE_CALLS else "")
        notes.append("Nem a modul kódja (adatbázis-rutin vagy csatolt könyvtár, a forrása itt nincs): "
                     + shown + ". Ne találd ki, mit csinál: hívd úgy, ahogy a feladat megadja, különben írd a "
                     "MISSING alá.")
    state = package_state(sources, model)
    if state:
        notes.append("Forms-csomagváltozó (a Forms a hívások között megőrzi, a Java-szolgáltatás nem): "
                     + ", ".join(state) + ". Ezen a kódon belül helyi változó; ha egy másik hívás olvassa, "
                     "írd a NOTES alá.")
    return notes


MAX_SQL_HINTS = 8


def sql_hints(sources: list[str], model: dict, block: dict | None = None) -> list[str]:
    """The SQL of the Forms code as native SQL with named parameters, one line per statement: where each parameter
    comes from and where a SELECT INTO's values go. block: a record hook's block, whose items are fields of `row`.

    Only a restatement of statements that are in the commented code anyway (the same text, binds renamed): the model
    runs them through the EntityManager as written."""
    from .ai_triggers import code_text
    from .jpa_sql import find
    from .common import name
    fields = {(b["name"].upper(), i["name"].upper()): i["field"] for b in model.get("blocks", []) for i in b["items"]}
    own = block["name"].upper() if block else None
    lines, total = [], 0
    for source in sources:
        text = code_text(source)
        for found in find(text):
            total += 1
            if len(lines) >= MAX_SQL_HINTS:
                continue
            names: dict[str, str] = {}

            def describe(reference: str) -> tuple[str, str]:
                """A bind -> (parameter name, its Java value or screen source)."""
                parts = [p.strip().upper() for p in reference.lstrip(":").split(".")]
                if len(parts) == 1 and own:
                    parts = [own, parts[0]]
                if len(parts) == 2 and (parts[0], parts[1]) in fields:
                    field = fields[(parts[0], parts[1])]
                    value = "row." + field if parts[0] == own else parts[0] + "." + parts[1]
                    return field, value
                if len(parts) == 2:  # :GLOBAL.X, :PARAMETER.X, :SYSTEM.X or an unknown item
                    return name((parts[0] if parts[0] not in {"GLOBAL", "PARAMETER", "SYSTEM"} else parts[0].lower())
                                + "_" + parts[1]), parts[0] + "." + parts[1]
                return name(parts[0]), parts[0]

            tokens = found.tokens
            skip, targets = range(0), []
            if found.kind == "select":  # SELECT ... INTO targets FROM ...: the INTO part is the Java side
                depth, start = 0, None
                for k, token in enumerate(tokens):
                    depth += {"(": 1, ")": -1}.get(token[1], 0)
                    if depth == 0 and token[1].upper() == "INTO" and start is None:
                        start = k
                    elif depth == 0 and token[1].upper() == "FROM" and start is not None:
                        skip, targets = range(start, k), tokens[start + 1:k]
                        break
            pieces, params, previous = [], [], None
            for k, token in enumerate(tokens):
                if k in skip:
                    previous = None
                    continue
                value = token[1]
                if token[0] == "bind":
                    parameter, source = describe(value)
                    if names.get(parameter, source) != source:
                        parameter = name(source.replace(".", "_"))
                    names[parameter] = source
                    if (parameter, source) not in params:
                        params.append((parameter, source))
                    value = ":" + parameter
                spaced = previous is None or token[2] > previous
                pieces.append((" " if spaced and pieces else "") + value)
                previous = token[3]
            statement = sql_text("".join(pieces))
            line = ("SQL (sorok): " if found.kind in {"cursor", "loop"} else "SQL: ") + statement
            if params:
                line += " — " + ", ".join(f":{p} = {v}" for p, v in params)
            if targets:
                outs = []
                for target in "".join(t[1] if t[0] != "bind" else " " + t[1] + " " for t in targets).split(","):
                    target = target.strip()
                    if not target:
                        continue
                    outs.append(describe(target)[1] if target.startswith(":") else target)
                line += "; eredmény -> " + ", ".join(outs)
            lines.append(line)
    if total > len(lines):
        lines.append(f"(+{total - len(lines)} további SQL-utasítás a kódban.)")
    return lines
