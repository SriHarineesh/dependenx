"""Dependency extraction: turns scan results + code facts into evidence-backed edges."""
from __future__ import annotations

from dataclasses import dataclass, field

from .contracts import Operation, operations_for
from .database import DbFacts, database_dependencies, scan_database
from .grpc import GrpcFacts, grpc_dependencies, scan_grpc
from .facts import Dependency, Evidence, channel_label, norm_path
from .pyast import CodeFacts, ServiceCodeAnalyzer
from .scanner import RepoScan, compose_environment

CONFIDENCE_SCORE = {"confirmed": 0.95, "inferred": 0.6, "declared": 0.7}


@dataclass
class SystemModel:
    """Everything the engine knows about one snapshot of a repository."""

    scan: RepoScan
    code: dict[str, CodeFacts] = field(default_factory=dict)
    operations: dict[str, dict[tuple, Operation]] = field(default_factory=dict)
    dependencies: list[Dependency] = field(default_factory=list)
    db: DbFacts = field(default_factory=DbFacts)
    grpc: GrpcFacts = field(default_factory=GrpcFacts)

    def op(self, provider: str, method: str, path: str) -> Operation | None:
        return self.operations.get(provider, {}).get((method, norm_path(path)))


def build_model(scan: RepoScan) -> SystemModel:
    model = SystemModel(scan=scan)
    for key, svc in scan.services.items():
        if svc.openapi_file:
            model.operations[key] = operations_for(key, svc.openapi_file, scan.read(svc.openapi_file))
        analyzer = ServiceCodeAnalyzer(key, scan.resolve_service_ref)
        files = {f: scan.read(f) for f in svc.python_files}
        model.code[key] = analyzer.analyse(files)
    model.db = scan_database(scan)
    model.grpc = scan_grpc(scan)
    model.dependencies = extract_dependencies(model) + database_dependencies(scan, model.db) + grpc_dependencies(scan, model.grpc)
    return model


def extract_dependencies(model: SystemModel) -> list[Dependency]:
    scan = model.scan
    deps: dict[tuple[str, str, str, str], Dependency] = {}

    def add(consumer: str, provider: str, dtype: str, confidence: str, description: str, ev: Evidence, channel: str | None = None) -> None:
        if consumer == provider or provider not in scan.services or consumer not in scan.services:
            return
        k = (consumer, provider, dtype, channel or "")
        if k not in deps:
            deps[k] = Dependency(consumer, provider, dtype, confidence, CONFIDENCE_SCORE[confidence], description, [], channel)
        elif confidence == "confirmed" and deps[k].confidence != "confirmed":
            deps[k].confidence, deps[k].score = "confirmed", CONFIDENCE_SCORE["confirmed"]
        if not any(e.file == ev.file and e.line == ev.line for e in deps[k].evidence):
            deps[k].evidence.append(ev)

    # HTTP calls found in code.
    for key, facts in model.code.items():
        for call in facts.http_calls:
            op = model.op(call.provider, call.method, call.path)
            prov_name = scan.services[call.provider].name
            if op:
                add(key, call.provider, "http", "confirmed",
                    f"{scan.services[key].name} calls {call.method} {op.path} on {prov_name} (operation found in its OpenAPI contract).",
                    Evidence(call.file, call.line, call.snippet, "code"), channel_label(op.channel))
            else:
                add(key, call.provider, "http", "inferred",
                    f"{scan.services[key].name} calls {call.method} {call.path} on {prov_name}; no matching operation in the provider's contract.",
                    Evidence(call.file, call.line, call.snippet, "code"), f"{call.method} {norm_path(call.path)}")

    # Events: producers in code/schema -> consumers in code/schema/manifest.
    producers: dict[str, list[tuple[str, Evidence, bool]]] = {}
    consumers: dict[str, list[tuple[str, Evidence, bool]]] = {}
    for key, facts in model.code.items():
        for use in facts.events:
            target = producers if use.role == "producer" else consumers
            target.setdefault(use.event, []).append((key, Evidence(use.file, use.line, f"{use.role} of {use.event}", "code"), True))
    for name, ev in scan.events.items():
        if ev.producer:
            producers.setdefault(name, []).append((ev.producer, Evidence(ev.file, 1, f"producer: {ev.producer}", "event-schema"), False))
        for c in ev.consumers:
            consumers.setdefault(name, []).append((c, Evidence(ev.file, 1, f"consumer: {c}", "event-schema"), False))
    for key, svc in scan.services.items():
        for name in svc.publishes:
            producers.setdefault(name, []).append((key, Evidence(svc.manifest_file or "", None, f"publishes: {name}", "manifest"), False))
        for name in svc.consumes:
            consumers.setdefault(name, []).append((key, Evidence(svc.manifest_file or "", None, f"consumes: {name}", "manifest"), False))
    for name, cons in consumers.items():
        for prov, pev, pcode in producers.get(name, []):
            for con, cev, ccode in cons:
                conf = "confirmed" if (pcode and ccode) else "declared"
                add(con, prov, "event", conf,
                    f"{scan.services.get(con).name if con in scan.services else con} consumes event '{name}' published by "
                    f"{scan.services.get(prov).name if prov in scan.services else prov}.",
                    cev, f"event {name}")
                if pev.file:
                    add(con, prov, "event", conf, "", pev, f"event {name}")

    # Declared metadata (dependenx.yaml depends_on).
    for key, svc in scan.services.items():
        for d in svc.declared_deps:
            prov = scan.resolve_service_ref(d["service"])
            if prov:
                reason = f": {d['reason']}" if d.get("reason") else ""
                add(key, prov, "declared", "declared", f"{svc.name} declares a dependency on {scan.services[prov].name}{reason}.",
                    Evidence(svc.manifest_file or "", None, f"depends_on: {d['service']}", "manifest"))

    # Configuration references (docker-compose environment pointing at another service).
    for key, env in compose_environment(scan).items():
        for var, (value, file, line) in env.items():
            prov = scan.resolve_service_ref(var)
            if not prov and "://" in value:
                prov = scan.resolve_service_ref(value.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0])
            if prov:
                add(key, prov, "config", "inferred", f"{scan.services[key].name} is configured with {var}={value}.",
                    Evidence(file, line, f"{var}: {value}", "config"))

    # Shared models: services importing a shared (non-service) python module.
    shared_mods = {f[:-3].replace("/", ".") for f in scan.shared_python}
    for key, facts in model.code.items():
        for imp in facts.shared_imports:
            if imp.module in shared_mods or any(m.endswith("." + imp.module) or m == imp.module for m in shared_mods):
                k = (key, "shared", "shared_model", imp.module)
                if k not in deps:
                    deps[k] = Dependency(key, f"module:{imp.module}", "shared_model", "confirmed", CONFIDENCE_SCORE["confirmed"],
                                         f"{scan.services[key].name} imports {', '.join(imp.names) or imp.module} from shared module {imp.module}.", [], imp.module)
                deps[k].evidence.append(Evidence(imp.file, imp.line, f"from {imp.module} import {', '.join(imp.names)}", "code"))
    return list(deps.values())
