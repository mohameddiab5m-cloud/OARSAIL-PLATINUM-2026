import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def _shareholders(path):
    db.initialize(path)
    a=db.save_academy_shareholder({'full_name':'مساهم بائع اختبار','member_type':'مستثمر','share_count':100,'share_value':100,'joined_date':'2026-12-01'},path=path)
    b=db.save_academy_shareholder({'full_name':'مساهم مشتري اختبار','member_type':'شريك','share_count':20,'share_value':100,'joined_date':'2026-12-01'},path=path)
    return a,b


def test_share_transfer_updates_balances_and_keeps_history(tmp_path):
    path=tmp_path/'transfer.sqlite'; a,b=_shareholders(path)
    tid=db.record_shareholder_transfer({'from_shareholder_id':a,'to_shareholder_id':b,'share_count':25,'price_per_share':120,'transfer_date':'2026-12-04','document_no':'TR-1'},path=path)
    rows={r['shareholder_id']:r for r in db.list_academy_shareholders(path=path)}
    assert rows[a]['share_count']==75 and rows[b]['share_count']==45
    hist=db.list_shareholder_transfers(path=path)
    assert hist[0]['transfer_id']==tid and hist[0]['total_value']==3000


def test_share_transfer_cannot_exceed_seller_balance(tmp_path):
    path=tmp_path/'transfer_limit.sqlite'; a,b=_shareholders(path)
    try:
        db.record_shareholder_transfer({'from_shareholder_id':a,'to_shareholder_id':b,'share_count':101,'price_per_share':10,'transfer_date':'2026-12-04'},path=path)
    except ValueError as exc: assert 'رصيد البائع' in str(exc)
    else: raise AssertionError('transfer above seller balance must fail')
    rows={r['shareholder_id']:r for r in db.list_academy_shareholders(path=path)}
    assert rows[a]['share_count']==100 and rows[b]['share_count']==20


def test_capital_contribution_withdrawal_and_approval_history(tmp_path):
    path=tmp_path/'capital.sqlite'; a,_=_shareholders(path)
    mid=db.record_capital_movement({'shareholder_id':a,'movement_type':'CONTRIBUTION','movement_date':'2026-12-04','amount':5000,'payment_method':'تحويل بنكي','document_no':'DEP-9'},path=path)
    assert db.list_capital_movements(path=path)[0]['approval_status']=='PENDING'
    db.set_capital_movement_status(mid,'APPROVED',path=path)
    assert db.list_capital_movements(path=path)[0]['approval_status']=='APPROVED'
    wid=db.record_capital_movement({'shareholder_id':a,'movement_type':'WITHDRAWAL','movement_date':'2026-12-04','amount':700},path=path)
    assert {r['movement_id']:r['movement_type'] for r in db.list_capital_movements(path=path)}[wid]=='WITHDRAWAL'


def test_board_minutes_create_edit_search_and_delete(tmp_path):
    path=tmp_path/'minutes.sqlite'; db.initialize(path)
    mid=db.save_board_meeting({'meeting_no':'BOD-20261204','meeting_date':'2026-12-04','meeting_type':'عادي','chairperson':'رئيس المجلس','attendees':'عضو أ، عضو ب','agenda':'اعتماد الموازنة','resolutions':'اعتماد خطة التشغيل','responsible_person':'المدير المالي','due_date':'2026-12-20','status':'مفتوح'},path=path)
    assert db.list_board_meetings(search='خطة التشغيل',path=path)[0]['meeting_id']==mid
    db.save_board_meeting({'meeting_no':'BOD-20261204','meeting_date':'2026-12-04','resolutions':'تم التنفيذ','status':'منفذ'},meeting_id=mid,path=path)
    assert db.list_board_meetings(path=path)[0]['status']=='منفذ'
    db.delete_board_meeting(mid,path=path)
    assert db.list_board_meetings(path=path)==[]


def test_stage375_ui_and_schema_routes_are_exposed():
    app=(ROOT/'src/app.py').read_text(encoding='utf-8'); database=(ROOT/'src/database.py').read_text(encoding='utf-8')
    for method in ('show_shareholder_transfers','show_capital_movements','show_board_meetings'):
        assert f'def {method}(self):' in app
    for table in ('shareholder_transfers','capital_movements','board_meetings'):
        assert f'CREATE TABLE IF NOT EXISTS {table}' in database
    assert 'APP_STAGE = 406' in app and (ROOT/'VERSION.txt').read_text().strip()=='71.9.181'


def test_share_balance_cannot_be_manually_overwritten_after_transfer_history(tmp_path):
    path=tmp_path/'immutable_shares.sqlite'; a,b=_shareholders(path)
    db.record_shareholder_transfer({'from_shareholder_id':a,'to_shareholder_id':b,'share_count':10,'price_per_share':100,'transfer_date':'2026-12-04'},path=path)
    try:
        db.save_academy_shareholder({'full_name':'مساهم بائع اختبار','member_type':'مستثمر','share_count':999,'share_value':100,'joined_date':'2026-12-01'},shareholder_id=a,path=path)
    except ValueError as exc: assert 'سجل تحويل الملكية' in str(exc)
    else: raise AssertionError('share count must remain traceable after transfer history exists')
