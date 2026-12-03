from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def test_revenue_workspace_queries_match_canonical_customer_and_reservation_schema():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    db = (ROOT / "src" / "database.py").read_text(encoding="utf-8")
    start = app.index("    def revenue_entry_page(")
    end = app.index("    def ", start + 10)
    page = app[start:end]

    customers_schema = db[db.index("CREATE TABLE IF NOT EXISTS customers"):][:500]
    reservations_schema = db[db.index("CREATE TABLE IF NOT EXISTS reservations"):][:900]

    assert "customer_id INTEGER" in customers_schema
    assert "customer_name TEXT" in customers_schema
    assert "is_active" not in customers_schema
    assert "group_name TEXT" in reservations_schema
    assert "entity_name" not in reservations_schema

    assert "SELECT customer_id, customer_name, phone FROM customers" in page
    assert "COALESCE(c.customer_name,r.group_name,'') AS customer_name" in page
    assert "c.is_active" not in page
    assert "r.entity_name" not in page
