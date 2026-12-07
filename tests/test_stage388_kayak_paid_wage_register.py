import sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_paid_kayak_wage_register_shows_voucher_date_captain_and_amount_only():
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'paid.sqlite'; db.initialize(path)
        with db.get_connection(path) as c:
            from security_adapter import create_first_admin
            create_first_admin(c,'admin388','مدير','Stage388#Pass')
            uid=c.execute("SELECT user_id FROM users WHERE username='admin388'").fetchone()[0]
            cid=c.execute("INSERT INTO captains(captain_name) VALUES('كابتن مدفوع')").lastrowid
            pid=c.execute("INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,notes,created_by,payment_account_code) VALUES('2026-12-05',?,'KAYAK_DAILY',90,'صرف نفس اليوم',?,'101')",(cid,uid)).lastrowid
            db.post_journal(c,'2026-12-05','KAYAK_WAGE_SETTLEMENT',pid,'صرف ريت كابتن',[('5101',90,0),('101',0,90)],uid)
            # An accrual-only journal must never appear as a paid voucher.
            db.post_journal(c,'2026-12-05','KAYAK_WAGE_ACCRUAL',999,'استحقاق فقط',[('5101',50,0),('206',0,50)],uid)
        report=db.list_paid_kayak_captain_wages('2026-12-01','2026-12-31',path)
        assert report['count']==1
        row=report['rows'][0]
        assert row['payment_date']=='2026-12-05'
        assert row['captain_name']=='كابتن مدفوع'
        assert row['amount']==90
        assert report['total']==90


def test_paid_kayak_wage_register_filters_by_date_and_rejects_reversed_range():
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'paid.sqlite'; db.initialize(path)
        report=db.list_paid_kayak_captain_wages('2026-12-01','2026-12-31',path)
        assert report['rows']==[] and report['total']==0
        try:
            db.list_paid_kayak_captain_wages('2026-12-31','2026-12-01',path)
        except ValueError:
            pass
        else:
            raise AssertionError('reversed date range must be rejected')
