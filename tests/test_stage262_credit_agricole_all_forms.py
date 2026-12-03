import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
DB = (ROOT / "src" / "database.py").read_text(encoding="utf-8")


def test_primary_bank_display_is_centralized_and_includes_account_number():
    assert 'def account_display_label(account_code, account_name):' in APP
    assert '102 - بنك كريدي أجريكول مصر | حساب الأكاديمية: 11018180253912' in APP


def test_revenue_collection_and_payment_account_selectors_use_canonical_label():
    assert 'account_display_label(r["account_code"], r["account_name"])' in APP
    assert 'account_display_label("102","بنك كريدي أجريكول مصر")' in APP
    assert '"bank_account_code":("102" if str(v["bank"]).startswith("102 -")' in APP


def test_database_migration_renames_only_account_102_without_reposting():
    assert 'UPDATE accounts SET account_name=? WHERE account_code=\'102\'' in DB
    assert '"بنك كريدي أجريكول مصر"' in DB


def test_app_and_database_python_syntax():
    ast.parse(APP)
    ast.parse(DB)
