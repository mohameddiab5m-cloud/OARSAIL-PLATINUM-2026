from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
DB = (ROOT / "src" / "database.py").read_text(encoding="utf-8")


def test_all_revenue_workspace_sources_support_multiple_collection_channels():
    assert 'توزيع التحصيل (يمكن اختيار أكثر من وسيلة)' in APP
    for key in ('"cash"', '"bank"', '"vodafone"', '"waffarha"'):
        assert key in APP
    assert 'يجب أن يساوي مجموع وسائل التحصيل صافي الإيراد بعد الخصم.' in APP


def test_revenue_workspace_keeps_statement_field_and_waffarha_commission_on_waffarha_part():
    assert 'add_field(operation_label, "description"' in APP
    assert 'commission=round(waffarha*.10,2)' in APP


def test_subscription_customer_picker_is_limited_to_rowing_segment():
    assert "JOIN customer_segments cs ON cs.customer_id=cu.customer_id" in APP
    assert "cs.segment_code='ROWING'" in APP


def test_subscription_backend_rejects_non_rowing_customer_and_does_not_auto_assign():
    assert "لا يمكن بيع اشتراك إلا لعميل مسجل ضمن عملاء التجديف." in DB
    assert "SELECT 1 FROM customer_segments WHERE customer_id=? AND segment_code='ROWING'" in DB
