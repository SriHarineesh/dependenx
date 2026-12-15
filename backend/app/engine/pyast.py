"""Static analysis of Python service code with the standard ``ast`` module.

Finds, without running anything:
  * outbound HTTP calls to other services (httpx / requests / any client .get/.post ...)
  * which response fields the caller reads (``data["user_id"]``, ``data.get("name")``)
  * fields copied from a consumed payload into the service's own output (propagation)
  * route handlers and the keys they return
  * event publishing / subscription
  * imports of shared (non-service) modules
"""
from __future__ import annotations

import ast
import logging
from dataclasses import dataclass, field
from typing import Callable, Optional

from .facts import (
    Channel, EventUse, FieldRead, HttpCall, Propagation, RouteHandler, SharedImport, norm_path,
)

log = logging.getLogger("dependenx.pyast")

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
ROUTE_DECORATORS = HTTP_METHODS
PUBLISH_NAMES = {"publish", "publish_event", "emit", "emit_event", "send_event", "produce"}
SUBSCRIBE_NAMES = {"subscribe", "on_event", "consumer", "listener", "handles", "event_handler"}


@dataclass
class CodeFacts:
    http_calls: list[HttpCall] = field(default_factory=list)
    reads: list[FieldRead] = field(default_factory=list)
    propagations: list[Propagation] = field(default_factory=list)
    routes: list[RouteHandler] = field(default_factory=list)
    events: list[EventUse] = field(default_factory=list)
    shared_imports: list[SharedImport] = field(default_factory=list)
    parse_errors: list[str] = field(default_factory=list)


def _call_name(func: ast.expr) -> Optional[str]:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _strip_await(node: ast.expr) -> ast.expr:
    return node.value if isinstance(node, ast.Await) else node


