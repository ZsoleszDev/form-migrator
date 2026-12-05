"""Names an AI-written method uses without declaring them, found before javac would ("cannot find symbol").

A small model reads its hints and the Forms code, and now and then writes a variable it never declared: a PL/SQL
local it translated (lek_sql -> lekSql), a value it moved into a private helper without passing it on (values,
user), a variable declared inside an if and read after it. javac finds that only in the developer's project, after
the proposal was accepted. Here every method of the answer is checked on its own:

- declared: its parameters, its local variables (in scope from the declaration to the end of their block), the
  parameters of its lambdas and catch clauses;
- known: the fields and methods of the service class, the names the class uses without declaring them anywhere
  (inherited from its base class or added by Lombok: log, log1x), static imports, and the fields the migrator adds
  (repositories, java-variables.json, the database routine class).

What is left is repaired in place when its value is unambiguous (a java-variables.json variable, a screen value of
the request) and sent back to the model otherwise, with the exact name and method.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from .java_scan import java_mask, scan_members

NAME = r"[A-Za-z_$][\w$]*"
# Any Java type of a declaration: a (qualified) class with generics, a primitive, var; arrays of each.
TYPE = (r"(?:(?:[a-z_][\w$]*\.)*[A-Z][\w$.]*(?:\s*<[^;(){}=]*?>)?|var|int|long|boolean|double|float|char|short|byte)"
        r"(?:\s*\[\s*\])*")
DECLARATION = re.compile(r"(?<![\w$.])(?:final\s+)?" + TYPE + r"\s+(" + NAME + r")\s*(?=[=;:,)])")
LAMBDA_ONE = re.compile(r"(?<![\w$.])(" + NAME + r")\s*->")
LAMBDA_MANY = re.compile(r"\(([^()]*)\)\s*->")
ANNOTATION_ARGUMENTS = re.compile(r"@[\w.]+\s*\([^()]*\)")
WORD = re.compile(r"(?<![\w$])" + NAME)
JAVA_WORDS = {
    "abstract", "assert", "boolean", "break", "byte", "case", "catch", "char", "class", "const", "continue", "default",
    "do", "double", "else", "enum", "extends", "final", "finally", "float", "for", "goto", "if", "implements", "import",
    "instanceof", "int", "interface", "long", "native", "new", "package", "private", "protected", "public", "return",
    "short", "static", "strictfp", "super", "switch", "synchronized", "this", "throw", "throws", "transient", "try",
    "void", "volatile", "while", "true", "false", "null", "var", "record", "yield", "sealed", "permits"}
PRIMITIVES = {"boolean", "byte", "char", "short", "int", "long", "float", "double", "void", "var"}
LOOPS = {"for", "while", "do"}


@dataclass
class Missing:
    method: str              # the method whose body uses the name
    name: str
    kind: str                # "variable" | "method"
    positions: list = field(default_factory=list)  # offsets of the uses in the method's text


def braces(mask: str) -> dict[int, int]:
    pairs, stack = {}, []
    for index, char in enumerate(mask):
        if char == "{":
            stack.append(index)
        elif char == "}" and stack:
            pairs[stack.pop()] = index
    return pairs


def block_end(pairs: dict, position: int, default: int) -> int:
    """The closing brace of the innermost block around a position."""
    inside = [(open_, close) for open_, close in pairs.items() if open_ < position < close]
    return max(inside)[1] if inside else default


def previous(mask: str, position: int) -> str:
    """The token right before a position: '.', '::', a word or another character ('' at the start)."""
    index = position - 1
    while index >= 0 and mask[index].isspace():
        index -= 1
    if index < 0:
        return ""
    if mask[index] == ":" and index > 0 and mask[index - 1] == ":":
        return "::"
    if mask[index] == ">" and index > 0 and mask[index - 1] == "-":
        return "->"
    if mask[index].isalnum() or mask[index] in "_$":
        start = index
        while start > 0 and (mask[start - 1].isalnum() or mask[start - 1] in "_$"):
            start -= 1
        return mask[start:index + 1]
    return mask[index]


def following(mask: str, position: int) -> str:
    index = position
    while index < len(mask) and mask[index].isspace():
        index += 1
    return mask[index:index + 2]


def is_type_word(word: str) -> bool:
    return bool(word) and (word in PRIMITIVES or word[0].isupper() or word in {">", "]"})


def uses(mask: str, start: int, end: int, skip: set[int]) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    """(variables read, methods called without a receiver) between start and end: lower-case names, not a member
    (after '.' or '::'), not a package path (java.util.List), not a keyword, not a declared name (skip: offsets)."""
    variables, calls = [], []
    for match in WORD.finditer(mask, start, end):
        name, at = match.group(), match.start()
        if at in skip or name in JAVA_WORDS or not (name[0].islower() or name[0] in "_$"):
            continue
        before = previous(mask, at)
        if before in {".", "::", "@"} or before in {"break", "continue"}:
            continue
        after = following(mask, match.end())
        if re.match(r"(?:\s*\.\s*[a-z_$][\w$]*)*\s*\.\s*[A-Z]", mask[match.end():match.end() + 200]) \
                and not re.match(r"\s*\.\s*[a-z_$][\w$]*\s*\(", mask[match.end():]):
            continue  # java.util.List, java.math.BigDecimal.ZERO: a package path, not a variable
        if after.startswith(":") and not after.startswith("::"):
            label = re.match(r"\s*:\s*(" + NAME + r")", mask[match.end():])
            if label and label.group(1) in LOOPS:
                continue  # outer: for (...)
        if after.startswith("("):
            if is_type_word(before):
                continue  # a method declared here (an anonymous class)
            calls.append((name, at))
        elif after.startswith("->"):
            continue  # a lambda parameter (declared)
        else:
            variables.append((name, at))
    return variables, calls


def parameters(header: str) -> list[str]:
    """The parameter names of a method header (its masked text up to the body)."""
    opening = header.find("(")
    if opening < 0:
        return []
    depth, part, parts = 0, "", []
    for char in header[opening + 1:]:
        if char in "(<":
            depth += 1
        elif char in ")>":
            if char == ")" and depth == 0:
                break
            depth -= 1
        if char == "," and depth == 0:
            parts.append(part)
            part = ""
            continue
        part += char
    parts.append(part)
    names = []
    for text in parts:
        found = re.findall(NAME, re.sub(r"@[\w.]+(?:\s*\([^()]*\))?", " ", text))
        if found and found[-1] not in JAVA_WORDS:
            names.append(found[-1])
    return names


def declarations(mask: str, start: int, end: int, pairs: dict) -> tuple[list[tuple[str, int, int]], set[int]]:
    """(name, from, to) of every local variable, lambda and catch parameter between start and end, and the offsets of
    the declared names (they are no use). A local is in scope to the end of its block; a lambda parameter (typed or
    not) to the end of the block around the lambda."""
    found, names = [], set()
    for match in DECLARATION.finditer(mask, start, end):
        found.append((match.group(1), match.start(1), block_end(pairs, match.start(1), end)))
        names.add(match.start(1))
    for match in LAMBDA_ONE.finditer(mask, start, end):
        found.append((match.group(1), match.start(1), block_end(pairs, match.start(1), end)))
        names.add(match.start(1))
    for match in LAMBDA_MANY.finditer(mask, start, end):
        offset = match.start(1)
        for part in re.finditer(r"[^,]+", match.group(1)):
            words = list(re.finditer(NAME, part.group()))
            if words:
                at = offset + part.start() + words[-1].start()
                found.append((words[-1].group(), at, block_end(pairs, at, end)))
                names.add(at)
    return found, names


@dataclass
class Known:
    variables: set = field(default_factory=set)
    methods: set = field(default_factory=set)
    anything: bool = False   # a static import with '*': any name may come from it


def class_names(service: str) -> Known:
    """What a method of the service may use without declaring it: the class's fields and methods, the names the
    class uses but declares nowhere (its base class's, Lombok's log), and static imports."""
    known = Known()
    for match in re.finditer(r"^\s*import\s+static\s+[\w.]+\.(\w+|\*)\s*;", service, re.M):
        if match.group(1) == "*":
            known.anything = True
        else:
            known.variables.add(match.group(1))
            known.methods.add(match.group(1))
    if not service.strip():
        return known
    mask = java_mask(service)
    members = scan_members(mask, mask)
    types = [m for m in members if m.kind == "type" and m.body]
    body = [m for t in types for m in scan_members(mask, mask, t.body[0] + 1, t.body[1])]
    known.variables |= {m.name for m in body if m.kind == "field" and m.name}
    known.methods |= {m.name for m in body if m.kind in {"method", "constructor"} and m.name}
    # Used but declared nowhere in the file: inherited (or generated by an annotation processor).
    pairs = braces(mask)
    found, skip = declarations(mask, 0, len(mask), pairs)
    declared = {name for name, _, _ in found}
    for member in body:
        if member.kind in {"method", "constructor"}:
            declared |= set(parameters(mask[member.start:member.body[0] if member.body else member.end]))
    variables, calls = uses(mask, 0, len(mask), skip)
    known.variables |= {name for name, _ in variables if name not in declared}
    known.methods |= {name for name, _ in calls if name not in known.methods}
    return known


def method_missing(text: str, known: Known, helpers: set[str]) -> list[Missing]:
    """The names one method (its full text) uses that nothing declares in reach."""
    if known.anything:
        return []
    mask = ANNOTATION_ARGUMENTS.sub(lambda m: " " * len(m.group()), java_mask(text))
    opening = mask.find("{")
    if opening < 0:
        return []
    header = mask[:opening]
    name = re.search(r"(" + NAME + r")\s*\(", header)
    method = name.group(1) if name else ""
    pairs = braces(mask)
    params = set(parameters(header))
    found, skip = declarations(mask, opening, len(mask), pairs)
    variables, calls = uses(mask, opening, len(mask), skip)
    result: dict[tuple[str, str], Missing] = {}
    for variable, at in variables:
        if variable in params or variable in known.variables:
            continue
        if any(declared == variable and start < at <= stop for declared, start, stop in found):
            continue
        result.setdefault((variable, "variable"), Missing(method, variable, "variable")).positions.append(at)
    for call, at in calls:
        if call in known.methods or call in helpers or call == method:
            continue
        result.setdefault((call, "method"), Missing(method, call, "method")).positions.append(at)
    return list(result.values())


def known_for(ctx) -> Known:
    """The class's names (class_names) and the fields the migrator itself adds to the service."""
    known = class_names(getattr(ctx, "service", "") or "")
    known.variables |= {r.variable for r in getattr(ctx, "repositories", None) or []}
    known.variables |= {e["autowired"] for e in (getattr(ctx, "variables", None) or {}).values() if e.get("autowired")}
    # the frame's own: Lombok's log, the service's EntityManager (service mode) or JDBC template (jdbc mode)
    known.variables |= {"log", "entityManager", "jdbc"}
    known.methods |= {"log1x"}  # the frame's wrapper (the company's base class)
    known.methods |= set(getattr(ctx, "routines", None) or ())  # a bare routine call is repaired on apply (add_routines)
    module = getattr(ctx, "module_class", "") or ""
    if module and getattr(ctx, "routines", None):
        known.variables.add(module[:1].lower() + module[1:] + "DbRoutines")  # db_routines.holder
    return known


