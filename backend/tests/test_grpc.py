"""gRPC support, checked on the real Online Boutique code bundled in samples/online-boutique."""
import shutil
from pathlib import Path

import pytest
import yaml

from app.engine.analyzer import analyze_snapshots
from app.engine.dependencies import build_model
from app.engine.gitdiff import FileChange
from app.engine.grpc import parse_proto
from app.engine.scanner import scan_repository

OB = Path(__file__).resolve().parent.parent / "samples" / "online-boutique"


def run(tmp_path: Path, overlay: str) -> dict:
    base, head = tmp_path / "b", tmp_path / "h"
    shutil.copytree(OB / "base", base)
    shutil.copytree(OB / "base", head)
    ov = OB / "overlays" / overlay
    shutil.copytree(ov, head, dirs_exist_ok=True)
    changed = [FileChange(path=p.relative_to(ov).as_posix(), status="M") for p in ov.rglob("*") if p.is_file()]
    return analyze_snapshots(base, head, changed, {})["report"]


def states(report: dict) -> dict:
    return {s["service"]: s["state"] for s in report["affected_services"]}


def test_parse_proto_fields_and_rpcs():
    pf = parse_proto((OB / "base/protos/demo.proto").read_text(), "protos/demo.proto")
    assert pf.messages["Product"].fields["price_usd"].number == 5
    assert pf.messages["Product"].fields["price_usd"].type == "Money"
    assert set(pf.services["CartService"].rpcs) == {"AddItem", "GetCart", "EmptyCart"}


def test_real_architecture_is_found():
    model = build_model(scan_repository(OB / "base"))
    assert len(model.scan.services) == 12
    servers = {k: v.service for k, v in model.grpc.servers.items()}
    assert servers["CartService"] == "cartservice" and servers["AdService"] == "adservice"
    grpc_edges = {(d.provider, d.consumer) for d in model.dependencies if d.type == "grpc"}
    assert ("cartservice", "checkoutservice") in grpc_edges
    assert ("productcatalogservice", "recommendationservice") in grpc_edges
    assert ("paymentservice", "checkoutservice") in grpc_edges
    assert all(d.evidence for d in model.dependencies)


def test_rename_price_usd_hits_frontend_and_checkout_only(tmp_path):
    r = run(tmp_path, "rename-product-price")
    s = states(r)
    assert s["productcatalogservice"] == "changed"
    assert s["frontend"] == "direct" and s["checkoutservice"] == "direct"
    assert s["recommendationservice"] == "unaffected"  # it calls ListProducts but never reads the price
    ev = [e for x in r["affected_services"] if x["service"] == "checkoutservice" for reason in x["reasons"] for e in reason["evidence"]]
    assert any(e["file"] == "src/checkoutservice/main.go" and "GetPriceUsd" in e["snippet"] for e in ev)
    assert r["risk"]["level"] == "HIGH"


def test_added_field_is_low(tmp_path):
    r = run(tmp_path, "add-product-discount")
    assert r["risk"]["level"] == "LOW"
    assert not any(c["breaking"] for c in r["changes"])


def test_removed_rpc_hits_its_callers(tmp_path):
    r = run(tmp_path, "remove-empty-cart")
    s = states(r)
    assert s["frontend"] == "direct" and s["checkoutservice"] == "direct"
    assert r["risk"]["level"] == "HIGH"


def test_rename_with_callers_updated_is_low(tmp_path):
    r = run(tmp_path, "rename-product-price-fixed")
    s = states(r)
    assert "direct" not in s.values()
    assert r["risk"]["level"] == "LOW"


@pytest.mark.parametrize("sc", yaml.safe_load((OB / "scenarios.yaml").read_text())["scenarios"], ids=lambda s: s["overlay"])
def test_scenarios_match_expectations(tmp_path, sc):
    assert run(tmp_path, sc["overlay"])["risk"]["level"] == sc["expected_level"]
