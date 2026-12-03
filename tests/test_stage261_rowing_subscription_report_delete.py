from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_monthly_registry_has_selected_subscription_delete_action():
    source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
    start = source.index('def show_monthly_activity_registry')
    end = source.index('\n    def add_boat', start)
    block = source[start:end]
    assert 'حذف الاشتراك المحدد' in block
    assert 'db.delete_subscription_sale(sale_id,self.user["user_id"])' in block
    assert 'require_admin_correction()' in block
    assert 'self.authorize("subscriptions","edit")' in block


def test_subscription_delete_service_is_backup_audited_and_link_aware():
    source = (ROOT / 'src' / 'database.py').read_text(encoding='utf-8')
    start = source.index('def delete_subscription_sale(')
    end = source.index('\ndef delete_financial_source(', start)
    block = source[start:end]
    for expected in (
        'backup_path = create_backup(path)',
        "status='CLOSED'",
        "transaction_type='SUBSCRIPTION'",
        'journal_corrections',
        'DELETE FROM subscription_attendance',
        'DELETE FROM journal_entries',
        'DELETE FROM subscription_sales',
        'audit(c, user_id, "DELETE_WITH_LINKS"',
    ):
        assert expected in block