def wrap(body: str, ctx) -> tuple[str, str, str]:
    """(head, body, tail): the statements of the selected method (the log1x lambda's, or a hook's) as a method of its
    own, with the method's parameters - what javac would see of their names."""
    params = getattr(ctx, "parameters", None) or {}
    head = "void " + (getattr(ctx, "method", "") or "method") + "(" + ", ".join(t + " " + n for n, t in params.items()) + ") {\n"
    return head, body, "\n}"


# --- repair -------------------------------------------------------------------------------------------------------

def screen_value(name: str, ctx, mask: str) -> tuple[str, str] | None:
    """(type, expression) of the screen value a variable's name stands for: the request's BLOCK.ITEM whose item (or
    block and item) is that name, when exactly one is."""
    if "request" not in (getattr(ctx, "parameters", None) or {}):
        return None
    from .sql_binding import camel
    items = getattr(ctx, "screen_items", None) or {}
    matches = [key for key in items if camel(key[1]) == name] or [key for key in items if camel(key[0] + "_" + key[1]) == name]
    if len(matches) != 1:
        return None
    block, item = matches[0]
    kind = items[matches[0]]
    reader, java = {"number": ("number", "BigDecimal"), "datetime": ("datetime", "LocalDateTime")}.get(kind, ("text", "String"))
    beans = bool(getattr(ctx, "beans", False))
    blocks = re.search(r"(?<![\w$.])(?:final\s+)?(?:var|Map\s*<[^;=]*>)\s+(" + NAME + r")\s*=\s*request\s*\.\s*"
                       r"(?:getBlocks|blocks)\s*\(\s*\)[^;]*;", mask)
    source = blocks.group(1) if blocks else "request." + ("getBlocks()" if beans else "blocks()")
    return java, f'PlsqlValues.{reader}({source}, "{block}", "{item}")'


