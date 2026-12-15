"""Database routines the Forms code calls, as typed Java methods the Java assistant calls instead of re-implementing them.

A stored procedure or function (KOD_PKG.CHECK_INSERT) keeps running in Oracle, exactly as the Forms code called it:
the same name (synonyms and the current schema resolve it as before), the same parameters by position or by name, the
database defaults for the omitted ones. Only routines with a reviewed signature (schema.json "procedures": dictionary-sql
and dictionary-import) get a method; the model is told the others are missing instead of guessing their logic.

The methods live in the module's routine class, <Module>DbRoutines (a @Repository next to the ServiceImpl, JDBC
CallableStatement through CommonMigrateTools.DbCalls: OUT and IN OUT parameters, and functions that write, run as in
PL/SQL), added when an applied proposal first calls them. The service calls them through its @Autowired field and has
no JDBC itself.
"""
from __future__ import annotations

import re

from .common import jstr, name as java_name

JAVA = {"text": "String", "number": "BigDecimal", "datetime": "LocalDateTime"}
SQL_TYPES = {"text": "Types.VARCHAR", "number": "Types.NUMERIC", "datetime": "Types.TIMESTAMP"}
NAMED = re.compile(r"^\s*([A-Za-z][\w$#]*)\s*=>")
# Oracle-supplied packages exist in every database; the model knows them (DBMS_OUTPUT, UTL_FILE ...).
STANDARD = ("DBMS_", "UTL_", "SYS.", "OWA_", "HTP.", "HTF.", "APEX_")
CALL_KINDS = {"external_candidate", "unresolved", "ambiguous_local_program_unit"}


def holder(module: str) -> tuple[str, str]:
    """(class, the service's field) of the module's routine class: KodDbRoutines, kodDbRoutines."""
    cls = java_name(module, "pascal") + "DbRoutines"
    return cls, cls[0].lower() + cls[1:]


def resolve(name: str, procedures: dict) -> tuple[str, dict] | None:
    """The reviewed signature of a called routine: the name as called, else the one OWNER.NAME ending with it."""
    upper = name.upper()
    if upper in procedures:
        return upper, procedures[upper]
    found = [key for key in procedures if key.endswith("." + upper)]
    return (found[0], procedures[found[0]]) if len(found) == 1 else None


def call_parameters(arguments: list[str], signature: dict) -> list[dict] | str:
    """The parameters one call passes (positional or by name), or the reason it cannot be called from Java."""
    params = signature["arguments"]
    named = [NAMED.match(a) for a in arguments]
    if any(named):
        if not all(named):
            return "mixed positional and named arguments"
        by_name = {p["name"].upper(): p for p in params}
        chosen = []
        for match in named:
            param = by_name.get(match.group(1).upper())
            if param is None:
                return "unknown parameter name: " + match.group(1)
            chosen.append(param)
        used = {p["name"].upper() for p in chosen}
        omitted = [p for p in params if p["name"].upper() not in used]
    else:
        if len(arguments) > len(params):
            return f"{len(arguments)} arguments, the signature has {len(params)} parameters"
        chosen, omitted = params[:len(arguments)], params[len(arguments):]
    if any(not p["default"] for p in omitted):
        return "the call omits a parameter without a default"
    for param in chosen:
        if param["type"] not in JAVA:
            return f"unsupported parameter type: {param['name'] or '?'} ({param['type']})"
    return [dict(p, named=any(named)) for p in chosen]


