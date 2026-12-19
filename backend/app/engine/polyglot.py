"""Language-independent dependency detection, read as text.

Works for any language (Go, Java, Kotlin, C#, JavaScript/TypeScript, Ruby, PHP, Rust, Elixir,
C/C++, Scala, Swift ...) and for service config files (application.yml, nginx .conf, .properties,
.env). Nothing is compiled or run. Three kinds of evidence:

* a URL whose host is another service: ``http://catalogue:8080/product/``, ``lb://customers-service``,
  ``grpc://cart:7070``, a proxy_pass in an nginx config;
* an environment variable that names another service: ``CART_HOST``, ``CATALOGUE_URL``,
  ``PRODUCT_CATALOG_ADDR`` read with ``process.env``, ``os.getenv``, ``System.getenv``, ``ENV[...]``,
  ``getenv()``, ``env::var`` or ``${...}`` in a config file;
* a declared client such as Spring's ``@FeignClient(name = "vets-service")``.

Each edge carries the file and line. Field and path uses for HTTP contract changes are found with
the same accessor patterns that :mod:`grpc` uses (``"field"``, ``.field``, ``getField()``).
"""
from __future__ import annotations

import re
from typing import Optional

from .facts import Dependency, Evidence
from .scanner import RepoScan

_URL = re.compile(r"\b(?:https?|grpc|lb|ws|wss|amqp|redis|mongodb|nats|kafka)://([A-Za-z0-9_.-]+)(?::(\d+))?(/[^\s\"'`)<>{}]*)?")
_ENV = re.compile(r"\b([A-Z][A-Z0-9_]*?_(?:HOST|HOSTNAME|URL|URI|ADDR|ADDRESS|ENDPOINT|SERVICE_ADDR|SERVICE_HOST|SERVICE_URL|BASE_URL|API_URL))\b")
_FEIGN = re.compile(r"@FeignClient\s*\(\s*(?:name|value)?\s*=?\s*\"([^\"]+)\"")
_SKIP_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "example.com", "www", "schemas", "json-schema.org"}
_COMMENT = re.compile(r"^\s*(//|#|\*|/\*|--|;|<!--)")
MAX_TEXT_FILES = 4000


def _files(scan: RepoScan, key: str) -> list[str]:
    svc = scan.services[key]
    return svc.source_files + svc.python_files + [f for f in scan.config_files if scan.service_of(f) == key]


def _resolve_host(scan: RepoScan, host: str) -> Optional[str]:
    h = host.lower()
    if h in _SKIP_HOSTS or h.startswith(("www.", "api.")) or h.endswith((".com", ".org", ".io", ".net", ".dev", ".googleapis.com")):
        return None
    return scan.resolve_service_ref(h.split(".")[0])


def text_dependencies(scan: RepoScan) -> tuple[list[Dependency], list[str]]:
    """Dependencies found by reading every service's code and config files as text, plus notes."""
    deps: dict[tuple[str, str, str], Dependency] = {}
    notes: list[str] = []
    read = 0

    def add(consumer: str, provider: str, dtype: str, conf: str, desc: str, ev: Evidence, channel: str) -> None:
        if consumer == provider or provider not in scan.services or consumer not in scan.services:
            return
        k = (consumer, provider, dtype)
        if k not in deps:
            deps[k] = Dependency(consumer, provider, dtype, conf, 0.9 if conf == "confirmed" else 0.6, desc, [], channel)
        if not any(e.file == ev.file and e.line == ev.line for e in deps[k].evidence) and len(deps[k].evidence) < 6:
            deps[k].evidence.append(ev)

    for key in scan.services:
        name = scan.services[key].name
        for rel in _files(scan, key):
            if read >= MAX_TEXT_FILES:
                break
            text = scan.read(rel)
            if not text or "\x00" in text[:2000]:
                continue
            read += 1
            for i, line in enumerate(text.splitlines(), 1):
                if len(line) > 2000 or _COMMENT.match(line):
                    continue
                snippet = line.strip()[:200]
                for m in _URL.finditer(line):
                    prov = _resolve_host(scan, m.group(1))
                    if prov and prov != key:
                        path = m.group(3) or ""
                        add(key, prov, "http", "confirmed",
                            f"{name} calls {scan.services[prov].name} at {m.group(0)[:80]}.", Evidence(rel, i, snippet, "code" if rel not in scan.config_files else "config"),
                            f"HTTP {path.split('?')[0] or '/'}")
                for m in _ENV.finditer(line):
                    prov = scan.resolve_service_ref(m.group(1))
                    if prov and prov != key:
                        add(key, prov, "config", "inferred", f"{name} reads the address of {scan.services[prov].name} from {m.group(1)}.",
                            Evidence(rel, i, snippet, "config" if rel in scan.config_files else "code"), f"env {m.group(1)}")
                for m in _FEIGN.finditer(line):
                    prov = scan.resolve_service_ref(m.group(1))
                    if prov and prov != key:
                        add(key, prov, "http", "confirmed", f"{name} declares a Feign client for {scan.services[prov].name}.",
                            Evidence(rel, i, snippet, "code"), f"Feign {m.group(1)}")
    if read >= MAX_TEXT_FILES:
        notes.append(f"Only the first {MAX_TEXT_FILES} code and config files were searched for service addresses.")
    return list(deps.values()), notes