def read_by_task(expression: str, ctx) -> bool:
    """The BLOCK.ITEM of a PlsqlValues expression is named in the service's Forms code or hints (a value the task's
    code reads), when the service is known."""
    service = getattr(ctx, "service", "") or ""
    found = re.search(r'"([^"]+)", "([^"]+)"\)$', expression)
    return not service or not found or re.search(r"(?i)(?<![\w$#])" + re.escape(found.group(1) + "." + found.group(2))
                                                 + r"(?![\w$#])", service) is not None


def insertion(mask: str, pairs: dict, positions: list[int]) -> int | None:
    """Where a declaration for these uses goes: before the statement of the first use, in the innermost block that
    holds every use (a declaration inside an if would not reach a use after it)."""
    def blocks_around(at):
        return sorted(((o, c) for o, c in pairs.items() if o < at < c), reverse=True)  # innermost first
    common = None
    first_chain = blocks_around(positions[0])
    for open_, close in first_chain:
        if all(open_ < at < close for at in positions):
            common = (open_, close)
            break
    if common is None:
        return None
    first = min(positions)
    # climb from the first use to the statement directly inside the common block
    at = first
    while True:
        inner = [(o, c) for o, c in pairs.items() if common[0] < o < at < c]
        if not inner:
            break
        at = min(inner)[0]
    # the start of that statement: after the previous ';', '{' or '}' at the common block's level
    index = at - 1
    depth = 0
    while index > common[0]:
        char = mask[index]
        if char in ")]":
            depth += 1
        elif char in "([":
            if depth:
                depth -= 1  # a use inside a call's arguments: the statement starts further back
        elif depth == 0 and char in ";{}":
            break
        index -= 1
    index += 1
    while index < at and mask[index].isspace():
        index += 1
    return index


