"""Database schema and access detection.

Reads SQL files (CREATE TABLE / ALTER TABLE) to learn each service's tables, finds SQL
string literals in Python code (with ``ast``) to learn which service queries which table
and columns, and diffs the schema between two snapshots. Nothing is executed: SQL is
read as text with small regular expressions.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .contracts import ChangeCollector, ContractChange, _similar
from .facts import Dependency, Evidence
from .scanner import RepoScan

DB_BREAKING = {"renamed_db_column", "removed_db_column", "changed_db_column_type", "removed_db_table"}
DB_KINDS = DB_BREAKING | {"added_db_column", "added_db_table"}

_IDENT = r'"?([A-Za-z_][A-Za-z0-9_]*)"?'
_CREATE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:\w+\.)?" + _IDENT + r"\s*\(", re.I)
_ALTER = re.compile(r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?(?:\w+\.)?" + _IDENT + r"\s+(.*?);", re.I | re.S)
_DROP_TABLE = re.compile(r"DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:\w+\.)?" + _IDENT, re.I)
_CONSTRAINT_WORDS = ("primary", "constraint", "unique", "foreign", "check", "exclude", "key", "index")
_SQL_START = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH)\b", re.I)


@dataclass
class Column:
    name: str
    type: str
    line: int
    file: str


@dataclass
class Table:
    name: str
    owner: Optional[str]
    file: str
    line: int
    columns: dict[str, Column] = field(default_factory=dict)


@dataclass
class SqlUse:
    service: str
    table: str
    columns: list[str]  # "*" means every column
    op: str
    file: str
    line: int
    snippet: str


@dataclass
class DbFacts:
    tables: dict[str, Table] = field(default_factory=dict)
    uses: list[SqlUse] = field(default_factory=list)
    renames: list[tuple[str, str, str, str, int]] = field(default_factory=list)  # table, old, new, file, line
    declared: list[tuple[str, str, list[str], str]] = field(default_factory=list)  # service, table, columns, manifest


def _line_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _strip_comments(text: str) -> str:
    # Keep line numbers: blank out comments instead of deleting newlines.
    text = re.sub(r"--[^\n]*", lambda m: " " * len(m.group(0)), text)
    return re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)


def _split_top(body: str) -> list[tuple[str, int]]:
    """Split a column list on top-level commas; returns (part, offset)."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(body):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append((body[start:i], start))
            start = i + 1
    parts.append((body[start:], start))
    return parts


def _apply_sql(text: str, file: str, owner: Optional[str], facts: DbFacts) -> None:
    clean = _strip_comments(text)
    for m in _CREATE.finditer(clean):
        name = m.group(1).lower()
        depth, i = 1, m.end()
        while i < len(clean) and depth:
            depth += {"(": 1, ")": -1}.get(clean[i], 0)
            i += 1
        body_start = m.end()
        body = clean[body_start:i - 1]
        table = Table(name=name, owner=owner, file=file, line=_line_at(clean, m.start()))
        for part, off in _split_top(body):
            words = part.strip().split()
            if not words or words[0].lower().strip('"') in _CONSTRAINT_WORDS:
                continue
            col = words[0].strip('"').lower()
            ctype = words[1].lower() if len(words) > 1 else ""
            lead = len(part) - len(part.lstrip())
            table.columns[col] = Column(col, ctype, _line_at(clean, body_start + off + lead), file)
        facts.tables[name] = table
    for m in _ALTER.finditer(clean):
        name, action = m.group(1).lower(), m.group(2)
        table = facts.tables.get(name)
        line = _line_at(clean, m.start())
        for act in _split_top(action):
            a = act[0].strip()
            r = re.match(r"RENAME\s+(?:COLUMN\s+)?" + _IDENT + r"\s+TO\s+" + _IDENT, a, re.I)
            if r:
                old, new = r.group(1).lower(), r.group(2).lower()
                facts.renames.append((name, old, new, file, line))
                if table and old in table.columns:
                    c = table.columns.pop(old)
                    table.columns[new] = Column(new, c.type, line, file)
                continue
            r = re.match(r"ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?" + _IDENT + r"\s+(\S+)", a, re.I)
            if r and table is not None and r.group(1).lower() not in _CONSTRAINT_WORDS:
                table.columns[r.group(1).lower()] = Column(r.group(1).lower(), r.group(2).lower(), line, file)
                continue
            r = re.match(r"DROP\s+(?:COLUMN\s+)?(?:IF\s+EXISTS\s+)?" + _IDENT, a, re.I)
            if r and table is not None:
                table.columns.pop(r.group(1).lower(), None)
                continue
            r = re.match(r"ALTER\s+(?:COLUMN\s+)?" + _IDENT + r"\s+(?:SET\s+DATA\s+)?TYPE\s+(\S+)", a, re.I)
            if r and table is not None and r.group(1).lower() in table.columns:
                table.columns[r.group(1).lower()].type = r.group(2).lower()
    for m in _DROP_TABLE.finditer(clean):
        facts.tables.pop(m.group(1).lower(), None)


