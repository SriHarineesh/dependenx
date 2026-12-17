import shutil
from pathlib import Path

from app.engine.analyzer import analyze_snapshots
from app.engine.gitdiff import FileChange
from app.engine.risk import RISK_WEIGHTS, level_for


def run(snapshots, overlay):
    base, head, changed = snapshots(overlay)
    return analyze_snapshots(base, head, [FileChange(p, "modified" if (base / p).exists() else "added") for p in changed], {})["report"]


def states(report):
    return {s["service"]: s["state"] for s in report["affected_services"]}


def rows(report):
    return {r["name"]: (r["relation"], r["finding"], r["risk"]) for r in report["impact_table"]}


def test_rename_payment_status_end_to_end(snapshots):
    r = run(snapshots, "rename-payment-status")
    assert states(r) == {"payment-service": "changed", "notification-service": "direct",
                         "order-service": "potential", "user-service": "unaffected"}
    notif = next(s for s in r["affected_services"] if s["service"] == "notification-service")
    ev = notif["reasons"][0]["evidence"][0]
    assert ev["file"] == "services/notification_service/app/main.py" and "payment_status" in ev["snippet"]
    order = next(s for s in r["affected_services"] if s["service"] == "order-service")
    assert order["reasons"][0]["type"] == "possible" and order["reasons"][0]["evidence"]
    assert rows(r) == {"Payment Service": ("changed", "changed", "high"),
                       "Notification Service": ("direct", "confirmed", "high"),
                       "Order Service": ("direct", "possible", "medium"),
                       "User Service": ("none", "none", "low")}
    assert r["risk"]["level"] == "HIGH" and r["risk"]["score"] >= 60
    assert {c["kind"] for c in r["breaking_changes"]} == {"renamed_response_field"}
    assert [f["function"] for f in r["code_changes"]["functions"]] == ["process_payment"]
    files = {f["path"]: f for f in r["changed_files"]}
    assert "status" in files["services/payment_service/openapi.yaml"]["patch"]


def test_non_breaking_change_is_low(snapshots):
    r = run(snapshots, "add-transaction-description")
    assert not r["breaking_changes"]
    assert set(states(r).values()) == {"changed", "unaffected"}
    assert rows(r)["Order Service"][1] == rows(r)["Notification Service"][1] == "compatible"
    assert r["risk"]["level"] == "LOW" and r["risk"]["score"] < 10
    assert r["tests_by_category"]["integration"]  # regression checks for the dependents


def test_database_column_rename(snapshots):
    r = run(snapshots, "rename-customer-phone-column")
    assert states(r) == {"user-service": "changed", "notification-service": "direct",
                         "order-service": "potential", "payment-service": "unaffected"}
    assert [c["kind"] for c in r["breaking_changes"]] == ["renamed_db_column"]
    notif = next(s for s in r["affected_services"] if s["service"] == "notification-service")
    assert notif["reasons"][0]["evidence"][0]["kind"] == "sql"
    order = next(s for s in r["affected_services"] if s["service"] == "order-service")
    assert "SELECT *" in order["reasons"][0]["evidence"][0]["snippet"]
    factors = {f["factor"]: f["points"] for f in r["risk"]["factors"]}
    assert factors["Schema incompatibility"] == 20 and factors["Breaking API change"] == 0
    assert r["risk"]["level"] == "HIGH"
    after = {c["name"] for c in r["database"]["after"][0]["columns"]}
    assert "phone" in after and "phone_number" not in after


def test_consumer_fixed_in_same_change(snapshots):
    r = run(snapshots, "rename-payment-status-fixed")
    st = states(r)
    assert st["notification-service"] == "changed" and st["order-service"] == "potential"
    assert r["risk"]["level"] == "MEDIUM"


def test_indirect_propagation(tmp_path):
    """Old five-service fixture: Order forwards user_id to Payment, so Payment is indirectly affected."""
    fx = Path(__file__).parent / "fixtures" / "propagation"
    base, head = tmp_path / "base", tmp_path / "head"
    shutil.copytree(fx / "base", base)
    shutil.copytree(fx / "base", head)
    shutil.copytree(fx / "overlay", head, dirs_exist_ok=True)
    changed = [FileChange(p.relative_to(fx / "overlay").as_posix(), "modified") for p in (fx / "overlay").rglob("*") if p.is_file()]
    r = analyze_snapshots(base, head, changed, {})["report"]
    st = states(r)
    assert st["order-service"] == "direct" and st["payment-service"] == "indirect"
    pay = next(s for s in r["affected_services"] if s["service"] == "payment-service")
    assert pay["reasons"][0]["path"] == ["user-service", "order-service", "payment-service"]
    assert pay["reasons"][0]["confidence"] == "inferred"
    assert rows(r)["Payment Service"][:2] == ("indirect", "possible")  # inferred through the path, not seen directly


def test_risk_levels_boundaries():
    assert level_for(0) == "LOW" and level_for(29) == "LOW" and level_for(30) == "MEDIUM"
    assert level_for(59) == "MEDIUM" and level_for(60) == "HIGH" and level_for(100) == "HIGH"
    assert sum(RISK_WEIGHTS[k]["max"] for k in ("breaking_api", "dependents", "schema", "criticality", "missing_tests")) == 100


def test_risk_weights_are_configurable(tmp_path, monkeypatch):
    import json

    from app.engine import risk
    w = tmp_path / "w.json"
    w.write_text(json.dumps({"breaking_api": {"max": 40}, "criticality": {"max": 5}}))
    monkeypatch.setenv("DEPENDENX_RISK_WEIGHTS", str(w))
    weights = risk.load_weights()
    assert weights["breaking_api"]["max"] == 40 and weights["breaking_api"]["possible_only"] == 0.5
    assert weights["criticality"]["max"] == 5 and weights["schema"]["max"] == 20


def test_recommendations_and_explanation(snapshots):
    r = run(snapshots, "rename-payment-status")
    titles = [t["title"] for t in r["recommended_tests"]]
    assert any(t.startswith("Consumer contract test: Notification Service") for t in titles)
    assert set(r["tests_by_category"]) == {"unit", "integration", "contract"}
    assert all(t["reason"] for t in r["recommended_tests"])
    actions = [a["action"] for a in r["corrective_actions"]]
    assert len(actions) == len(set(actions))
    assert any(a.startswith("Keep 'payment_status' as a deprecated alias") for a in actions)
    ai = r["ai"]
    assert ai["source"] == "rule-based" and "Notification Service" in ai["summary"]
    assert ai["disclaimer"]
    db = run(snapshots, "rename-customer-phone-column")
    assert any(t["label"] == "Schema compatibility test" for t in db["tests_by_category"]["contract"])
