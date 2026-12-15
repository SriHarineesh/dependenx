from app.engine.analyzer import analyze_snapshots
from app.engine.gitdiff import FileChange
from app.engine.risk import level_for, score_risk


def run(snapshots, overlay):
    base, head, changed = snapshots(overlay)
    return analyze_snapshots(base, head, [FileChange(p, "modified") for p in changed], {})["report"]


def states(report):
    return {s["service"]: s["state"] for s in report["affected_services"]}


def test_rename_user_id_end_to_end(snapshots):
    r = run(snapshots, "rename-user-id")
    st = states(r)
    assert st == {"user-service": "changed", "order-service": "direct", "payment-service": "indirect",
                  "notification-service": "unaffected", "inventory-service": "unaffected"}
    order = next(s for s in r["affected_services"] if s["service"] == "order-service")
    ev = order["reasons"][0]["evidence"][0]
    assert ev["file"] == "services/order_service/app/main.py" and ev["line"] == 21 and "user_id" in ev["snippet"]
    pay = next(s for s in r["affected_services"] if s["service"] == "payment-service")
    assert pay["reasons"][0]["path"] == ["user-service", "order-service", "payment-service"]
    assert pay["reasons"][0]["confidence"] == "inferred"
    notif = next(s for s in r["affected_services"] if s["service"] == "notification-service")
    assert any("does not read 'user_id'" in n for n in notif["notes"])
    assert r["risk"]["level"] == "HIGH" and r["risk"]["score"] >= 70
    kinds = {c["kind"] for c in r["breaking_changes"]}
    assert kinds == {"renamed_response_field"}


def test_non_breaking_change_is_low(snapshots):
    r = run(snapshots, "add-phone-field")
    assert not r["breaking_changes"]
    assert set(states(r).values()) == {"changed", "unaffected"}
    assert r["risk"]["level"] == "LOW" and r["risk"]["score"] < 10


def test_event_rename_hits_consumer_only(snapshots):
    r = run(snapshots, "rename-payment-amount")
    st = states(r)
    assert st["notification-service"] == "direct" and st["payment-service"] == "changed"
    assert st["order-service"] == st["user-service"] == st["inventory-service"] == "unaffected"
    assert len(r["breaking_changes"]) == 1  # schema + code evidence merged into one finding
    assert {e["kind"] for e in r["breaking_changes"][0]["evidence"]} == {"event-schema", "code"}
    assert r["risk"]["level"] == "MEDIUM"


def test_consumer_fixed_in_same_change(snapshots):
    r = run(snapshots, "rename-user-id-with-consumer-fix".replace("-with-consumer-fix", "-fixed"))
    st = states(r)
    assert st["payment-service"] == "unaffected" and st["notification-service"] == "unaffected"
    assert r["risk"]["level"] == "LOW"


def test_risk_levels_boundaries():
    assert level_for(0) == "LOW" and level_for(34) == "LOW" and level_for(35) == "MEDIUM"
    assert level_for(69) == "MEDIUM" and level_for(70) == "HIGH" and level_for(100) == "HIGH"


def test_risk_weights_are_configurable(snapshots, tmp_path, monkeypatch):
    import json

    from app.engine import risk
    w = tmp_path / "w.json"
    w.write_text(json.dumps({"severity": {"renamed_response_field": 10}, "criticality": {"critical": 0}}))
    monkeypatch.setenv("DEPENDENX_RISK_WEIGHTS", str(w))
    weights = risk.load_weights()
    assert weights["severity"]["renamed_response_field"] == 10 and weights["severity"]["removed_endpoint"] == 50


def test_test_recommendations(snapshots):
    r = run(snapshots, "rename-user-id")
    titles = [t["title"] for t in r["recommended_tests"]]
    assert any(t.startswith("Consumer contract test: Order Service") for t in titles)
    assert any("End-to-end path test" in t and "Payment Service" in t for t in titles)
    assert all(t["reason"] for t in r["recommended_tests"])
    ev = run(snapshots, "rename-payment-amount")
    assert any(t["title"].startswith("Producer-consumer contract test") for t in ev["recommended_tests"])
    assert any(a["action"].startswith("Keep 'user_id' as a deprecated alias") for a in r["corrective_actions"])