def method_source(method: str, routine: str, key: str, signature: dict, params: list[dict], owner: str = "", field: str = "") -> dict:
    """One typed Java method (and its OUT holder class) for one call shape of a routine."""
    names, java_params, binds = [], [], []
    outs = [(i, p) for i, p in enumerate(params) if "OUT" in p["mode"]]
    for index, param in enumerate(params):
        variable = java_name((param["name"] or "arg" + str(index + 1)).lower())
        while variable in names:
            variable += "_"
        names.append(variable)
        if param["mode"] != "OUT":
            java_params.append(JAVA[param["type"]] + " " + variable)
        if param["mode"] == "IN":
            binds.append(f"DbCalls.in({variable}, {SQL_TYPES[param['type']]})")
        elif param["mode"] == "IN OUT":
            binds.append(f"DbCalls.inOut({variable}, {SQL_TYPES[param['type']]})")
        else:
            binds.append(f"DbCalls.out({SQL_TYPES[param['type']]})")
    named = any(p.get("named") for p in params)
    placeholders = ", ".join((p["name"].upper() + " => ?") if named else "?" for p in params)
    holder, holder_source = None, ""
    if signature["kind"] == "function":
        returns = JAVA[signature["returns"]]
        sql = (f"BEGIN ? := {routine}({placeholders}); END;" if named
               else "{? = call " + routine + (f"({placeholders})" if params else "") + "}")
        call = f"DbCalls.function(jdbc, {jstr(sql)}, {SQL_TYPES[signature['returns']]}" + "".join(", " + b for b in binds) + ")"
        body = f"        return ({returns}) {call};"
    else:
        sql = (f"BEGIN {routine}({placeholders}); END;" if named
               else "{call " + routine + (f"({placeholders})" if params else "") + "}")
        call = f"DbCalls.call(jdbc, {jstr(sql)}" + "".join(", " + b for b in binds) + ")"
        if not outs:
            returns, body = "void", f"        {call};"
        elif len(outs) == 1:
            index, param = outs[0]
            returns = JAVA[param["type"]]
            body = f"        Object[] out = {call};\n        return ({returns}) out[{index}];"
        else:
            holder = method[0].upper() + method[1:] + "Out"
            returns = holder
            fields = "\n".join(f"        public {JAVA[p['type']]} {names[i]};" for i, p in outs)
            holder_source = (f"    /** {routine}: a kimenő (OUT, IN OUT) paraméterek értéke. */\n"
                             f"    public static final class {holder} {{\n{fields}\n    }}\n\n")
            sets = "\n".join(f"        result.{names[i]} = ({JAVA[p['type']]}) out[{i}];" for i, p in outs)
            body = (f"        Object[] out = {call};\n        var result = new {holder}();\n{sets}\n        return result;")
    header = f"public {returns} {method}({', '.join(java_params)})"
    types = tuple(p.split(" ")[0] for p in java_params)
    described = ", ".join(("OUT " if p["mode"] == "OUT" else "IN OUT " if p["mode"] == "IN OUT" else "")
                          + (p["name"].upper() or "?") for p in params)
    source = (holder_source + f"    // Adatbázis-rutin: {routine} (schema.json: {key}); az adatbázisban fut, ahogy a Forms-kód hívta.\n"
              f"    {header} {{\n{body}\n    }}\n")
    outs_text = ", ".join(p["name"].upper() for _, p in outs)
    returns_text = ("" if returns == "void" else f": returns {outs_text}" if signature["kind"] == "procedure" and len(outs) == 1
                    else f": returns {owner + '.' if owner else ''}{holder} with the fields {', '.join(names[i] for i, _ in outs)}"
                    if holder else "")
    call = header.replace("public ", "", 1)
    if field:  # the service calls it on its field: kodDbRoutines.kodPkgCheckInsert(...)
        typ, rest = call.split(" ", 1)
        call = (owner + "." + typ if holder and typ == holder else typ) + " " + field + "." + rest
    return {"method": method, "routine": routine, "key": key, "header": header, "types": types, "source": source,
            "holder": holder, "describe": f"{call} = {routine}({described}){returns_text}"}


def plan(sources: list[dict], procedures: dict, catalog: dict | None = None, module: str = "") -> tuple[list[dict], list[str]]:
    """(typed methods, "NAME: why it has none" for the prompt) of the calls of a task's Forms code.

    sources: the task's code (discovery entries with their calls); procedures: rules.procedure_signatures().
    """
    from .framework import framework_name
    methods, refused, shapes = [], [], {}
    for source in sources:
        for call in source.get("calls", []):
            name = call["name"].upper()
            if call.get("kind") not in CALL_KINDS or name.startswith(STANDARD) or call.get("in_sql"):
                continue  # a function inside a SQL statement runs in the database with the statement
            if catalog and framework_name(name, catalog):
                continue
            resolved = resolve(name, procedures)
            if resolved is None:
                if "." in name and name + ": no reviewed signature" not in refused:
                    refused.append(name + ": no reviewed signature")
                continue
            key, signature = resolved
            params = call_parameters(call.get("arguments", []), signature)
            if isinstance(params, str):
                if signature["kind"] == "function" and any("OUT" in p["mode"] for p in signature["arguments"]):
                    params = "a function with OUT parameters"
                text = name + ": " + params
                if text not in refused:
                    refused.append(text)
                continue
            if signature["kind"] == "function" and (signature.get("returns") not in JAVA or any("OUT" in p["mode"] for p in params)):
                text = name + ": " + ("a function with OUT parameters" if signature.get("returns") in JAVA
                                      else "unsupported return type: " + str(signature.get("returns")))
                if text not in refused:
                    refused.append(text)
                continue
            shape = (name, tuple((p["name"].upper(), p["mode"], p.get("named", False)) for p in params))
            if shape in shapes:
                continue
            # Overloads per call shape; the same parameter types (or OUT holder) under one name would not compile.
            base = java_name(name.lower().replace(".", "_"))
            method, n = base, 2
            owner, variable = holder(module) if module else ("", "")
            entry = method_source(method, name, key, signature, params, owner, variable)
            while any((m["method"] == entry["method"] and m["types"] == entry["types"])
                      or (entry["holder"] and m["holder"] == entry["holder"]) for m in methods):
                method, n = base + str(n), n + 1
                entry = method_source(method, name, key, signature, params, owner, variable)
            entry["service_hint"] = entity_manager_hint(name, signature, params)
            shapes[shape] = entry
            methods.append(entry)
    return methods, refused