def compose_links(scan: RepoScan) -> list[Dependency]:
    """depends_on / links between compose services."""
    import yaml

    out: dict[tuple[str, str], Dependency] = {}
    for rel in scan.compose_files:
        text = scan.read(rel)
        try:
            data = yaml.safe_load(text) or {}
        except yaml.YAMLError:
            continue
        lines = text.splitlines()
        for name, body in ((data.get("services") or {}).items() if isinstance(data, dict) else []):
            if not isinstance(body, dict):
                continue
            cons = scan.resolve_service_ref(str(name))
            dep = body.get("depends_on") or []
            targets = list(dep.keys()) if isinstance(dep, dict) else list(dep)
            targets += [str(x).split(":")[0] for x in (body.get("links") or [])]
            for t in targets:
                prov = scan.resolve_service_ref(str(t))
                if cons and prov and cons != prov and (cons, prov) not in out:
                    ln = next((i + 1 for i, l in enumerate(lines) if re.search(rf"^\s*-?\s*{re.escape(str(t))}\s*:?\s*$", l)), None)
                    out[(cons, prov)] = Dependency(cons, prov, "declared", "declared", 0.7,
                                                   f"{scan.services[cons].name} is started after {scan.services[prov].name} (depends_on in {rel}).",
                                                   [Evidence(rel, ln, f"depends_on: {t}", "config")], "compose depends_on")
    return list(out.values())


def field_patterns(field: str) -> list[re.Pattern]:
    """Ways code in any language reads a JSON or message field called ``field``."""
    parts = [p for p in re.split(r"[_\-]", field) if p]
    pascal = "".join(p[:1].upper() + p[1:] for p in parts) or field
    camel = pascal[:1].lower() + pascal[1:]
    e = re.escape(field)
    pats = [rf"[\"'`]{e}[\"'`]", rf"\[\s*:{e}\s*\]", rf"\bget{pascal}\s*\(", rf"\bGet{pascal}\s*\("]
    if len(field) > 3:
        pats += [rf"\.{e}\b", rf"->{e}\b", rf"\.{camel}\b", rf"\.{pascal}\b", rf"[\"'`]{camel}[\"'`]", rf":{e}\b"]
    return [re.compile(p) for p in dict.fromkeys(pats)]


def search(scan: RepoScan, key: str, pats: list[re.Pattern], only_non_python: bool = True, limit: int = 4) -> list[Evidence]:
    svc = scan.services.get(key)
    if not svc:
        return []
    out: list[Evidence] = []
    files = svc.source_files if only_non_python else svc.source_files + svc.python_files
    for rel in files:
        text = scan.read(rel)
        if not text:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if len(line) > 2000 or _COMMENT.match(line):
                continue
            if any(p.search(line) for p in pats):
                out.append(Evidence(rel, i, line.strip()[:200], "code"))
                if len(out) >= limit:
                    return out
    return out


# ---------------------------------------------------------------- change detection in any language

CODE_BREAKING = {"renamed_code_field", "removed_code_field", "removed_route"}
CODE_KINDS = CODE_BREAKING
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ROUTE = re.compile(r"(?i)(?:get|post|put|patch|delete|route|mapping|handle|handlefunc|path|endpoint|api)\w*\s*[\(\[:,=\s]\s*[\"'`](/[A-Za-z0-9_{}:.\-/]*)[\"'`]")
_NOISE = {"public", "private", "protected", "static", "final", "const", "let", "var", "val", "def", "func", "fn", "return", "string",
          "String", "int", "Integer", "long", "Long", "bool", "boolean", "Boolean", "float", "double", "true", "false", "null", "nil",
          "None", "self", "this", "new", "import", "from", "export", "default", "async", "await", "type", "class", "struct", "json",
          "omitempty", "pub", "mut", "readonly", "get", "set", "value", "require", "include", "use", "the", "and", "for", "if", "else"}