def _columns_of(sql: str) -> list[tuple[str, list[str], str]]:
    """(table, columns, op) for each statement found in one SQL string."""
    out: list[tuple[str, list[str], str]] = []
    flat = " ".join(sql.split())
    low = flat.lower()
    where_cols: list[str] = []
    if " where " in low:
        tail = flat[low.index(" where ") + 7:]
        where_cols = [w.lower() for w in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:=|<>|!=|<=|>=|<|>|\s+IN\b|\s+LIKE\b|\s+IS\b)", tail, re.I)
                      if w.lower() not in ("and", "or", "not")]
    for m in re.finditer(r"SELECT\s+(.*?)\s+FROM\s+(?:\w+\.)?" + _IDENT, flat, re.I):
        cols = []
        for part in m.group(1).split(","):
            p = part.strip()
            if p == "*" or p.endswith(".*"):
                cols.append("*")
                continue
            p = re.split(r"\s+AS\s+|\s+", p, flags=re.I)[0]
            p = p.split(".")[-1].strip('"')
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", p):
                cols.append(p.lower())
        out.append((m.group(2).lower(), cols + [c for c in where_cols if c not in cols], "select"))
    for m in re.finditer(r"INSERT\s+INTO\s+(?:\w+\.)?" + _IDENT + r"\s*\(([^)]*)\)", flat, re.I):
        out.append((m.group(1).lower(), [c.strip().strip('"').lower() for c in m.group(2).split(",") if c.strip()], "insert"))
    for m in re.finditer(r"UPDATE\s+(?:\w+\.)?" + _IDENT + r"\s+SET\s+(.*?)(?:\s+WHERE\s+|$)", flat, re.I):
        cols = [a.split("=")[0].strip().strip('"').lower() for a in m.group(2).split(",") if "=" in a]
        out.append((m.group(1).lower(), cols + [c for c in where_cols if c not in cols], "update"))
    for m in re.finditer(r"DELETE\s+FROM\s+(?:\w+\.)?" + _IDENT, flat, re.I):
        out.append((m.group(1).lower(), where_cols, "delete"))
    return out


def _sql_strings(source: str) -> list[tuple[str, int]]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and _SQL_START.match(node.value):
            found.append((node.value, node.lineno))
    return found


def scan_database(scan: RepoScan) -> DbFacts:
    facts = DbFacts()
    owners: dict[str, str] = {}
    for key, svc in scan.services.items():
        for t in svc.db_owns:
            owners[t.lower()] = key
    for rel in sorted(scan.sql_files):
        _apply_sql(scan.read(rel), rel, scan.service_of(rel), facts)
    for name, t in facts.tables.items():
        if name in owners:
            t.owner = owners[name]
    for key, svc in scan.services.items():
        for rel in svc.python_files:
            text = scan.read(rel)
            if "select" not in text.lower() and "insert" not in text.lower() and "update" not in text.lower() and "delete" not in text.lower():
                continue
            lines = text.splitlines()
            for sql, lineno in _sql_strings(text):
                for table, cols, op in _columns_of(sql):
                    snippet = lines[lineno - 1].strip() if 0 < lineno <= len(lines) else sql[:160]
                    facts.uses.append(SqlUse(key, table, cols, op, rel, lineno, snippet[:200]))
        for d in svc.db_reads:
            facts.declared.append((key, d["table"].lower(), [c.lower() for c in d.get("columns") or []], svc.manifest_file or ""))
    return facts


def table_owner(facts: DbFacts, table: str, scan: RepoScan) -> Optional[str]:
    t = facts.tables.get(table)
    if t and t.owner:
        return t.owner
    for key, svc in scan.services.items():
        if table in [x.lower() for x in svc.db_owns]:
            return key
    return None