def by_name(sources: list[dict], model: dict, catalog: dict | None,
            methods: list[dict]) -> tuple[list[str], list[str], list[str]]:
    """(routines the service calls by their name, "NAME: why not" for the rest, the names among the first that are
    surely calls) among the routines outside the module (ai_frames.outside_calls) that the task's code calls without
    a reviewed signature. A dotted name without parentheses (IF pkg.allowed THEN) may also be a package variable.

    data access "service": CommonMigrateTools.DbRoutine reads the signature in the database when it first runs, so
    the call stays in Oracle exactly as the Forms code made it. A call with named arguments needs the signature's
    parameter order, which only the reviewed signature has.
    """
    from .ai_frames import outside_calls
    from .framework import framework_name
    typed = {m["routine"] for m in methods}
    named = {c["name"].upper() for s in sources for c in s.get("calls", [])
             if any(NAMED.match(a) for a in c.get("arguments", []))}
    calls = {c["name"].upper() for s in sources for c in s.get("calls", []) if not c.get("in_sql")}
    found, refused = [], []
    for name in outside_calls([s["source"] for s in sources], model):
        if name in typed or name.startswith(STANDARD) or (catalog and framework_name(name, catalog)):
            continue
        if name in named:
            refused.append(name + ": named arguments without a reviewed signature")
        else:
            found.append(name)
    return found, refused, [name for name in found if name in calls]


def entity_manager_hint(routine: str, signature: dict, params: list[dict]) -> str:
    """How the service calls the routine through its EntityManager (data access "service"): the routine keeps
    running in Oracle, with the call's own parameters (by position or by name)."""
    named = any(p.get("named") for p in params)
    names = []
    for index, param in enumerate(params):
        variable = java_name((param["name"] or "arg" + str(index + 1)).lower())
        while variable in names:
            variable += "_"
        names.append(variable)
    args = ", ".join((p["name"].upper() + " => " if named else "") + ":" + names[i] for i, p in enumerate(params))
    described = ", ".join(f":{names[i]} {p['mode']} {JAVA[p['type']]}" for i, p in enumerate(params))
    if signature["kind"] == "function":
        return (f"{routine}: SELECT {routine}({args}) FROM DUAL, getSingleResult() ({JAVA[signature['returns']]})"
                + (f"; parameters {described}" if params else ""))
    outs = [p for p in params if "OUT" in p["mode"]]
    if not outs:
        return f"{routine}: BEGIN {routine}({args}); END; with executeUpdate()" + (f"; parameters {described}" if params else "")
    return (f"{routine}: it has OUT parameters: StoredProcedureQuery q = entityManager.createStoredProcedureQuery("
            f"\"{routine}\"); q.registerStoredProcedureParameter(\"<NAME>\", <Type>.class, ParameterMode.IN / OUT / INOUT) "
            "for each parameter in order, q.setParameter(...), q.execute(), q.getOutputParameterValue(\"<NAME>\"); "
            "parameters " + ", ".join(f"{(p['name'] or '?').upper()} {p['mode']} {JAVA[p['type']]}" for p in params))


MARKER = "Forms migrator database routines"


def class_source(package: str, cls: str, methods: list[dict], tools_package: str) -> str:
    """The routine class with the given methods (a new file)."""
    head = ("package " + package + ";\n\n" if package else "")
    head += "".join(f"import {i};\n" for i in ("java.math.BigDecimal", "java.sql.Types", "java.time.LocalDateTime",
                                                "java.util.Objects", "org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate",
                                                "org.springframework.stereotype.Repository")
                    + ((tools_package + ".CommonMigrateTools.DbCalls",) if tools_package else ()))
    body = "\n".join(m["source"] for m in methods)
    return (head + f"""
/**
 * {MARKER}: the stored procedures and functions the Forms code calls, run in Oracle as written
 * (JDBC CallableStatement: OUT and IN OUT parameters, functions that write). The ServiceImpl calls them through its
 * @Autowired field; it has no JDBC itself.
 */
@Repository
public class {cls} {{
    private final NamedParameterJdbcTemplate jdbc;

    public {cls}(NamedParameterJdbcTemplate jdbc) {{
        this.jdbc = Objects.requireNonNull(jdbc);
    }}

{body}}}
""")
