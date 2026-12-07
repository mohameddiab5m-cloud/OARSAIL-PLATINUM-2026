from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_kayak_rates_detail_has_whole_operation_delete_action():
    app=(ROOT/'src/app.py').read_text(encoding='utf-8')
    assert 'حذف عملية الكاياك المحددة بالكامل' in app
    assert 'حذف العملية المحددة' in app
    assert 'self.delete_selected_record("REVENUE")' in app
def test_revenue_delete_path_handles_linked_kayak_assignments_and_cash_payouts():
    db=(ROOT/'src/database.py').read_text(encoding='utf-8')
    assert 'DELETE FROM kayak_operation_captains WHERE revenue_id=?' not in db
    assert 'no_reversal=true' in db
    assert '"backup_path":str(backup_path)' in db
