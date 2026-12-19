"""Any-language support: service discovery, text dependencies, line-level changes and a run that always finishes."""
import os
from pathlib import Path

from app.engine.analyzer import analyze_snapshots
from app.engine.dependencies import build_model
from app.engine.gitdiff import FileChange
from app.engine.polyglot import _defined_name
from app.engine.scanner import scan_repository

FILES = {
    "docker-compose.yml": "services:\n  catalogue:\n    build: ./catalogue\n  cart:\n    build: ./cart\n    depends_on: [catalogue]\n"
                          "  quote:\n    build: ./quote\n  shipping:\n    build: ./shipping\n  email:\n    build: ./email\n  checkout:\n    build: ./checkout\n",
    "catalogue/package.json": "{}",
    "catalogue/server.js": "app.get('/product/:sku', (req, res) => res.json({sku: 1}))\n",
    "cart/package.json": "{}",
    "cart/server.js": "var catalogueHost = process.env.CATALOGUE_HOST || 'catalogue'\nrequest('http://' + catalogueHost + ':8080/product/' + sku)\n",
    "quote/composer.json": "{}",
    "quote/routes.php": "<?php\n$app->post('/getquote', function ($request) { return 1; });\n",
    "shipping/Cargo.toml": "[package]\n",
    "shipping/src/quote.rs": "let addr = std::env::var(\"QUOTE_ADDR\").unwrap();\nclient.post(format!(\"{}/getquote\", addr));\n",
    "email/Gemfile": "source 'x'\n",
    "email/server.rb": "post \"/send_order_confirmation\" do\n  ok\nend\n",
    "checkout/go.mod": "module checkout\n",
    "checkout/order.go": "package main\ntype Order struct {\n  TrackingID string `json:\"tracking_id\"`\n}\nvar u = os.Getenv(\"EMAIL_ADDR\") + \"/send_order_confirmation\"\n",
    "checkout/Logo.png": None,
}


def write(root: Path, changes: dict | None = None) -> None:
    for rel, text in {**FILES, **(changes or {})}.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            p.write_bytes(os.urandom(2000))
        else:
            p.write_text(text)


def run(tmp_path: Path, changes: dict) -> dict:
    write(tmp_path / "b")
    write(tmp_path / "h", changes)
    return analyze_snapshots(tmp_path / "b", tmp_path / "h", [FileChange(path=p, status="modified") for p in changes], {})["report"]


def test_services_and_languages_found(tmp_path):
    write(tmp_path)
    scan = scan_repository(tmp_path)
    assert {k: v.language for k, v in scan.services.items()} == {
        "cart": "javascript", "catalogue": "javascript", "checkout": "go", "email": "ruby", "quote": "php", "shipping": "rust"}
    pairs = {(d.provider, d.consumer) for d in build_model(scan).dependencies}
    assert ("catalogue", "cart") in pairs and ("quote", "shipping") in pairs and ("email", "checkout") in pairs


def test_removed_route_reaches_callers_in_other_languages(tmp_path):
    r = run(tmp_path, {"quote/routes.php": "<?php\n$app->post('/quote', function ($request) { return 1; });\n"})
    assert [c["kind"] for c in r["changes"]] == ["removed_route"]
    s = {a["service"]: a for a in r["affected_services"]}
    assert s["shipping"]["state"] == "direct"
    assert s["shipping"]["reasons"][0]["evidence"][0]["file"] == "shipping/src/quote.rs"


def test_renamed_go_json_field(tmp_path):
    r = run(tmp_path, {"checkout/order.go": FILES["checkout/order.go"].replace('json:"tracking_id"', 'json:"tracking"').replace("TrackingID", "Tracking")})
    assert any(c["kind"] == "renamed_code_field" and c["previous"] == "tracking_id" for c in r["changes"])


def test_analysis_finishes_with_broken_inputs(tmp_path):
    bad = {"docker-compose.yml": "services: [broken: {", "cart/server.js": "\x00\x01 not text", "catalogue/server.js": "app.get('/items/:sku')\n"}
    r = run(tmp_path, bad)
    assert r["risk"]["level"] in ("LOW", "MEDIUM", "HIGH")
    assert r["coverage"]["languages"]


def test_defined_name_patterns():
    assert _defined_name('  PriceUsd *Money `json:"price_usd"`') == "price_usd"
    assert _defined_name("    private String telephone;") == "telephone"
    assert _defined_name("    pub tracking_id: String,") == "tracking_id"
    assert _defined_name("price, err := cs.convert(ctx, p.GetPriceUsd())") is None
