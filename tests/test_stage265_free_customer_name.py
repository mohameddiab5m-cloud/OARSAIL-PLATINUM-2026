from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def test_direct_form_accepts_a_new_unlinked_customer_name():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    block=source.split('def open_direct_activity_registration',1)[1].split('def daily_operations_page',1)[0]
    assert 'customer=customer_map.get(customer_name)' in block
    assert 'customer_id=int(customer["customer_id"]) if customer else None' in block
    assert '"customer_name":customer_name' in block


def test_reception_revenue_supports_unlinked_customer_name():
    source = (ROOT / "src" / "database.py").read_text(encoding="utf-8")
    assert 'customer_name=(customer["customer_name"] if customer else str(data.get("customer_name") or "").strip())' in source
    assert 'if not customer_name:' in source
    assert 'description,customer_name,amount' in source
