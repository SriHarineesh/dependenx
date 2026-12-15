from app.engine.dependencies import build_model
from app.engine.graph import build_graph, cycles, dependency_paths, downstream
from app.engine.pyast import ServiceCodeAnalyzer
from app.engine.scanner import scan_repository
from conftest import SAMPLES


def test_scanner_finds_services_and_events():
    scan = scan_repository(SAMPLES / "base")
    assert set(scan.services) == {"user-service", "order-service", "payment-service", "notification-service", "inventory-service"}
    assert scan.services["payment-service"].criticality == "critical"
    assert "payment.completed" in scan.events and scan.events["payment.completed"].producer == "payment-service"
    assert "shared/events.py" in scan.shared_python


def test_dependency_extraction_has_evidence():
    model = build_model(scan_repository(SAMPLES / "base"))
    http = {(d.provider, d.consumer) for d in model.dependencies if d.type == "http" and d.confidence == "confirmed"}
    assert http == {("user-service", "order-service"), ("order-service", "payment-service"), ("user-service", "notification-service"),
                    ("inventory-service", "order-service")}
    for d in model.dependencies:
        assert d.evidence, d
        assert d.description
    ev = {(d.provider, d.consumer) for d in model.dependencies if d.type == "event"}
    assert ("payment-service", "notification-service") in ev
    assert any(d.type == "declared" for d in model.dependencies)
    assert any(d.type == "config" for d in model.dependencies)
    # Inventory never depends on User
    assert not any(d.consumer == "inventory-service" for d in model.dependencies)


def test_field_reads_and_propagation():
    model = build_model(scan_repository(SAMPLES / "base"))
    reads = {(r.service, r.field) for f in model.code.values() for r in f.reads}
    assert ("order-service", "user_id") in reads and ("notification-service", "email") in reads
    assert ("notification-service", "user_id") not in reads
    props = [(p.service, p.source_field, p.out_key, p.out_channel[0]) for f in model.code.values() for p in f.propagations]
    assert ("order-service", "user_id", "user_id", "http") in props
    assert ("payment-service", "user_id", "user_id", "event") in props


def test_pyast_resolves_requests_and_concatenation():
    src = 'import requests\nBASE = "x"\ndef f():\n    r = requests.get(BILLING_URL + "/invoices/" + str(1))\n    data = r.json()\n    return data["total"]\n'
    a = ServiceCodeAnalyzer("me", lambda ref: "billing" if "BILLING" in ref else None)
    facts = a.analyse({"m.py": src})
    assert facts.http_calls[0].provider == "billing" and facts.http_calls[0].path.startswith("/invoices/")
    assert [r.field for r in facts.reads] == ["total"]


def test_graph_traversal_and_cycles():
    model = build_model(scan_repository(SAMPLES / "base"))
    g = build_graph(model.scan.services, model.dependencies)
    assert downstream(g, "user-service") == {"order-service", "payment-service", "notification-service"}
    assert ["user-service", "order-service", "payment-service"] in dependency_paths(g, "user-service", "payment-service")
    assert downstream(g, "inventory-service") >= {"order-service"}
    assert "inventory-service" not in downstream(g, "user-service")


def test_circular_dependencies_are_safe():
    import networkx as nx

    from app.engine.facts import Dependency, ServiceInfo
    services = {k: ServiceInfo(k, k.upper(), k) for k in "abc"}
    deps = [Dependency(c, p, "http", "confirmed", 0.95, "") for p, c in (("a", "b"), ("b", "c"), ("c", "a"))]
    g = build_graph(services, deps)
    assert nx.has_path(g, "c", "a")
    assert downstream(g, "a") == {"b", "c"}  # terminates despite the a->b->c->a cycle
    assert cycles(g)
    paths = dependency_paths(g, "a", "c")
    assert paths == [["a", "b", "c"]]  # simple paths only, no looping