def database_dependencies(scan: RepoScan, facts: DbFacts) -> list[Dependency]:
    """Edges from a table's owner (provider) to every other service that reads or writes it."""
    deps: dict[tuple[str, str], Dependency] = {}

    def add(consumer: str, provider: str, table: str, confidence: str, desc: str, ev: Evidence) -> None:
        if consumer == provider or provider not in scan.services or consumer not in scan.services:
            return
        k = (consumer, table)
        if k not in deps:
            deps[k] = Dependency(consumer, provider, "database", confidence, 0.95 if confidence == "confirmed" else 0.7, desc, [], f"table {table}")
        elif confidence == "confirmed" and deps[k].confidence != "confirmed":
            deps[k].confidence, deps[k].score, deps[k].description = "confirmed", 0.95, desc
        if not any(e.file == ev.file and e.line == ev.line for e in deps[k].evidence):
            deps[k].evidence.append(ev)

    for u in facts.uses:
        owner = table_owner(facts, u.table, scan)
        if owner:
            cols = "every column (SELECT *)" if "*" in u.columns else ", ".join(u.columns) or "the table"
            add(u.service, owner, u.table, "confirmed",
                f"{scan.services[u.service].name} queries table {u.table} ({cols}), which {scan.services[owner].name} owns.",
                Evidence(u.file, u.line, u.snippet, "sql"))
    for service, table, cols, manifest in facts.declared:
        owner = table_owner(facts, table, scan)
        if owner:
            add(service, owner, table, "declared",
                f"{scan.services[service].name} declares read access to table {table}"
                + (f" (columns {', '.join(cols)})" if cols else "") + f", owned by {scan.services[owner].name}.",
                Evidence(manifest, None, f"database.reads: {table}", "manifest"))
    return list(deps.values())


def diff_database(base: DbFacts, head: DbFacts, col: ChangeCollector, base_scan: RepoScan, head_scan: RepoScan) -> None:
    hints = {(t, old): (new, f, ln) for t, old, new, f, ln in head.renames}
    for name in sorted(set(base.tables) | set(head.tables)):
        b, h = base.tables.get(name), head.tables.get(name)
        owner = (h.owner if h else None) or (b.owner if b else None) or table_owner(head, name, head_scan) or table_owner(base, name, base_scan) or "unknown"
        if b and not h:
            col.add(kind="removed_db_table", service=owner, channel=("db", name), element=f"table {name}", field=None, previous=name, new=None,
                    confidence="high", description=f"Table {name} was removed.",
                    evidence=[Evidence(b.file, b.line, f"CREATE TABLE {name}", "sql", "before")])
            continue
        if h and not b:
            col.add(kind="added_db_table", service=owner, channel=("db", name), element=f"table {name}", field=None, previous=None, new=name,
                    confidence="high", description=f"Table {name} was added.", evidence=[Evidence(h.file, h.line, f"CREATE TABLE {name}", "sql", "after")])
            continue
        assert b and h
        removed = {c: b.columns[c] for c in b.columns if c not in h.columns}
        added = {c: h.columns[c] for c in h.columns if c not in b.columns}
        pairs: list[tuple[str, str, str, Optional[tuple]]] = []
        for old in list(removed):
            hint = hints.get((name, old))
            if hint and hint[0] in added:
                pairs.append((old, hint[0], "high", hint))
                removed.pop(old)
                added.pop(hint[0])
        for old in list(removed):
            cands = [n for n in added if added[n].type == removed[old].type and _similar(old, n)]
            if len(cands) == 1:
                pairs.append((old, cands[0], "medium", None))
                removed.pop(old)
                added.pop(cands[0])
        for old, new, conf, hint in pairs:
            ev = [Evidence(b.columns[old].file, b.columns[old].line, f"{old} {b.columns[old].type}", "sql", "before")]
            if hint:
                ev.append(Evidence(hint[1], hint[2], f"ALTER TABLE {name} RENAME COLUMN {old} TO {new};", "sql", "after"))
            col.add(kind="renamed_db_column", service=owner, channel=("db", name), element=f"{name}.{old}", field=old, previous=old, new=new,
                    confidence=conf, description=f"Column {name}.{old} was renamed to {new}." + ("" if hint else " (inferred from a removed and an added column of the same type)"),
                    evidence=ev)
        for old, c in removed.items():
            col.add(kind="removed_db_column", service=owner, channel=("db", name), element=f"{name}.{old}", field=old, previous=old, new=None,
                    confidence="high", description=f"Column {name}.{old} was removed.", evidence=[Evidence(c.file, c.line, f"{old} {c.type}", "sql", "before")])
        for new, c in added.items():
            col.add(kind="added_db_column", service=owner, channel=("db", name), element=f"{name}.{new}", field=new, previous=None, new=new,
                    confidence="high", description=f"Column {name}.{new} ({c.type}) was added.", evidence=[Evidence(c.file, c.line, f"{new} {c.type}", "sql", "after")])
        for cname in sorted(set(b.columns) & set(h.columns)):
            if b.columns[cname].type != h.columns[cname].type:
                col.add(kind="changed_db_column_type", service=owner, channel=("db", name), element=f"{name}.{cname}", field=cname,
                        previous=b.columns[cname].type, new=h.columns[cname].type, confidence="high",
                        description=f"Column {name}.{cname} changed type from {b.columns[cname].type} to {h.columns[cname].type}.",
                        evidence=[Evidence(h.columns[cname].file, h.columns[cname].line, f"{cname} {h.columns[cname].type}", "sql", "after")])


