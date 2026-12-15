from app.engine.contracts import BREAKING_KINDS, ChangeCollector, diff_events, diff_openapi, diff_shared_models
from app.engine.pyast import shared_model_fields
from app.engine.scanner import scan_repository

BASE = """openapi: 3.0.3
info: {title: S, version: "1"}
paths:
  /items/{id}:
    get:
      responses:
        "200":
          content:
            application/json:
              schema: {$ref: "#/components/schemas/Item"}
  /items:
    post:
      requestBody:
        content:
          application/json:
            schema:
              type: object
              required: [name]
              properties:
                name: {type: string}
      responses:
        "201": {description: ok}
  /legacy:
    get:
      responses:
        "200": {description: ok}
components:
  schemas:
    Item:
      type: object
      required: [item_id, price]
      properties:
        item_id: {type: integer}
        price: {type: number}
        note: {type: string}
        tags: {type: array, items: {type: string}}
"""


def _diff(new: str):
    col = ChangeCollector()
    diff_openapi("svc", ("openapi.yaml", BASE), ("openapi.yaml", new), col)
    return {(c.kind, c.field or c.element) for c in col.changes}, col.changes


def test_rename_detected_with_lines():
    kinds, changes = _diff(BASE.replace("item_id: {type: integer}", "id: {type: integer}").replace("[item_id, price]", "[id, price]"))
    assert ("renamed_response_field", "item_id") in kinds
    c = next(c for c in changes if c.kind == "renamed_response_field")
    assert c.previous == "item_id" and c.new == "id" and c.breaking
    expected = BASE.splitlines().index("        item_id: {type: integer}") + 1
    assert c.evidence[0].line == expected and c.evidence[0].side == "before"


def test_removed_field_type_change_and_additive():
    new = BASE.replace("        note: {type: string}\n", "").replace("price: {type: number}", "price: {type: string}") \
        .replace("tags: {type: array, items: {type: string}}", "tags: {type: array, items: {type: string}}\n        color: {type: string}")
    kinds, changes = _diff(new)
    assert ("removed_response_field", "note") in kinds
    assert ("changed_field_type", "price") in kinds
    added = next(c for c in changes if c.kind == "added_response_field")
    assert added.field == "color" and not added.breaking


def test_removed_endpoint_and_incompatible_request():
    new = BASE.replace("  /legacy:\n    get:\n      responses:\n        \"200\": {description: ok}\n", "") \
        .replace("required: [name]", "required: [name, sku]").replace("name: {type: string}\n      responses", "name: {type: string}\n                sku: {type: string}\n      responses")
    kinds, _ = _diff(new)
    assert ("removed_endpoint", "GET /legacy") in kinds
    assert any(k == "incompatible_request" for k, _ in kinds)


def test_event_schema_changes(tmp_path):
    for side, field in (("a", "amount"), ("b", "amount_paid")):
        d = tmp_path / side / "events"
        d.mkdir(parents=True)
        (d / "e.yaml").write_text(f"name: paid\nproducer: x\nconsumers: [y]\nschema:\n  properties:\n    order_id: {{type: integer}}\n    {field}: {{type: number}}\n")
    col = ChangeCollector()
    diff_events(scan_repository(tmp_path / "a").events, scan_repository(tmp_path / "b").events, col)
    c = col.changes[0]
    assert c.kind == "renamed_event_field" and c.previous == "amount" and c.new == "amount_paid" and c.kind in BREAKING_KINDS


def test_shared_model_changes():
    base = shared_model_fields("class Money:\n    amount: float\n    currency: str\nclass Gone:\n    x: int\n")
    head = shared_model_fields("class Money:\n    amount: int\n    currency_code: str\n")
    col = ChangeCollector()
    diff_shared_models("shared/models.py", base, head, col)
    kinds = {(c.kind, c.model) for c in col.changes}
    assert ("removed_shared_model", "Gone") in kinds
    assert ("renamed_model_field", "Money") in kinds
    assert ("changed_model_field_type", "Money") in kinds
