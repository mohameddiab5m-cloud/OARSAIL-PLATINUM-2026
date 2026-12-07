import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_shareholder_register_create_edit_and_deactivate(tmp_path):
    path=tmp_path/'shareholders.sqlite'
    db.initialize(path)
    sid=db.save_academy_shareholder({
        'full_name':'مستثمر اختبار 374','member_type':'مستثمر','phone':'01000000000',
        'email':'investor@example.test','share_count':12,'share_value':250,
        'joined_date':'2026-12-04','notes':'اختبار فقط'
    },path=path)
    row=db.list_academy_shareholders(path=path)[0]
    assert row['shareholder_id']==sid
    assert row['total_value']==3000
    db.save_academy_shareholder({
        'full_name':'عضو مجلس اختبار 374','member_type':'عضو مجلس إدارة','share_count':15,
        'share_value':300,'joined_date':'2026-12-04'
    },shareholder_id=sid,path=path)
    row=db.list_academy_shareholders(path=path)[0]
    assert row['full_name']=='عضو مجلس اختبار 374'
    assert row['total_value']==4500
    db.deactivate_academy_shareholder(sid,path=path)
    assert db.list_academy_shareholders(active_only=True,path=path)==[]
    assert db.list_academy_shareholders(path=path)[0]['is_active']==0


def test_shareholder_register_rejects_invalid_share_values(tmp_path):
    path=tmp_path/'shareholders-invalid.sqlite'
    db.initialize(path)
    try:
        db.save_academy_shareholder({'full_name':'مستثمر غير صالح','share_count':-1,'share_value':100},path=path)
    except ValueError as exc:
        assert 'غير' in str(exc) or 'سالبين' in str(exc)
    else:
        raise AssertionError('negative share count must be rejected')


def test_stage374_ui_routes_and_account_404_plan_detail_exist():
    app=(ROOT/'src/app.py').read_text(encoding='utf-8')
    database=(ROOT/'src/database.py').read_text(encoding='utf-8')
    assert 'تقرير أجور الكباتن — الكاياك والتجديف' in app
    assert 'db.captain_wage_period_summary(d1,d2)' in app
    assert 'تفصيل حساب 404 — إيرادات الاشتراكات حسب اسم ونوع الخطة' in app
    assert 'def show_academy_shareholders(self):' in app
    assert 'CREATE TABLE IF NOT EXISTS academy_shareholders' in database
    assert 'APP_STAGE = 406' in app
    assert (ROOT/'VERSION.txt').read_text(encoding='utf-8').strip()=='71.9.181'


def test_all_wages_report_combines_captains_staff_and_factory_expenses_without_merging_sources(tmp_path):
    path=tmp_path/'all-wages.sqlite'
    db.initialize(path)
    staff_id=db.add_staff_member({
        'full_name':'عامل نظافة اختبار','staff_type':'عامل','job_title':'نظافة',
        'wage_type':'شهري','agreed_wage':500,'start_date':'2026-11-01'
    },None,path)
    payroll_id=db.create_staff_payroll({
        'period_from':'2026-11-01','period_to':'2026-11-30','payroll_date':'2026-11-30'
    },None,path)
    line=db.get_staff_payroll_lines(payroll_id,path)[0]
    db.pay_staff_payroll_line({
        'line_id':line['line_id'],'payment_date':'2026-11-30','amount':200,'payment_account_code':'101'
    },None,path)
    db.add_expense({
        'expense_date':'2026-11-29','description':'مصنعية ورشة اختبار',
        'amount':300,'invoice_amount':300,'discount_amount':0,'discount_kind':'NONE',
        'cash_amount':300,'bank_amount':0,'vodafone_amount':0,'other_bank_amount':0,
        'expense_account_code':'5104'
    },None,path)
    report=db.all_wages_period_report('2026-11-01','2026-11-30',path)
    assert len(report['staff'])==1
    assert report['staff'][0]['full_name']=='عامل نظافة اختبار'
    assert report['staff'][0]['net_amount']==500
    assert report['staff'][0]['paid_in_period']==200
    assert report['staff'][0]['remaining_amount']==300
    assert report['totals']['other_labor_expenses']==300


def test_all_wages_report_is_exposed_as_a_dedicated_report_center_item():
    app=(ROOT/'src/app.py').read_text(encoding='utf-8')
    database=(ROOT/'src/database.py').read_text(encoding='utf-8')
    assert 'def show_all_wages_report(self, initial_start=None, initial_end=None):' in app
    assert 'تقرير جميع الأجور والمرتبات والمصنعيات' in app
    assert 'db.all_wages_period_report(d1,d2)' in app
    assert 'def all_wages_period_report(date_from, date_to, path=DB_PATH):' in database
