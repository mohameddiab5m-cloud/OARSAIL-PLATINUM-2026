from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_kayak_owner_settlement_has_live_due_preview_and_simple_input_guidance():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert "settlement_due_preview_var" in source
    assert "refresh_settlement_preview" in source
    assert "أدخل هذه البيانات فقط (والباقي يُحسب تلقائيًا)" in source
    assert "المستحق التقديري فورًا" in source


def test_live_preview_is_not_an_accounting_approval():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert 'text="احتساب / تحديث المسودة"' in source
    assert 'text="اعتماد وترحيل القيد"' in source