def trace_db_change(c: ContractChange, facts: DbFacts, impacts: dict, bucket: dict[str, list[str]],
                    name: Callable[[str], str], record_path: Callable[..., None]) -> None:
    """DIRECT when a consumer's SQL names the changed column, POTENTIAL when it uses SELECT * or only declares access."""
    table = c.channel[1]
    provider = c.service
    col = c.field
    hit: set[str] = set()
    star: dict[str, SqlUse] = {}
    other: dict[str, set[str]] = {}
    for u in facts.uses:
        if u.table != table or u.service == provider or u.service not in impacts:
            continue
        if c.kind == "removed_db_table" or (col and col in u.columns):
            ev = Evidence(u.file, u.line, u.snippet, "sql")
            what = f"column '{col}'" if col else f"table {table}"
            verb = {"renamed_db_column": f"renames it to '{c.new}'", "removed_db_column": "removes it",
                    "changed_db_column_type": f"changes its type from {c.previous} to {c.new}", "removed_db_table": "removes the table"}.get(c.kind, c.description)
            explanation = (f"{name(u.service)} queries {what} of table {table} ({u.file}:{u.line}). The migration {verb}. "
                           f"Unless {name(u.service)} is updated or the old column is kept, the query may fail.")
            impacts[u.service].bump("direct", "confirmed")
            if not any(r["explanation"] == explanation for r in impacts[u.service].reasons):
                impacts[u.service].reasons.append({"change_id": c.id, "type": "direct", "confidence": "confirmed", "explanation": explanation,
                                                   "evidence": [ev.to_dict()], "path": [provider, u.service]})
            if u.service not in bucket["direct"]:
                bucket["direct"].append(u.service)
            hit.add(u.service)
            record_path([provider, u.service], c, "direct", [{"from": provider, "to": u.service, "field": col, "evidence": [ev.to_dict()]}])
        elif "*" in u.columns:
            star.setdefault(u.service, u)
        else:
            other.setdefault(u.service, set()).update(u.columns)
    for svc, u in star.items():
        if svc in hit:
            continue
        impacts[svc].bump("potential", "uncertain")
        impacts[svc].reasons.append({"change_id": c.id, "type": "possible", "confidence": "uncertain",
                                     "explanation": (f"{name(svc)} reads every column of {table} with SELECT * ({u.file}:{u.line}), so DependenX cannot "
                                                     f"tell whether it uses '{col}'. It may be affected; review how it reads the row."),
                                     "evidence": [Evidence(u.file, u.line, u.snippet, "sql").to_dict()], "path": [provider, svc]})
        if svc not in bucket["potential"]:
            bucket["potential"].append(svc)
        hit.add(svc)
    for svc, cols in other.items():
        if svc in hit:
            continue
        note = f"Queries table {table} but only columns {', '.join(sorted(cols))}; it does not use '{col}'."
        if note not in impacts[svc].notes:
            impacts[svc].notes.append(note)
        bucket["checked"].append(svc)
    for svc, t, cols, manifest in facts.declared:
        if t != table or svc in hit or svc in other or svc == provider or svc not in impacts:
            continue
        if cols and col and col not in cols:
            continue
        impacts[svc].bump("potential", "uncertain")
        impacts[svc].reasons.append({"change_id": c.id, "type": "possible", "confidence": "uncertain",
                                     "explanation": (f"{name(svc)} declares read access to table {table}" + (f" including '{col}'" if col and cols else "")
                                                     + " in its manifest, but no query was found in its code. Review it manually."),
                                     "evidence": [Evidence(manifest, None, f"database.reads: {table}", "manifest").to_dict()], "path": [provider, svc]})
        if svc not in bucket["potential"]:
            bucket["potential"].append(svc)


def schema_summary(facts: DbFacts) -> list[dict[str, Any]]:
    return [{"table": t.name, "owner": t.owner, "file": t.file, "line": t.line,
             "columns": [{"name": c.name, "type": c.type, "line": c.line} for c in t.columns.values()]} for t in facts.tables.values()]
