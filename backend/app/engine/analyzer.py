"""Runs the whole analysis on two snapshots of a repository (before / after the change)."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Callable, Optional

from .contracts import (
    BREAKING_KINDS, ChangeCollector, diff_events, diff_openapi, diff_published_keys, diff_route_keys, diff_shared_models,
)
from .codediff import file_patch, signature_changes
from .database import diff_database, schema_summary
from .grpc import diff_grpc
from .polyglot import diff_code
from .dependencies import build_model
from .explain import explain_report
from .facts import Evidence, channel_label
from .gitdiff import FileChange
from .pyast import shared_model_fields
from .recommend import corrective_actions, grouped, recommend_tests
from .risk import score_risk, service_risk
from .scanner import compose_environment, scan_repository
from .impact import trace_impact

log = logging.getLogger("dependenx.analyzer")

STEPS = [
    ("inspect", "Repository inspection"),
    ("changes", "Change detection"),
    ("services", "Service discovery"),
    ("dependencies", "Dependency extraction"),
    ("impact", "Impact tracing"),
    ("risk", "Risk calculation"),
    ("report", "Report generation"),
]

Progress = Callable[[str, str, Optional[str]], None]  # (step, status, detail)


def _noop(step: str, status: str, detail: Optional[str] = None) -> None:  # pragma: no cover
    pass


def analyze_snapshots(base_dir: str | Path, head_dir: str | Path, changed: list[FileChange], meta: dict[str, Any],
                      progress: Progress = _noop) -> dict[str, Any]:
    """``changed`` is the list of files that differ between the snapshots (from git or a diff).

    Repository inspection (step 1) is done by the caller, which produced the snapshots.
    """
    t0 = time.time()
    changed_paths = [f.path for f in changed] + [f.old_path for f in changed if f.old_path]

    # 2. change detection (file level) is given; contract-level detection happens below
    progress("changes", "running", f"{len(changed)} changed file(s)")
    progress("services", "running", None)
    base_scan = scan_repository(base_dir)
    head_scan = scan_repository(head_dir)
    services = dict(base_scan.services)
    services.update(head_scan.services)
    progress("services", "done", f"{len(services)} service(s) discovered")

    progress("dependencies", "running", None)
    base_model = build_model(base_scan)
    head_model = build_model(head_scan)
    progress("dependencies", "done", f"{len(head_model.dependencies)} dependency record(s)")

    step_notes: list[str] = list(dict.fromkeys(base_model.notes + head_model.notes))

    def guard(label: str, fn, default=None):
        """One reader failing must not stop the analysis: note it and continue with the rest."""
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            log.exception("analysis step failed: %s", label)
            step_notes.append(f"{label} could not be completed ({type(exc).__name__}); the analysis went on without it.")
            return default

    col = ChangeCollector()
    touched = set(changed_paths)
    for key in services:
        b = base_scan.services.get(key)
        h = head_scan.services.get(key)
        bf = b.openapi_file if b else None
        hf = h.openapi_file if h else None
        if (bf and bf in touched) or (hf and hf in touched):
            guard(f"OpenAPI comparison for {key}", lambda: diff_openapi(key, (bf, base_scan.read(bf)) if bf else None, (hf, head_scan.read(hf)) if hf else None, col))
    event_files = {e.file for e in base_scan.events.values()} | {e.file for e in head_scan.events.values()}
    if event_files & touched:
        guard("Event schema comparison", lambda: diff_events(base_scan.events, head_scan.events, col))
    for f in sorted(set(base_scan.shared_python) | set(head_scan.shared_python)):
        if f in touched:
            guard(f"Shared model comparison for {f}", lambda: diff_shared_models(f, shared_model_fields(base_scan.read(f)), shared_model_fields(head_scan.read(f)), col))
    for key in services:
        bfiles = set(base_scan.services[key].python_files) if key in base_scan.services else set()
        hfiles = set(head_scan.services[key].python_files) if key in head_scan.services else set()
        if (bfiles | hfiles) & touched and key in base_model.code and key in head_model.code:
            guard(f"Python handler comparison for {key}", lambda: (diff_route_keys(key, base_model.code[key].routes, head_model.code[key].routes, col, {}),
                                                                   diff_published_keys(base_model.code[key].events, head_model.code[key].events, col)))
    # Database schema changes (SQL migrations / schema files)
    if set(base_scan.sql_files + head_scan.sql_files) & touched:
        guard("SQL schema comparison", lambda: diff_database(base_model.db, head_model.db, col, base_scan, head_scan))
    # gRPC / protobuf contracts
    if set(base_scan.proto_files + head_scan.proto_files) & touched:
        guard("Protobuf comparison", lambda: diff_grpc(base_scan, head_scan, touched, base_model.grpc, head_model.grpc, col))
    # Any other language: renamed or removed fields and removed routes, from the changed lines
    guard("Line-level change detection", lambda: diff_code(base_scan, head_scan, changed, col))
    # Configuration changes (docker-compose environment)
    benv, henv = guard("docker-compose settings", lambda: (compose_environment(base_scan), compose_environment(head_scan)), ({}, {}))
    if set(base_scan.compose_files + head_scan.compose_files) & touched:
        for svc in set(benv) | set(henv):
            for var, (val, file, line) in benv.get(svc, {}).items():
                new = henv.get(svc, {}).get(var)
                if new is None:
                    col.add(kind="config_removed", service=svc, channel=None, element=f"{svc} env {var}", field=None, previous=val, new=None,
                            confidence="medium", breaking=False, description=f"Environment variable {var} was removed from {svc}.",
                            evidence=[Evidence(file, line, f"{var}: {val}", "config")])
                elif new[0] != val:
                    col.add(kind="config_changed", service=svc, channel=None, element=f"{svc} env {var}", field=None, previous=val, new=new[0],
                            confidence="medium", breaking=False, description=f"Environment variable {var} of {svc} changed from {val} to {new[0]}.",
                            evidence=[Evidence(new[1], new[2], f"{var}: {new[0]}", "config")])
    progress("changes", "done", f"{len(changed)} changed file(s), {len(col.changes)} contract change(s), "
                                f"{sum(1 for c in col.changes if c.breaking)} breaking")

    progress("impact", "running", None)
    try:
        impact = trace_impact(base_model, head_model, col.changes, changed_paths)
    except Exception:  # noqa: BLE001 - find the change that trips the tracer, trace the others
        log.exception("impact tracing failed; retrying change by change")
        good = []
        for c in col.changes:
            try:
                trace_impact(base_model, head_model, [c], changed_paths)
                good.append(c)
            except Exception as exc:  # noqa: BLE001
                step_notes.append(f"Impact of change {c.id} ({c.element}) could not be traced ({type(exc).__name__}); it is listed but not traced.")
        impact = trace_impact(base_model, head_model, good, changed_paths)
    n_aff = sum(1 for v in impact.services.values() if v.state in ("direct", "indirect", "potential"))
    progress("impact", "done", f"{n_aff} potentially affected service(s)")

    progress("risk", "running", None)
    risk = score_risk(col.changes, impact, services, head_root=Path(head_dir))
    progress("risk", "done", f"{risk['score']}/100 {risk['level']}")

    progress("report", "running", None)
    tests = guard("Test recommendations", lambda: recommend_tests(col.changes, impact, services), [])
    actions = guard("Suggested code changes", lambda: corrective_actions(col.changes, impact, services), [])

    # Graph payload for the UI (all from analysis, nothing hard-coded).
    g = impact.graph
    any_breaking = any(c.breaking for c in col.changes)
    path_edges = {(p["path"][i], p["path"][i + 1]) for p in impact.paths for i in range(len(p["path"]) - 1)}
    nodes = []
    for key, svc in services.items():
        imp = impact.services[key]
        nodes.append({
            "id": key, "name": svc.name, "state": imp.state, "confidence": imp.confidence, "criticality": svc.criticality,
            "owner": svc.owner, "description": svc.description, "path": svc.path,
            "in_degree": g.in_degree(key) if key in g else 0, "out_degree": g.out_degree(key) if key in g else 0,
            "risk": service_risk(imp.state, risk["level"], any_breaking),
        })
    edges = []
    for u, v, data in g.edges(data=True):
        edges.append({
            "id": f"{u}->{v}", "source": u, "target": v, "confidence": data["confidence"], "types": sorted(data["types"]),
            "on_impact_path": (u, v) in path_edges,
            "dependencies": [d.to_dict() for d in data["deps"]],
        })

    changed_files = []
    functions: list[dict[str, Any]] = []
    for f in changed:
        d = f.to_dict()
        d["service"] = head_scan.service_of(f.path) or base_scan.service_of(f.old_path or f.path)
        d.update(guard(f"Diff of {f.path}", lambda: file_patch(Path(base_dir), Path(head_dir), f.path, f.old_path, f.status), {}) or {})
        if d.get("patch") and not (f.additions or f.deletions):
            d["additions"] = sum(1 for ln in d["patch"].splitlines() if ln.startswith("+") and not ln.startswith("+++"))
            d["deletions"] = sum(1 for ln in d["patch"].splitlines() if ln.startswith("-") and not ln.startswith("---"))
        functions += guard(f"Function signatures in {f.path}", lambda: signature_changes(Path(base_dir), Path(head_dir), f.path, f.old_path, f.status, d["service"]), []) or []
        changed_files.append(d)

    impact_table = _impact_table(impact, services, g, nodes)

    affected = []
    for key, imp in sorted(impact.services.items(), key=lambda kv: -["unaffected", "potential", "indirect", "direct", "changed"].index(kv[1].state)):
        affected.append({"service": key, "name": services[key].name, "state": imp.state, "confidence": imp.confidence,
                         "criticality": services[key].criticality, "reasons": imp.reasons, "paths": imp.paths, "notes": imp.notes})

    breaking = [c.to_dict() for c in col.changes if c.breaking]
    report = {
        "meta": meta,
        "summary": {
            "changed_services": [services[k].name for k in impact.changed_services if k in services],
            "changed_service_keys": impact.changed_services,
            "changed_files": len(changed),
            "contract_changes": len(col.changes),
            "breaking_changes": len(breaking),
            "direct": [services[k].name for k, v in impact.services.items() if v.state == "direct"],
            "indirect": [services[k].name for k, v in impact.services.items() if v.state == "indirect"],
            "potential": [services[k].name for k, v in impact.services.items() if v.state == "potential"],
            "unaffected": [services[k].name for k, v in impact.services.items() if v.state == "unaffected"],
            "risk_score": risk["score"],
            "risk_level": risk["level"],
            "headline": _headline(col.changes, impact, services, risk),
        },
        "changed_files": changed_files,
        "changes": [c.to_dict() for c in col.changes],
        "breaking_changes": breaking,
        "affected_services": affected,
        "dependency_paths": impact.paths,
        "risk": risk,
        "impact_table": impact_table,
        "recommended_tests": tests,
        "tests_by_category": grouped(tests),
        "corrective_actions": actions,
        "code_changes": {"functions": functions},
        "database": {"before": schema_summary(base_model.db), "after": schema_summary(head_model.db)},
        "dependencies": [d.to_dict() for d in head_model.dependencies],
        "cycles": impact.cycles,
        "services": [s.to_dict() for s in services.values()],
        "warnings": base_scan.warnings + head_scan.warnings + [
            f"{k}: {e}" for k, f in head_model.code.items() for e in f.parse_errors],
        "limitations": [
            "Python is parsed with its syntax tree. Every other language (Go, Java, Kotlin, C#, JavaScript, TypeScript, Ruby, PHP, Rust, Elixir, C, C++, Scala, Swift and more) is read as text: service addresses, URLs, gRPC clients and field names are matched with patterns, not type-checked, so a common field name can over-match.",
            "Contracts read in any repository: OpenAPI, event schemas, gRPC .proto files, SQL migrations, docker-compose, Kubernetes manifests and dependenx.yaml. Without a contract, renamed fields and removed routes are inferred from the changed lines (medium confidence).",
            "SQL is read as text: queries built dynamically at runtime, ORMs and stored procedures are not followed.",
            "Dynamic URLs, reflection, values passed on to further services (in non-Python code) and runtime-only relationships are not detected.",
            "'No dependency found' means none was detected in supported sources, not that none exists.",
        ],
        "duration_ms": int((time.time() - t0) * 1000),
    }
    report["coverage"] = guard("Language coverage", lambda: language_coverage(head_scan), {"languages": [], "not_read": [], "how": {}})
    report["warnings"] += step_notes
    report["ai"] = guard("Plain-language explanation", lambda: explain_report(report),
                         {"source": "rule-based", "model": None, "summary": report["summary"].get("headline", "") if isinstance(report.get("summary"), dict) else "",
                          "impact_explanation": [], "evidence": [], "potential_failures": [], "recommended_tests": {}, "remediation": [],
                          "disclaimer": "The plain-language explanation could not be generated; the tabs above hold the full evidence."})
    graph = {"nodes": nodes, "edges": edges, "impact_paths": impact.paths, "changed": impact.changed_services}
    progress("report", "done", f"{len(tests)} test recommendation(s)")
    return {"report": report, "graph": graph, "risk": risk, "services": services, "head_model": head_model}


def language_coverage(scan) -> dict[str, Any]:
    """Which languages were found and how each was read, so a report says what it could not see."""
    from .scanner import LANG_NAMES, SOURCE_EXT

    files: dict[str, int] = {}
    svcs: dict[str, set[str]] = {}
    for key, svc in scan.services.items():
        for f in svc.source_files:
            lang = SOURCE_EXT.get("." + f.rsplit(".", 1)[-1].lower(), "other")
            files[lang] = files.get(lang, 0) + 1
            svcs.setdefault(lang, set()).add(svc.name)
        if svc.python_files:
            files["python"] = files.get("python", 0) + len(svc.python_files)
            svcs.setdefault("python", set()).add(svc.name)
    langs = [{"language": LANG_NAMES.get(k, k), "files": n, "services": sorted(svcs.get(k, set())),
              "how": "syntax tree (calls, field reads, events, SQL) plus text patterns" if k == "python" else "text patterns (addresses, URLs, gRPC, field names, routes)"}
             for k, n in sorted(files.items(), key=lambda kv: -kv[1])]
    skip = {".md", ".txt", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".lock", "(none)", ".sh", ".css", ".scss", ".html", ".map", ".woff", ".woff2", ".ttf", ".eot"}
    not_read = [{"extension": e, "files": n} for e, n in sorted(scan.other_files.items(), key=lambda kv: -kv[1]) if e not in skip][:12]
    return {"languages": langs, "not_read": not_read, "services_without_code": sorted(s.name for s in scan.services.values() if not (s.source_files or s.python_files))}


def _impact_table(impact, services, g, nodes) -> list[dict[str, Any]]:
    """One row per service: how it relates to the change (changed / direct / indirect / none) and what was found
    (confirmed breakage, possible impact, compatible, none)."""
    import networkx as nx

    changed = impact.changed_services
    risk_of = {n["id"]: n["risk"] for n in nodes}
    rows = []
    for key, imp in impact.services.items():
        if imp.state == "changed":
            relation = "changed"
        elif any(g.has_edge(src, key) for src in changed if src in g and key in g):
            relation = "direct"
        elif any(key in g and src in g and nx.has_path(g, src, key) for src in changed):
            relation = "indirect"
        else:
            relation = "none"
        finding = {"changed": "changed", "direct": "confirmed", "indirect": "possible", "potential": "possible"}.get(imp.state)
        if finding is None:
            finding = "compatible" if relation in ("direct", "indirect") else "none"
        reason = imp.reasons[0]["explanation"] if imp.reasons else (imp.notes[0] if imp.notes else "")
        if imp.state == "changed":
            reason = "Changed in this diff."
        if not reason:
            reason = "No dependency found."
        ev = next((r["evidence"][0] for r in imp.reasons if r.get("evidence")), None)
        rows.append({"service": key, "name": services[key].name, "relation": relation, "finding": finding, "state": imp.state,
                     "confidence": imp.confidence, "risk": risk_of.get(key, "low"), "reason": reason, "evidence": ev,
                     "criticality": services[key].criticality})
    order = {"changed": 0, "confirmed": 1, "possible": 2, "compatible": 3, "none": 4}
    return sorted(rows, key=lambda r: (order[r["finding"]], r["name"]))


def _headline(changes, impact, services, risk) -> str:
    br = [c for c in changes if c.breaking]
    if not changes:
        return "No contract changes detected in supported files."
    direct = [services[k].name for k, v in impact.services.items() if v.state == "direct"]
    if not br:
        return f"{len(changes)} non-breaking change(s); no consumer is expected to break."
    first = br[0]
    if direct:
        return f"{first.description} {', '.join(direct)} {'reads' if len(direct) == 1 else 'read'} it."
    return f"{first.description} No consumer of the changed element was found."


def scan_summary(root: str | Path) -> dict[str, Any]:
    """Architecture-only view of one snapshot (used for project pages and the landing graph)."""
    scan = scan_repository(root)
    model = build_model(scan)
    from .graph import build_graph, cycles
    from .database import schema_summary as _schema

    g = build_graph(scan.services, model.dependencies)
    return {
        "services": [s.to_dict() for s in scan.services.values()],
        "dependencies": [d.to_dict() for d in model.dependencies],
        "events": [{"name": e.name, "file": e.file, "producer": e.producer, "consumers": e.consumers} for e in scan.events.values()],
        "graph": {
            "nodes": [{"id": k, "name": s.name, "state": "unaffected", "criticality": s.criticality, "owner": s.owner,
                       "description": s.description, "path": s.path} for k, s in scan.services.items()],
            "edges": [{"id": f"{u}->{v}", "source": u, "target": v, "confidence": d["confidence"], "types": sorted(d["types"]),
                       "on_impact_path": False, "dependencies": [x.to_dict() for x in d["deps"]]} for u, v, d in g.edges(data=True)],
            "impact_paths": [], "changed": [],
        },
        "cycles": cycles(g),
        "database": _schema(model.db),
        "file_count": scan.file_count,
        "warnings": scan.warnings,
    }


__all__ = ["analyze_snapshots", "scan_summary", "STEPS", "BREAKING_KINDS", "channel_label"]
