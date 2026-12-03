from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import database as db


def _owner_and_boat(path):
    owners = db.kayak_owners_list(path, include_inactive=True)
    owner = next(x for x in owners if x["owner_type"] == "EXTERNAL")
    boats = db.kayak_fleet_boats_list(owner["owner_id"], include_inactive=True, path=path)
    assert boats
    return owner, boats[0]


def test_monthly_fleet_days_returns_only_selected_month_not_lifetime_count():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "monthly_days.sqlite"
        db.initialize(path)
        owner, boat = _owner_and_boat(path)
        with db.get_connection(path) as conn:
            activity_id = conn.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' LIMIT 1").fetchone()[0]
            for revenue_date in ("2026-10-15", "2026-11-01", "2026-11-02"):
                conn.execute("INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES(?,?,?,?,?,?)",
                             (revenue_date,activity_id,"إيراد اختبار",100,100,"402"))
        db.record_kayak_boat_operation(
            {"kayak_boat_id": boat["kayak_boat_id"], "operation_date": "2026-10-15"}, None, path
        )
        db.record_kayak_boat_operation(
            {"kayak_boat_id": boat["kayak_boat_id"], "operation_date": "2026-11-01"}, None, path
        )
        db.record_kayak_boat_operation(
            {"kayak_boat_id": boat["kayak_boat_id"], "operation_date": "2026-11-02"}, None, path
        )
        november = db.kayak_fleet_monthly_days("2026-11", None, True, path)
        row = next(x for x in november["boats"] if x["kayak_boat_id"] == boat["kayak_boat_id"])
        assert row["operating_days"] == 2
        assert november["period_start"] == "2026-11-01"
        assert november["period_end"] == "2026-11-30"
        assert november["total_operating_boat_days"] == 2
        october = db.kayak_fleet_monthly_days("2026-10", owner["owner_id"], True, path)
        assert october["total_operating_boat_days"] == 1


def test_monthly_fleet_days_rejects_invalid_month_format():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "invalid_month.sqlite"
        db.initialize(path)
        try:
            db.kayak_fleet_monthly_days("29-11-2026", None, True, path)
        except ValueError as exc:
            assert "YYYY-MM" in str(exc)
        else:
            raise AssertionError("invalid month format must be rejected")


def test_owner_workspace_shows_selected_month_days_and_filters_operation_register():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    block = source[source.index("    def show_kayak_owner_management("):source.index("    def show_kayak_owner_statement(")]
    assert 'owner_month_var=tk.StringVar(value=date.today().strftime("%Y-%m"))' in block
    assert 'db.kayak_fleet_monthly_days(owner_month_var.get(),None,include_inactive=True,path=db.DB_PATH)' in block
    assert 'أيام التشغيل بالشهر المختار' in block
    assert 'إجمالي أيام جميع المراكب' in block
    assert 'db.kayak_boat_operations_list(start_date,end_date,filter_owner_id,path=db.DB_PATH)' in block
    assert 'تسجيل يوم تشغيل جديد' in block
    assert 'إجمالي أيام التشغيل المسجلة (كل الفترات)' not in block


def test_version_metadata_is_consistent_for_stage294():
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
    assert version

    assert 'APP_VERSION = current_app_version()' in app
    assert "APP_STAGE = 369" in app
    assert f'#define MyAppVersion "{version}"' in installer
    assert f'AppVersion={version}' in installer