_DEFS = [
    re.compile(r"""json:\"([A-Za-z_][\w-]*)"""),                                        # Go struct tag
    re.compile(r"""@(?:JsonProperty|SerializedName|JsonAlias|Json)\(\s*(?:value\s*=\s*)?\"([\w-]+)\""""),  # Java/Kotlin
    re.compile(r"""\[JsonProperty(?:Name)?\(\s*\"([\w-]+)\""""),                       # C#
    re.compile(r"""serde\(\s*rename\s*=\s*\"([\w-]+)\""""),                           # Rust
    re.compile(r"""^\s*(?:pub\s+)?(?:(?:public|private|protected|internal|readonly|final|static|override|lateinit|open)\s+)*(?:val|var|let|const)\s+([A-Za-z_]\w*)\s*[:=]"""),  # Kotlin/Swift/Scala/TS
    re.compile(r"""^\s*(?:(?:public|private|protected|internal|readonly|final|static|virtual|required)\s+)+[\w<>\[\],.?]+\s+([A-Za-z_]\w*)\s*(?:;|=|\{\s*get)"""),  # Java/C#
    re.compile(r"""^\s*pub\s+([a-z_]\w*)\s*:\s*[\w<>:\[\]&']+\s*,?\s*$"""),          # Rust struct
    re.compile(r"""^\s*([A-Z]\w*)\s+[\*\[\]\w.]+\s*(?:`|$)"""),                      # Go struct field
    re.compile(r"""^\s*["']([A-Za-z_][\w-]*)["']\s*(?::|=>)\s*\S"""),                   # JSON / JS / PHP / Ruby literal key
    re.compile(r"""^\s*([a-z_]\w*)\??\s*:\s*[\w'"\[{(<]"""),                          # JS/TS object key or interface member
    re.compile(r"""^\s*(?:attr_accessor|attribute|field)\s+:([a-z_]\w*)"""),             # Ruby
]


def _defined_name(line: str) -> Optional[str]:
    """The field a line defines (a struct field, DTO property, JSON key, serialization name), or None."""
    if _COMMENT.match(line) or len(line) > 300:
        return None
    for p in _DEFS:
        m = p.search(line)
        if m and m.group(1) not in _NOISE and len(m.group(1)) > 2:
            return m.group(1)
    return None


def diff_code(base_scan: RepoScan, head_scan: RepoScan, changed: list, col) -> None:
    """Contract-like changes in non-Python code without a contract file: a field renamed or removed in a
    struct, DTO, model or JSON literal, and an HTTP route that disappears. Inferred from the lines that
    changed, so the confidence is medium."""
    import difflib

    for fc in changed:
        rel = fc.path
        old_rel = fc.old_path or rel
        lower = rel.lower()
        ext = "." + lower.rsplit(".", 1)[-1] if "." in lower.rsplit("/", 1)[-1] else ""
        from .scanner import SOURCE_EXT, _is_test

        if ext not in SOURCE_EXT or _is_test(rel):
            continue
        owner = head_scan.service_of(rel) or base_scan.service_of(old_rel)
        if not owner:
            continue
        a = base_scan.read(old_rel).splitlines() if fc.status != "added" else []
        b = head_scan.read(rel).splitlines() if fc.status != "deleted" else []
        if len(a) > 20000 or len(b) > 20000:
            continue
        # Routes that existed before and are gone now.
        before_routes = {m.group(1): i for i, l in enumerate(a, 1) for m in _ROUTE.finditer(l)}
        after_routes = {m.group(1) for l in b for m in _ROUTE.finditer(l)}
        all_after = "\n".join(b)
        defined_after = {d for d in (_defined_name(l) for l in b) if d}
        for route, ln in before_routes.items():
            if route not in after_routes and not re.search(r"[\"'`]" + re.escape(route) + r"[\"'`]", all_after) and len(route) > 1:
                col.add(kind="removed_route", service=owner, channel=("code", owner, route), element=f"route {route}", field=route,
                        previous=route, new=None, confidence="medium", breaking=True,
                        description=f"The HTTP route {route} was removed from {rel}.",
                        evidence=[Evidence(old_rel, ln, a[ln - 1].strip()[:200], "code", "before")])
        # Fields renamed or removed in changed lines.
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        seen: set[tuple[str, str]] = set()
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag not in ("replace", "delete"):
                continue
            olds, news = a[i1:i2], b[j1:j2]
            for k, old_line in enumerate(olds):
                old = _defined_name(old_line)
                if not old:
                    continue
                new_line = news[k] if k < len(news) else None
                new = _defined_name(new_line) if new_line is not None else None
                if new_line is not None and new and new != old and difflib.SequenceMatcher(None, old_line, new_line).ratio() > 0.5:
                    if (old, new) in seen or old in defined_after:
                        continue
                    seen.add((old, new))
                    col.add(kind="renamed_code_field", service=owner, channel=("code", owner, old), element=f"{old} in {rel.rsplit('/', 1)[-1]}",
                            field=old, previous=old, new=new, confidence="medium", breaking=True,
                            description=f"Field '{old}' was renamed to '{new}' in {rel} (found in the changed lines; no contract file describes it).",
                            evidence=[Evidence(old_rel, i1 + k + 1, old_line.strip()[:200], "diff", "before"),
                                      Evidence(rel, j1 + k + 1, new_line.strip()[:200], "diff", "after")])
                elif new_line is None or (new is None and _defined_name(new_line) is None and tag == "replace" and old not in new_line):
                    if (old, "") in seen or old in defined_after:
                        continue
                    seen.add((old, ""))
                    col.add(kind="removed_code_field", service=owner, channel=("code", owner, old), element=f"{old} in {rel.rsplit('/', 1)[-1]}",
                            field=old, previous=old, new=None, confidence="medium", breaking=True,
                            description=f"Field '{old}' was removed from {rel} (found in the changed lines).",
                            evidence=[Evidence(old_rel, i1 + k + 1, old_line.strip()[:200], "diff", "before")])