def _const_str(node: Optional[ast.expr]) -> Optional[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


class ServiceCodeAnalyzer:
    """Analyse all Python files of one service.

    ``resolve_target`` maps a URL base expression name (``USER_SERVICE_URL``,
    ``settings.user_service_url``) or a hostname (``user-service``) to a service key.
    """

    def __init__(self, service: str, resolve_target: Callable[[str], Optional[str]]):
        self.service = service
        self.resolve_target = resolve_target
        self.fetchers: dict[str, Channel] = {}  # function name -> channel it returns
        self.facts = CodeFacts()
        self._lines: dict[str, list[str]] = {}

    # ------------------------------------------------------------------ helpers
    def _snippet(self, file: str, line: int) -> str:
        src = self._lines.get(file, [])
        return src[line - 1].strip() if 0 < line <= len(src) else ""

    def _resolve_url(self, node: ast.expr) -> Optional[tuple[str, str]]:
        """Return (provider_key, path_template) for a URL expression, if it targets a known service."""
        parts: list[tuple[str, object]] = []

        def flatten(n: ast.expr) -> None:
            if isinstance(n, ast.JoinedStr):
                for v in n.values:
                    if isinstance(v, ast.Constant):
                        parts.append(("s", v.value))
                    elif isinstance(v, ast.FormattedValue):
                        parts.append(("e", v.value))
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
                flatten(n.left)
                flatten(n.right)
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                parts.append(("s", n.value))
            else:
                parts.append(("e", n))

        flatten(node)
        if not parts:
            return None
        provider: Optional[str] = None
        path = ""
        kind, first = parts[0]
        rest = parts[1:]
        if kind == "e":
            ref = None
            if isinstance(first, ast.Name):
                ref = first.id
            elif isinstance(first, ast.Attribute):
                ref = first.attr
            if ref:
                provider = self.resolve_target(ref)
        else:
            text = str(first)
            if "://" in text:
                host_and_path = text.split("://", 1)[1]
                host = host_and_path.split("/", 1)[0].split(":", 1)[0]
                provider = self.resolve_target(host)
                path = "/" + host_and_path.split("/", 1)[1] if "/" in host_and_path else ""
        if provider is None:
            return None
        for k, v in rest:
            if k == "s":
                path += str(v)
            else:
                name = v.id if isinstance(v, ast.Name) else "param"
                path += "{" + name + "}"
        return provider, path or "/"

    def _http_call(self, node: ast.expr, file: str, function: str) -> Optional[HttpCall]:
        node = _strip_await(node)
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            return None
        method = node.func.attr.lower()
        if method not in HTTP_METHODS and method != "request":
            return None
        url_node: Optional[ast.expr] = None
        args = list(node.args)
        if method == "request" and len(args) >= 2:
            method = (_const_str(args[0]) or "get").lower()
            url_node = args[1]
        elif args:
            url_node = args[0]
        for kw in node.keywords:
            if kw.arg == "url":
                url_node = kw.value
        if url_node is None:
            return None
        resolved = self._resolve_url(url_node)
        if not resolved:
            return None
        provider, path = resolved
        if provider == self.service:
            return None
        return HttpCall(
            service=self.service, provider=provider, method=method.upper(), path=path,
            file=file, line=node.lineno, function=function, snippet=self._snippet(file, node.lineno),
        )

    # ---------------------------------------------------------- per-function env
    def _payload_channel(self, node: ast.expr, resp_vars: dict[str, Channel], payload_vars: dict[str, Channel],
                         file: str, function: str, record: bool) -> Optional[Channel]:
        """If ``node`` evaluates to a consumed JSON payload, return its channel."""
        node = _strip_await(node)
        if isinstance(node, ast.Name) and node.id in payload_vars:
            return payload_vars[node.id]
        if isinstance(node, ast.Call):
            # <resp>.json()
            if isinstance(node.func, ast.Attribute) and node.func.attr == "json":
                inner = _strip_await(node.func.value)
                if isinstance(inner, ast.Name) and inner.id in resp_vars:
                    return resp_vars[inner.id]
                call = self._http_call(inner, file, function)
                if call:
                    if record:
                        self.facts.http_calls.append(call)
                    return call.channel
            # fetch_user(...) / clients.fetch_user(...)
            name = _call_name(node.func)
            if name and name in self.fetchers:
                return self.fetchers[name]
        return None

    def _analyse_function(self, fn: ast.FunctionDef | ast.AsyncFunctionDef, file: str, record: bool) -> None:
        resp_vars: dict[str, Channel] = {}
        payload_vars: dict[str, Channel] = {}
        alias_vars: dict[str, tuple[Channel, str]] = {}  # x = payload["f"]

        # Event subscription: first parameter is the event payload.
        route: Optional[RouteHandler] = None
        for dec in fn.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            dname = _call_name(dec.func)
            arg0 = _const_str(dec.args[0]) if dec.args else None
            if dname in SUBSCRIBE_NAMES and arg0 and fn.args.args:
                payload_vars[fn.args.args[0].arg] = ("event", arg0)
                if record:
                    self.facts.events.append(EventUse(self.service, arg0, "consumer", file, fn.lineno))
            elif dname in ROUTE_DECORATORS and arg0 and arg0.startswith("/") and isinstance(dec.func, ast.Attribute):
                route = RouteHandler(self.service, dname.upper(), arg0, fn.name, file, fn.lineno)

        body_nodes = [n for n in ast.walk(fn) if n is not fn]
        nested = {id(x) for n in body_nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) for x in ast.walk(n)}
        own_nodes = [n for n in body_nodes if id(n) not in nested]

        # Assignments in source order (two passes for simple forward chains).
        assigns: list[tuple[list[ast.expr], ast.expr, int]] = []
        for n in own_nodes:
            if isinstance(n, ast.Assign):
                assigns.append((n.targets, n.value, n.lineno))
            elif isinstance(n, ast.AnnAssign) and n.value is not None:
                assigns.append(([n.target], n.value, n.lineno))
            elif isinstance(n, (ast.With, ast.AsyncWith)):
                for item in n.items:
                    if item.optional_vars is not None:
                        assigns.append(([item.optional_vars], item.context_expr, n.lineno))
        assigns.sort(key=lambda a: a[2])
        seen_calls: set[int] = set()
        for _ in range(2):
            for targets, value, _line in assigns:
                names = [t.id for t in targets if isinstance(t, ast.Name)]
                if not names:
                    continue
                call = self._http_call(value, file, fn.name)
                if call:
                    for nm in names:
                        resp_vars[nm] = call.channel
                    if record and id(value) not in seen_calls:
                        seen_calls.add(id(value))
                        self.facts.http_calls.append(call)
                    continue
                ch = self._payload_channel(value, resp_vars, payload_vars, file, fn.name, record=False)
                if ch:
                    for nm in names:
                        payload_vars[nm] = ch
                    continue
                read = self._field_of(value, payload_vars)
                if read:
                    for nm in names:
                        alias_vars[nm] = read

        # Bare http calls not assigned (e.g. fire-and-forget POST) still count as dependencies.
        if record:
            for n in own_nodes:
                if isinstance(n, ast.Call) and id(n) not in seen_calls:
                    call = self._http_call(n, file, fn.name)
                    if call and not any(c.line == call.line and c.file == file for c in self.facts.http_calls):
                        self.facts.http_calls.append(call)

        # Is this function a fetcher (returns a consumed payload)?
        for n in own_nodes:
            if isinstance(n, ast.Return) and n.value is not None:
                ch = self._payload_channel(n.value, resp_vars, payload_vars, file, fn.name, record=False)
                if ch:
                    self.fetchers[fn.name] = ch

        if not record:
            return

        # Field reads.
        for n in own_nodes:
            hit = self._field_of(n, payload_vars, with_expr=True)
            if hit:
                (ch, fname), via = hit
                self.facts.reads.append(FieldRead(self.service, ch, fname, file, n.lineno, self._snippet(file, n.lineno), via))

        # Publishing events + propagation into outputs.
        published_dicts: dict[int, str] = {}
        for n in own_nodes:
            if isinstance(n, ast.Call) and _call_name(n.func) in PUBLISH_NAMES and n.args:
                ev = _const_str(n.args[0])
                if not ev:
                    continue
                use = EventUse(self.service, ev, "producer", file, n.lineno)
                if len(n.args) > 1 and isinstance(n.args[1], ast.Dict):
                    published_dicts[id(n.args[1])] = ev
                    for k, v in zip(n.args[1].keys, n.args[1].values):
                        ks = _const_str(k)
                        if ks:
                            use.keys.append(ks)
                            use.key_lines[ks] = (k.lineno if k is not None else n.lineno)
                self.facts.events.append(use)

        returned_dict_names = {r.value.id for r in own_nodes if isinstance(r, ast.Return) and isinstance(r.value, ast.Name)}
        if route:
            for n in own_nodes:
                target_dict: Optional[ast.Dict] = None
                if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict):
                    target_dict = n.value
                elif isinstance(n, ast.Assign) and isinstance(n.value, ast.Dict) and any(
                    isinstance(t, ast.Name) and t.id in returned_dict_names for t in n.targets
                ):
                    target_dict = n.value
                if target_dict is not None:
                    for k in target_dict.keys:
                        ks = _const_str(k)
                        if ks:
                            route.returned_keys.setdefault(ks, k.lineno)
            self.facts.routes.append(route)

        for n in own_nodes:
            pairs: list[tuple[str, ast.expr, int]] = []
            if isinstance(n, ast.Dict):
                for k, v in zip(n.keys, n.values):
                    ks = _const_str(k)
                    if ks:
                        pairs.append((ks, v, k.lineno))
            elif isinstance(n, ast.Call) and _call_name(n.func) not in PUBLISH_NAMES:
                for kw in n.keywords:
                    if kw.arg:
                        pairs.append((kw.arg, kw.value, kw.value.lineno))
            if not pairs:
                continue
            if isinstance(n, ast.Dict) and id(n) in published_dicts:
                out: Optional[Channel] = ("event", published_dicts[id(n)])
            elif route:
                out = ("http", self.service, route.method, norm_path(route.path))
            else:
                out = None
            if out is None:
                continue
            for key, value, line in pairs:
                for sub in ast.walk(value):
                    src = self._field_of(sub, payload_vars)
                    if src is None and isinstance(sub, ast.Name) and sub.id in alias_vars:
                        src = alias_vars[sub.id]
                    if src:
                        ch, fname = src
                        self.facts.propagations.append(
                            Propagation(self.service, ch, fname, out, key, file, line, self._snippet(file, line))
                        )

    def _field_of(self, node: ast.AST, payload_vars: dict[str, Channel], with_expr: bool = False):
        """Recognise ``p["f"]`` and ``p.get("f")`` where p is a consumed payload."""
        base: Optional[ast.expr] = None
        fname: Optional[str] = None
        if isinstance(node, ast.Subscript):
            base = node.value
            fname = _const_str(node.slice)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" and node.args:
            base = node.func.value
            fname = _const_str(node.args[0])
        if base is None or fname is None:
            return None
        base = _strip_await(base)
        ch: Optional[Channel] = None
        via = ""
        if isinstance(base, ast.Name) and base.id in payload_vars:
            ch, via = payload_vars[base.id], base.id
        elif isinstance(base, ast.Call):
            name = _call_name(base.func)
            if name and name in self.fetchers:
                ch, via = self.fetchers[name], name + "()"
        if ch is None:
            return None
        return ((ch, fname), via) if with_expr else (ch, fname)

    # ------------------------------------------------------------------ public
    def analyse(self, files: dict[str, str]) -> CodeFacts:
        trees: dict[str, ast.Module] = {}
        for rel, src in files.items():
            self._lines[rel] = src.splitlines()
            try:
                trees[rel] = ast.parse(src, filename=rel)
            except SyntaxError as exc:
                self.facts.parse_errors.append(f"{rel}:{exc.lineno}: {exc.msg}")
        funcs = [(rel, n) for rel, t in trees.items() for n in ast.walk(t) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        # Pass 1 (twice): discover fetcher functions across files.
        for _ in range(2):
            for rel, fn in funcs:
                self._analyse_function(fn, rel, record=False)
        # Pass 2: record facts.
        for rel, fn in funcs:
            self._analyse_function(fn, rel, record=True)
        # Imports of shared modules.
        for rel, tree in trees.items():
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                    self.facts.shared_imports.append(SharedImport(self.service, n.module, [a.name for a in n.names], rel, n.lineno))
                elif isinstance(n, ast.Import):
                    for a in n.names:
                        self.facts.shared_imports.append(SharedImport(self.service, a.name, [], rel, n.lineno))
        # De-duplicate reads (the same expression can be seen via several walks).
        uniq: dict[tuple, FieldRead] = {}
        for r in self.facts.reads:
            uniq.setdefault((r.channel, r.field, r.file, r.line), r)
        self.facts.reads = list(uniq.values())
        uniqp: dict[tuple, Propagation] = {}
        for p in self.facts.propagations:
            uniqp.setdefault((p.source_channel, p.source_field, p.out_channel, p.out_key, p.file, p.line), p)
        self.facts.propagations = list(uniqp.values())
        return self.facts


def shared_model_fields(src: str) -> dict[str, dict[str, tuple[str, int]]]:
    """Class name -> {field: (annotation, line)} for annotated class attributes."""
    out: dict[str, dict[str, tuple[str, int]]] = {}
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return out
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            fields: dict[str, tuple[str, int]] = {}
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    fields[stmt.target.id] = (ast.unparse(stmt.annotation), stmt.lineno)
            if fields:
                out[node.name] = fields
    return out