def declare(text: str, missing: Missing, java_type: str, value: str) -> str | None:
    """The method with `Type name = value;` before the first use's statement (same indentation), or None."""
    mask = java_mask(text)
    pairs = braces(mask)
    at = insertion(mask, pairs, missing.positions)
    if at is None:
        return None
    line_start = text.rfind("\n", 0, at) + 1
    indent = re.match(r"[ \t]*", text[line_start:]).group()
    return text[:at] + f"{java_type} {missing.name} = {value};\n" + indent + text[at:]


def repair(body: str, ctx, notes: list, helpers: set[str]) -> str:
    """The selected method's statements with the undeclared variables declared whose value is unambiguous: a
    java-variables.json variable (its value), a screen value of the request (PlsqlValues of that BLOCK.ITEM, one the
    task's Forms code reads). Everything else stays for problems() - the model is asked."""
    if not getattr(ctx, "parameters", None):
        return body  # no signature known: no judgement
    head, _, tail = wrap(body, ctx)
    text = head + body + tail
    known = known_for(ctx)
    declared = []
    for _ in range(20):
        found = [m for m in method_missing(text, known, helpers) if m.kind == "variable"]
        changed = False
        for missing in found:
            entry = (getattr(ctx, "variables", None) or {}).get(missing.name)
            if entry and entry.get("value"):
                java_type, value = "var", entry["value"]
            else:
                screen = screen_value(missing.name, ctx, java_mask(text))
                if not screen or not read_by_task(screen[1], ctx):
                    continue
                java_type, value = screen
            new = declare(text, missing, java_type, value)
            if new is not None:
                text, changed = new, True
                declared.append(missing.name + " = " + value)
                break
        if not changed:
            break
    if declared:
        notes.append("Helyben deklarálva a használt, de létre nem hozott változó: " + "; ".join(declared) + ".")
    return text[len(head):len(text) - len(tail)]


def problems(body: str, helper_methods: list[str], ctx) -> list[tuple[str, str]]:
    """(Hungarian, English) for every name a method uses that nothing declares: javac would stop on it. body: the
    selected method's statements (judged with its parameters, when they are known); helper_methods: whole methods."""
    known = known_for(ctx)
    methods = list(helper_methods)
    if getattr(ctx, "parameters", None):
        methods.insert(0, "".join(wrap(body, ctx)))
    helpers = {getattr(ctx, "method", "")}
    for text in methods:
        header = java_mask(text).split("{", 1)[0]
        name = re.search(r"(" + NAME + r")\s*\(", header)
        if name:
            helpers.add(name.group(1))
    found = []
    for text in methods:
        for missing in method_missing(text, known, helpers):
            where = f"a(z) {missing.method} metódusban" if missing.method else "a metódusban"
            if missing.kind == "variable":
                found.append((f"Létre nem hozott változót használ {where}: {missing.name} (nem fordulna le).",
                              f"`{missing.name}` is used in {missing.method or 'the method'}(...) but never declared there: "
                              "declare it before its first use, in a block that also holds its later uses; a private "
                              "helper method gets the values it needs as parameters."))
            else:
                found.append((f"Meg nem írt metódust hív {where}: {missing.name}(...) (nem fordulna le).",
                              f"`{missing.name}(...)` is called in {missing.method or 'the method'}(...) but no such "
                              "method exists: write it as a private helper method, or write its code in place."))
    return found
