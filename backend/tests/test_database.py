from app.engine.database import DbFacts, _apply_sql, _columns_of, _sql_strings, scan_database
from app.engine.scanner import scan_repository
from conftest import SAMPLES


def test_create_and_alter_table_keep_lines():
    facts = DbFacts()
    _apply_sql("-- users\nCREATE TABLE customers (\n  id SERIAL PRIMARY KEY,\n  phone_number VARCHAR(20),\n  email TEXT\n);\n",
               "001.sql", "user-service", facts)
    t = facts.tables["customers"]
    assert t.owner == "user-service" and set(t.columns) == {"id", "phone_number", "email"}
    assert t.columns["phone_number"].line == 4
    _apply_sql("ALTER TABLE customers RENAME COLUMN phone_number TO phone;\nALTER TABLE customers ADD COLUMN city TEXT;\n"
               "ALTER TABLE customers DROP COLUMN email;\n", "002.sql", "user-service", facts)
    assert set(t.columns) == {"id", "phone", "city"}
    assert facts.renames[0][:3] == ("customers", "phone_number", "phone") and facts.renames[0][4] == 1


def test_query_column_extraction():
    assert _columns_of("SELECT email, phone_number FROM customers WHERE id = %s") == [
        ("customers", ["email", "phone_number", "id"], "select")]
    assert _columns_of("SELECT * FROM customers WHERE id = %s")[0][1][0] == "*"
    ins = _columns_of("INSERT INTO customers (name, email) VALUES (%s, %s)")
    assert ins == [("customers", ["name", "email"], "insert")]
    upd = _columns_of("UPDATE customers SET phone_number = %s WHERE id = %s")
    assert upd[0][0] == "customers" and "phone_number" in upd[0][1]


def test_sql_strings_are_read_with_ast_only():
    src = 'q = "SELECT name FROM customers"\ndef f():\n    return "not sql"\n'
    assert _sql_strings(src) == [("SELECT name FROM customers", 1)]
    assert _sql_strings("this is not python (") == []


def test_sample_schema_and_uses():
    facts = scan_database(scan_repository(SAMPLES / "base"))
    assert set(facts.tables) == {"customers"}
    assert facts.tables["customers"].owner == "user-service"
    uses = {(u.service, tuple(u.columns), u.op) for u in facts.uses}
    assert ("notification-service", ("email", "phone_number", "id"), "select") in uses
    assert any(u.service == "order-service" and u.columns[0] == "*" for u in facts.uses)
    assert all(u.file and u.line > 0 and u.snippet for u in facts.uses)