def trace_code_change(c, head, base, impacts: dict, bucket: dict[str, list[str]], name, record_path) -> None:
    """A consumer is DIRECT when its code (any language) names the old field or route; a service that only
    depends on the provider is POTENTIAL."""
    provider = c.service
    deps = [d for d in head.dependencies + base.dependencies if d.provider == provider]
    consumers: dict[str, list[Evidence]] = {}
    for d in deps:
        if d.consumer != provider and d.consumer in impacts:
            consumers.setdefault(d.consumer, list(d.evidence[:2]))
    if c.kind == "removed_route":
        stem = re.split(r"[{:]", c.field or "")[0].rstrip("/") or c.field or ""
        pats = [re.compile(re.escape(stem) + r"(?:[/\"'`?{$+ ]|$)")] if len(stem) > 1 else []
    else:
        pats = field_patterns(c.field or "")
        generic = (c.field or "").lower() in {"id", "name", "type", "value", "data", "status", "items", "code", "message", "description"}
        if generic:
            pats = []
    for svc, dev in sorted(consumers.items()):
        evs = search(head.scan, svc, pats, only_non_python=False) if pats else []
        if evs:
            e0 = evs[0]
            what = f"calls the route {c.field}" if c.kind == "removed_route" else f"uses '{c.field}'"
            change = {"renamed_code_field": f"renames it to '{c.new}'", "removed_code_field": "removes it", "removed_route": "removes that route"}[c.kind]
            expl = f"{name(svc)} {what} ({e0.file}:{e0.line}). The change in {name(provider)} {change}, so {name(svc)} may fail after it."
            impacts[svc].bump("direct", "confirmed")
            if not any(r["explanation"] == expl for r in impacts[svc].reasons):
                impacts[svc].reasons.append({"change_id": c.id, "type": "direct", "confidence": "confirmed", "explanation": expl,
                                             "evidence": [e.to_dict() for e in evs], "path": [provider, svc]})
            if svc not in bucket["direct"]:
                bucket["direct"].append(svc)
            record_path([provider, svc], c, "direct", [{"from": provider, "to": svc, "field": c.field, "evidence": [e.to_dict() for e in evs]}])
        elif impacts[svc].state not in ("changed", "direct"):
            impacts[svc].bump("potential", "uncertain")
            expl = (f"{name(svc)} depends on {name(provider)}, but no use of '{c.field}' was found in its code, so DependenX cannot tell "
                    f"whether this change reaches it. It may be affected; review it or run its integration test.")
            if not any(r["explanation"] == expl for r in impacts[svc].reasons):
                impacts[svc].reasons.append({"change_id": c.id, "type": "possible", "confidence": "uncertain", "explanation": expl,
                                             "evidence": [e.to_dict() for e in dev], "path": [provider, svc]})
            if svc not in bucket["potential"]:
                bucket["potential"].append(svc)
