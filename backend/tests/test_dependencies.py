from app.engine.dependencies import build_model
from app.engine.graph import build_graph, cycles, dependency_paths, downstream
from app.engine.pyast import ServiceCodeAnalyzer
from app.engine.scanner import scan_repository
from conftest import SAMPLES

SERVICES = {"user-service", "order-service", "payment-service", "notification-service"}


def test_scanner_finds_services_events_tests_and_sql():
    scan = scan_repository(SAMPLES / "base")
    assert set(scan.services) == SERVICES
    assert scan.services["payment-service"].criticality == "critical"
    assert scan.services["order-service"].criticality == "critical"
    assert "payment.completed" in scan.events and scan.events["payment.completed"].producer == "payment-service"
    assert "shared/events.py" in scan.shared_python
    assert scan.sql_files == ["services/user_service/db/migrations/001_create_customers.sql"]
    assert scan.services["user-service"].db_owns == ["customers"]
    # test files are counted but never analysed as service code
    assert len(scan.services["payment-service"].test_files) == 1
    assert not scan.services["notification-service"].test_files
    assert not any("/tests/" in f for s in scan.services.values() for f in s.python_files)


def test_dependency_extraction_has_evidence():
    model = build_model(scan_repository(SAMPLES / "base"))
    confirmed = {(d.provider, d.consumer, d.type) for d in model.dependencies if d.confidence == "confirmed"}
    assert {("payment-service", "order-service", "http"), ("user-service", "order-service", "http"),
            ("payment-service", "notification-service", "http")} <= confirmed
    assert {("user-service", "order-service", "database"), ("user-service", "notification-service", "database")} <= confirmed
    assert ("payment-service", "notification-service", "event") in confirmed
    for d in model.dependencies:
        assert d.evidence, d
        assert d.description
    assert any(d.type == "declared" for d in model.dependencies)
    assert any(d.type == "config" for d in model.dependencies)
    # nothing depends on Order or Notification, and Payment does not depend on User
    assert not any(d.provider in ("order-service", "notification-service") for d in model.dependencies)
    assert not any(d.provider == "user-service" and d.consumer == "payment-service" for d in model.dependencies)


def test_field_reads():
    model = build_model(scan_repository(SAMPLES / "base"))
    reads = {(r.service, r.field) for f in model.code.values() for r in f.reads}
    assert ("notification-service", "payment_status") in reads and ("order-service", "payment_id") in reads
    assert ("order-service", "payment_status") not in reads


def test_pyast_resolves_requests_and_concatenation():
    src = 'import requests\nBASE = "x"\ndef f():\n    r = requests.get(BILLING_URL + "/invoices/" + str(1))\n    data = r.json()\n    return data["total"]\n'
    a = ServiceCodeAnalyzer("me", lambda ref: "billing" if "BILLING" in ref else None)
    facts = a.analyse({"m.py": src})
    assert facts.http_calls[0].provider == "billing" and facts.http_calls[0].path.startswith("/invoices/")
    assert [r.field for r in facts.reads] == ["total"]


def test_graph_traversal():
    model = build_model(scan_repository(SAMPLES / "base"))
    g = build_graph(model.scan.services, model.dependencies)
    assert downstream(g, "payment-service") == {"order-service", "notification-service"}
    assert downstream(g, "user-service") == {"order-service", "notification-service"}
    assert downstream(g, "notification-service") == set()
    assert ["payment-service", "notification-service"] in dependency_paths(g, "payment-service", "notification-service")
    assert not cycles(g)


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
