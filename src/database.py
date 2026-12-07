
import sqlite3, hashlib, secrets, shutil, csv, json, re, hmac, os, sys, math
from contextlib import closing
from pathlib import Path
from datetime import datetime, date, timedelta
import calendar

# Keep user data outside Program Files so updates and uninstall never remove it.
# Frozen Windows builds use the current user's LocalAppData. Source mode keeps
# data beside the project to preserve the developer/test workflow.
IS_FROZEN = bool(getattr(sys, "frozen", False))
APP_HOME = (Path(sys.executable).resolve().parent if IS_FROZEN
            else Path(__file__).resolve().parent.parent)
if IS_FROZEN:
    # Clean-start edition uses a NEW isolated profile. The previous live database
    # remains untouched under %LOCALAPPDATA%\OarSailPro and is never imported.
    # This guarantees first launch starts from the verified master-list seed.
    USER_DATA_HOME = Path(os.environ.get("LOCALAPPDATA") or
                          (Path.home() / "AppData" / "Local")) / "OarSailPro_CleanStart_2026"
else:
    USER_DATA_HOME = APP_HOME
DB_DIR = USER_DATA_HOME / "DATA"
BACKUP_DIR = USER_DATA_HOME / "BACKUP"
UPDATE_DIR = USER_DATA_HOME / "UPDATE"
DB_PATH = DB_DIR / "OarSailPro.sqlite"
# Stage 345: accept all calendar dates supported by Python/ISO (year 0001 onward).
# The academy's actual operational start date is not used as an entry restriction.
# Closed accounting periods remain protected independently by accounting_periods.
ACCOUNTING_START_DATE = "0001-01-01"

# First launch: install the clean seed only into the isolated clean-start profile.
# Do not copy legacy databases: they contain the historical transactions the user
# explicitly chose not to carry into the new registration period. The old profile
# remains intact and recoverable at %LOCALAPPDATA%\OarSailPro.
def _install_seed_database():
    if DB_PATH.exists():
        return
    candidates = [
        Path(getattr(__import__("sys"), "_MEIPASS", Path(__file__).resolve().parent.parent)) / "seed" / "OarSailPro.sqlite",
        Path(__file__).resolve().parent.parent / "seed" / "OarSailPro.sqlite",
    ]
    for candidate in candidates:
        if candidate.is_file():
            shutil.copy2(candidate, DB_PATH)
            return
    raise FileNotFoundError("Clean-start seed database was not found; refusing to initialize an unintended database.")

for folder in (DB_DIR, BACKUP_DIR, UPDATE_DIR):
    folder.mkdir(parents=True, exist_ok=True)

DEFAULT_ACCOUNTS = [
    ("101","الصندوق","ASSET"),("102","بنك كريدي أجريكول مصر","ASSET"),
    ("103","بنك آخر","ASSET"),("104","فودافون كاش","ASSET"),
    ("203","ذمم وافرها المدينة","ASSET"),("207","مستحقات أصحاب مراكب الكاياك","LIABILITY"),("208","مستحقات العاملين والموظفين","LIABILITY"),("220","سلف العاملين والكباتن وأعضاء المجلس","ASSET"),("211","ذمم طلبات المدينة","ASSET"),("212","ذمم Tribs المدينة","ASSET"),("213","إيرادات طلبات المعلقة","LIABILITY"),("214","إيرادات Tribs المعلقة","LIABILITY"),("210","دفعات مقدمة من العملاء","LIABILITY"),("205","مستحقات كباتن التجديف","LIABILITY"),("206","مستحقات كباتن الكاياك","LIABILITY"),("204","أعضاء مجلس الإدارة","LIABILITY"),("209","إيرادات وافرها المعلقة","LIABILITY"),
    ("401","إيرادات التجديف","REVENUE"),("402","إيرادات الكاياك","REVENUE"),
    ("403","إيرادات تأجير المراكب","REVENUE"),("404","إيرادات الاشتراكات","REVENUE"),
    ("405","إيرادات وافرها","REVENUE"),("409","إيرادات طلبات","REVENUE"),("410","إيرادات Tribs","REVENUE"),("6201","عمولات منصات التحصيل","EXPENSE"),("406","إيرادات ERGOMETER","REVENUE"),
    ("407","إيرادات SUP","REVENUE"),("408","مردودات الإيرادات","CONTRA_REVENUE"),("411","خصومات مكتسبة من الموردين","REVENUE"),("412","خصومات مسموح بها للعملاء","CONTRA_REVENUE"),
    ("6206","إيرادات أخرى","REVENUE"),("20401","مصطفى العطار","LIABILITY"),("20402","مرسى أبو العباس","LIABILITY"),
    ("20403","زياد يونس","LIABILITY"),("20404","زياد رشاد","LIABILITY"),("20405","عبدالحميد الحنبلي","LIABILITY"),
    ("20406","نهى ناصر","LIABILITY"),("5101","أجور كاياك يومية","EXPENSE"),
    ("5102","أجور تجديف شهرية","EXPENSE"),("5116","تأجير مراكب من الغير","EXPENSE"),("5117","حصة ملاك مراكب الكاياك","EXPENSE"),
    ("6200","مصروفات تشغيلية عامة","EXPENSE"),("6202","أتعاب المحاسب القانوني","EXPENSE"),
    ("5103","رواتب الإدارة والموظفين","EXPENSE"),("5104","أجور العمالة والبحارة والصيانة","EXPENSE"),("5107","بدل انتقالات ومواصلات","EXPENSE"),
    ("5200","مصروفات تشغيل النشاط والصيانة","EXPENSE"),("5300","مصروفات إدارية وعمومية","EXPENSE"),
    ("5400","مصروفات التسويق والإعلان","EXPENSE"),("5500","مصروفات بنكية ورسوم دفع","EXPENSE"),
    ("5600","مصروفات الإهلاك","EXPENSE"),("5700","أتعاب مهنية وقانونية","EXPENSE"),
    ("5800","رسوم حكومية وتراخيص","EXPENSE"),("5900","مصروفات التأمين","EXPENSE"),
    ("6000","مصروفات متنوعة","EXPENSE"),("1501","قوارب وأصول بحرية","ASSET"),
    ("1502","لنشات ومحركات","ASSET"),("1503","معدات وأدوات النشاط","ASSET"),
    ("1504","تحسينات وتجهيزات ثابتة","ASSET")
]
DEFAULT_ACTIVITIES = [
    ("ROWING","401"),("KAYAKING","402"),("ERGOMETER","406"),("LANCH","402"),("SUP","407"),
    ("مصروفات مباشرة",None),("مصروفات غير مباشرة",None),("إيجار مراكب للغير","403"),
    ("إيرادات أخرى","6206"),("ايرادات يوجا","6206"),("إيجار الجيم","6206"),
    ("تحويلات بين الحسابات",None),("مردودات الإيرادات","408")
]
DEFAULT_PLANS = [
    (38,"1 Session Rowing",1,200,1),(52,"4 Session",4,700,30),
    (53,"8 Session",8,1000,30),(54,"8 Session",8,1200,30)
]
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(
 user_id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE, full_name TEXT NOT NULL,
 salt TEXT NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','operator','viewer')),
 is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS accounts(
 account_code TEXT PRIMARY KEY, account_name TEXT NOT NULL, account_type TEXT NOT NULL,
 parent_code TEXT REFERENCES accounts(account_code), is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS activities(
 activity_id INTEGER PRIMARY KEY AUTOINCREMENT, activity_name TEXT NOT NULL UNIQUE,
 revenue_account_code TEXT REFERENCES accounts(account_code), is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS customers(
 customer_id INTEGER PRIMARY KEY AUTOINCREMENT, customer_name TEXT NOT NULL,
 phone TEXT, notes TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS boats(
 boat_id INTEGER PRIMARY KEY AUTOINCREMENT, boat_code TEXT UNIQUE, boat_name TEXT NOT NULL,
 boat_type TEXT, participant_capacity INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'AVAILABLE',
 notes TEXT);
CREATE TABLE IF NOT EXISTS rowing_sessions(
 rowing_session_id INTEGER PRIMARY KEY AUTOINCREMENT, session_date TEXT NOT NULL,
 start_time TEXT NOT NULL, end_time TEXT NOT NULL, duration_minutes INTEGER NOT NULL,
 boat_id INTEGER NOT NULL REFERENCES boats(boat_id), captain_id INTEGER NOT NULL REFERENCES captains(captain_id),
 assistant_captain_id INTEGER REFERENCES captains(captain_id),
 participant_count INTEGER NOT NULL CHECK(participant_count BETWEEN 1 AND 4),
 captain_rate REAL NOT NULL CHECK(captain_rate IN (80,90,100)), status TEXT NOT NULL DEFAULT 'COMPLETED',
 wage_journal_id INTEGER UNIQUE REFERENCES journal_entries(journal_id), notes TEXT,
 created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS rowing_session_participants(
 participant_id INTEGER PRIMARY KEY AUTOINCREMENT,
 rowing_session_id INTEGER NOT NULL REFERENCES rowing_sessions(rowing_session_id) ON DELETE CASCADE,
 customer_id INTEGER REFERENCES customers(customer_id), participant_name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rowing_session_attendance(
 participant_id INTEGER PRIMARY KEY REFERENCES rowing_session_participants(participant_id) ON DELETE CASCADE,
 customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
 subscription_sale_id INTEGER REFERENCES subscription_sales(sale_id),
 attendance_status TEXT NOT NULL DEFAULT 'PRESENT' CHECK(attendance_status IN ('PRESENT','ABSENT')),
 sessions_consumed INTEGER NOT NULL DEFAULT 0 CHECK(sessions_consumed IN (0,1)),
 notes TEXT);
CREATE TABLE IF NOT EXISTS reservations(
 reservation_id INTEGER PRIMARY KEY AUTOINCREMENT, reservation_date TEXT NOT NULL,
 reservation_time TEXT, customer_id INTEGER REFERENCES customers(customer_id),
 activity_id INTEGER REFERENCES activities(activity_id), participants INTEGER NOT NULL,
 total_amount REAL NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'CONFIRMED',
 notes TEXT, created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 booking_type TEXT NOT NULL DEFAULT 'INDIVIDUAL', group_name TEXT, supervisor_name TEXT, contact_phone TEXT,
 booking_day TEXT);
CREATE TABLE IF NOT EXISTS operation_permits(
 permit_id INTEGER PRIMARY KEY AUTOINCREMENT, reservation_id INTEGER NOT NULL UNIQUE REFERENCES reservations(reservation_id),
 operation_date TEXT NOT NULL, participants INTEGER NOT NULL, kayak_count INTEGER NOT NULL DEFAULT 0,
 captain_id INTEGER REFERENCES captains(captain_id), external_boats_count INTEGER NOT NULL DEFAULT 0,
 external_boat_cost REAL NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'OPEN',
 notes TEXT, created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS equipment_inventory(
 equipment_id INTEGER PRIMARY KEY AUTOINCREMENT, equipment_name TEXT NOT NULL UNIQUE,
 quantity REAL NOT NULL DEFAULT 0, unit TEXT, condition_status TEXT DEFAULT 'GOOD', notes TEXT);
CREATE TABLE IF NOT EXISTS captains(
 captain_id INTEGER PRIMARY KEY AUTOINCREMENT, captain_name TEXT NOT NULL,
 phone TEXT, is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS expense_categories(
 category_id INTEGER PRIMARY KEY AUTOINCREMENT, category_name TEXT NOT NULL UNIQUE,
 expense_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 operation_permit_id INTEGER REFERENCES operation_permits(permit_id),
 main_category_id INTEGER, sub_category_id INTEGER, is_transfer INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS revenue_items(
 revenue_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
 item_name TEXT NOT NULL UNIQUE,
 activity_id INTEGER NOT NULL REFERENCES activities(activity_id),
 revenue_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
 created_by INTEGER REFERENCES users(user_id),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_revenue_items_active ON revenue_items(is_active,item_name);
CREATE TABLE IF NOT EXISTS expense_main_categories(
 main_category_id INTEGER PRIMARY KEY, main_category_name TEXT NOT NULL UNIQUE,
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)));
CREATE TABLE IF NOT EXISTS expense_subcategories(
 sub_category_id INTEGER PRIMARY KEY AUTOINCREMENT,
 main_category_id INTEGER NOT NULL REFERENCES expense_main_categories(main_category_id),
 sub_category_name TEXT NOT NULL,
 account_code TEXT REFERENCES accounts(account_code),
 classification TEXT NOT NULL DEFAULT 'EXPENSE' CHECK(classification IN ('EXPENSE','CAPTAIN_WAGE','ASSET','ADVANCE','TRANSFER')),
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
 UNIQUE(main_category_id,sub_category_name));
CREATE INDEX IF NOT EXISTS ix_expense_subcategories_main ON expense_subcategories(main_category_id,is_active,sub_category_name);
CREATE TABLE IF NOT EXISTS subscription_plans(
 plan_id INTEGER PRIMARY KEY, plan_name TEXT NOT NULL, sessions_count INTEGER NOT NULL,
 price REAL NOT NULL, validity_days INTEGER NOT NULL DEFAULT 30, is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS revenues(
 revenue_id INTEGER PRIMARY KEY AUTOINCREMENT, revenue_date TEXT NOT NULL,
 activity_id INTEGER NOT NULL REFERENCES activities(activity_id), description TEXT,
 customer_name TEXT, total_amount REAL NOT NULL CHECK(total_amount>0),
 cash_amount REAL NOT NULL DEFAULT 0, bank_amount REAL NOT NULL DEFAULT 0,
 vodafone_amount REAL NOT NULL DEFAULT 0, waffarha_amount REAL NOT NULL DEFAULT 0,
 revenue_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 reservation_id INTEGER REFERENCES reservations(reservation_id),
 created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 CHECK(cash_amount>=0 AND bank_amount>=0 AND vodafone_amount>=0 AND waffarha_amount>=0),
 CHECK(ABS(total_amount-cash_amount-bank_amount-vodafone_amount-waffarha_amount)<0.011));
CREATE TABLE IF NOT EXISTS boat_rental_revenue_details(
 rental_detail_id INTEGER PRIMARY KEY AUTOINCREMENT,
 revenue_id INTEGER NOT NULL UNIQUE REFERENCES revenues(revenue_id) ON DELETE RESTRICT,
 boat_type TEXT NOT NULL, boat_count INTEGER NOT NULL CHECK(boat_count>0),
 hourly_rate REAL NOT NULL CHECK(hourly_rate>=0), rental_hours REAL NOT NULL CHECK(rental_hours>0),
 rental_start TEXT NOT NULL, rental_end TEXT NOT NULL,
 lessor_name TEXT NOT NULL, lessor_phone TEXT NOT NULL,
 paddles_count INTEGER NOT NULL DEFAULT 0 CHECK(paddles_count>=0),
 life_jackets_count INTEGER NOT NULL DEFAULT 0 CHECK(life_jackets_count>=0),
 rental_cost REAL NOT NULL DEFAULT 0 CHECK(rental_cost>=0),
 notes TEXT, created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_boat_rental_revenue_date ON boat_rental_revenue_details(revenue_id);
CREATE TABLE IF NOT EXISTS boat_rental_expense_details(
 rental_expense_detail_id INTEGER PRIMARY KEY AUTOINCREMENT,
 expense_id INTEGER NOT NULL UNIQUE REFERENCES expenses(expense_id) ON DELETE RESTRICT,
 boat_type TEXT NOT NULL, boat_count INTEGER NOT NULL CHECK(boat_count>0),
 hourly_rate REAL NOT NULL CHECK(hourly_rate>=0), rental_hours REAL NOT NULL CHECK(rental_hours>0),
 rental_start TEXT NOT NULL, rental_end TEXT NOT NULL,
 lessor_name TEXT NOT NULL, lessor_phone TEXT NOT NULL,
 paddles_count INTEGER NOT NULL DEFAULT 0 CHECK(paddles_count>=0),
 life_jackets_count INTEGER NOT NULL DEFAULT 0 CHECK(life_jackets_count>=0),
 rental_cost REAL NOT NULL CHECK(rental_cost>0), notes TEXT,
 created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_boat_rental_expense_date ON boat_rental_expense_details(expense_id);
CREATE TABLE IF NOT EXISTS subscription_sales(
 sale_id INTEGER PRIMARY KEY AUTOINCREMENT, sale_date TEXT NOT NULL,
 plan_id INTEGER NOT NULL REFERENCES subscription_plans(plan_id), customer_name TEXT,
 amount REAL NOT NULL CHECK(amount>0), payment_method TEXT NOT NULL CHECK(payment_method IN ('Cash','Bank')),
 payment_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 sessions_used INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'ACTIVE',
 expiry_date TEXT, created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS subscription_attendance(
 attendance_id INTEGER PRIMARY KEY AUTOINCREMENT, sale_id INTEGER NOT NULL REFERENCES subscription_sales(sale_id),
 attendance_date TEXT NOT NULL, activity_name TEXT, notes TEXT, created_by INTEGER REFERENCES users(user_id));
CREATE TABLE IF NOT EXISTS expenses(
 expense_id INTEGER PRIMARY KEY AUTOINCREMENT, expense_date TEXT NOT NULL,
 activity_id INTEGER REFERENCES activities(activity_id), category_id INTEGER REFERENCES expense_categories(category_id),
 description TEXT NOT NULL, amount REAL NOT NULL CHECK(amount>0),
 cash_amount REAL NOT NULL DEFAULT 0, bank_amount REAL NOT NULL DEFAULT 0,
 vodafone_amount REAL NOT NULL DEFAULT 0, other_bank_amount REAL NOT NULL DEFAULT 0,
 expense_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 main_category_id INTEGER, sub_category_id INTEGER,
 created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 CHECK(cash_amount>=0 AND bank_amount>=0 AND vodafone_amount>=0 AND other_bank_amount>=0),
 CHECK(ABS(amount-cash_amount-bank_amount-vodafone_amount-other_bank_amount)<0.011));
CREATE TABLE IF NOT EXISTS captain_payments(
 payment_id INTEGER PRIMARY KEY AUTOINCREMENT, payment_date TEXT NOT NULL,
 captain_id INTEGER NOT NULL REFERENCES captains(captain_id),
 wage_type TEXT NOT NULL CHECK(wage_type IN ('KAYAK_DAILY','ROWING_MONTHLY')),
 amount REAL NOT NULL CHECK(amount>0), revenue_id INTEGER REFERENCES revenues(revenue_id),
 expense_id INTEGER REFERENCES expenses(expense_id), notes TEXT,
 created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS kayak_operation_captains(
 assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
 revenue_id INTEGER NOT NULL REFERENCES revenues(revenue_id),
 captain_id INTEGER NOT NULL REFERENCES captains(captain_id),
 operation_type TEXT NOT NULL CHECK(operation_type IN ('Yacht Drive','Kayaking Ride')),
 participants INTEGER NOT NULL CHECK(participants>=1),
 rate REAL NOT NULL CHECK(rate>0),
 group_number INTEGER NOT NULL DEFAULT 1 CHECK(group_number BETWEEN 1 AND 6),
 wage_journal_id INTEGER UNIQUE REFERENCES journal_entries(journal_id),
 created_by INTEGER REFERENCES users(user_id),
 created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 assignment_role TEXT NOT NULL DEFAULT 'KAYAK' CHECK(assignment_role IN ('KAYAK','LANCH')),
 UNIQUE(revenue_id,captain_id));
CREATE TABLE IF NOT EXISTS waffarha_collections(
 collection_id INTEGER PRIMARY KEY AUTOINCREMENT, collection_date TEXT NOT NULL,
 revenue_id INTEGER NOT NULL REFERENCES revenues(revenue_id), amount REAL NOT NULL CHECK(amount>0),
 bank_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS refunds(
 refund_id INTEGER PRIMARY KEY AUTOINCREMENT, refund_date TEXT NOT NULL,
 source_type TEXT NOT NULL CHECK(source_type IN ('REVENUE','SUBSCRIPTION')),
 source_id INTEGER NOT NULL, source_revenue_date TEXT,
 amount REAL NOT NULL CHECK(amount>0),
 payment_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 reason TEXT, created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS account_transfers(
 transfer_id INTEGER PRIMARY KEY AUTOINCREMENT, transfer_date TEXT NOT NULL,
 from_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 to_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 amount REAL NOT NULL CHECK(amount>0), description TEXT,
 created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 CHECK(from_account_code<>to_account_code));
CREATE TABLE IF NOT EXISTS fixed_assets(
 asset_id INTEGER PRIMARY KEY AUTOINCREMENT, asset_code TEXT UNIQUE, asset_name TEXT NOT NULL,
 category TEXT, quantity REAL NOT NULL DEFAULT 1, acquisition_date TEXT,
 acquisition_cost REAL, useful_life_months INTEGER, asset_account_code TEXT REFERENCES accounts(account_code),
 depreciation_account_code TEXT REFERENCES accounts(account_code),
 depreciation_expense_account_code TEXT REFERENCES accounts(account_code),
 notes TEXT, is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS custody_items(
 custody_id INTEGER PRIMARY KEY AUTOINCREMENT, item_name TEXT NOT NULL, owner_name TEXT NOT NULL,
 category TEXT, quantity REAL NOT NULL DEFAULT 1 CHECK(quantity>0), received_date TEXT NOT NULL,
 location TEXT, condition TEXT, document_ref TEXT, return_date TEXT, notes TEXT,
 status TEXT NOT NULL DEFAULT 'IN_CUSTODY' CHECK(status IN ('IN_CUSTODY','RETURNED')),
 created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS journal_entries(
 journal_id INTEGER PRIMARY KEY AUTOINCREMENT, journal_date TEXT NOT NULL,
 transaction_type TEXT NOT NULL, reference_id INTEGER, description TEXT NOT NULL,
 is_posted INTEGER NOT NULL DEFAULT 1, created_by INTEGER REFERENCES users(user_id),
 created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS journal_lines(
 line_id INTEGER PRIMARY KEY AUTOINCREMENT, journal_id INTEGER NOT NULL REFERENCES journal_entries(journal_id) ON DELETE CASCADE,
 account_code TEXT NOT NULL REFERENCES accounts(account_code),
 debit REAL NOT NULL DEFAULT 0, credit REAL NOT NULL DEFAULT 0,
 CHECK(debit>=0 AND credit>=0 AND NOT(debit>0 AND credit>0)));
CREATE TABLE IF NOT EXISTS staff_advances(
 advance_id INTEGER PRIMARY KEY AUTOINCREMENT, advance_date TEXT NOT NULL,
 beneficiary_type TEXT NOT NULL, beneficiary_name TEXT NOT NULL,
 amount REAL NOT NULL CHECK(amount>0), payment_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 notes TEXT, created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS staff_advance_repayments(
 repayment_id INTEGER PRIMARY KEY AUTOINCREMENT, advance_id INTEGER NOT NULL REFERENCES staff_advances(advance_id),
 repayment_date TEXT NOT NULL, amount REAL NOT NULL CHECK(amount>0), receipt_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 notes TEXT, created_by INTEGER REFERENCES users(user_id));
CREATE TABLE IF NOT EXISTS gratuities(
 gratuity_id INTEGER PRIMARY KEY AUTOINCREMENT, gratuity_date TEXT NOT NULL,
 beneficiary_type TEXT NOT NULL, beneficiary_name TEXT NOT NULL, service_description TEXT NOT NULL,
 customer_name TEXT, amount REAL NOT NULL CHECK(amount>0), payment_account_code TEXT NOT NULL REFERENCES accounts(account_code),
 notes TEXT, created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS customer_commissions(
 commission_id INTEGER PRIMARY KEY AUTOINCREMENT, commission_date TEXT NOT NULL,
 customer_name TEXT NOT NULL, beneficiary_name TEXT NOT NULL, collected_amount REAL NOT NULL CHECK(collected_amount>0),
 commission_rate REAL NOT NULL CHECK(commission_rate>=0), commission_amount REAL NOT NULL CHECK(commission_amount>=0),
 payment_account_code TEXT NOT NULL REFERENCES accounts(account_code), notes TEXT,
 created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit_log(
 audit_id INTEGER PRIMARY KEY AUTOINCREMENT, event_time TEXT DEFAULT CURRENT_TIMESTAMP,
 user_id INTEGER, action TEXT NOT NULL, object_type TEXT, object_id INTEGER, details TEXT);
CREATE TABLE IF NOT EXISTS app_settings(setting_key TEXT PRIMARY KEY, setting_value TEXT);
CREATE TABLE IF NOT EXISTS configurable_options(
 option_id INTEGER PRIMARY KEY AUTOINCREMENT,
 option_group TEXT NOT NULL,
 option_value TEXT NOT NULL,
 linked_account_code TEXT REFERENCES accounts(account_code),
 is_active INTEGER NOT NULL DEFAULT 1,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(option_group, option_value));
CREATE TABLE IF NOT EXISTS whatsapp_messages(
 message_id INTEGER PRIMARY KEY AUTOINCREMENT,
 recipient_type TEXT NOT NULL CHECK(recipient_type IN ('CUSTOMER','CAPTAIN')),
 recipient_id INTEGER NOT NULL, phone TEXT NOT NULL, message_text TEXT NOT NULL,
 send_mode TEXT NOT NULL CHECK(send_mode IN ('MANUAL','CLOUD_API')),
 status TEXT NOT NULL DEFAULT 'PREPARED', provider_message_id TEXT,
 error_text TEXT, created_by INTEGER REFERENCES users(user_id),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, sent_at TEXT);
CREATE INDEX IF NOT EXISTS ix_whatsapp_messages_created ON whatsapp_messages(created_at DESC);
CREATE TABLE IF NOT EXISTS accounting_periods(
 period_id INTEGER PRIMARY KEY AUTOINCREMENT,
 date_from TEXT NOT NULL, date_to TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('OPEN','CLOSED')) DEFAULT 'OPEN',
 closed_by INTEGER REFERENCES users(user_id), closed_at TEXT,
 reopened_by INTEGER REFERENCES users(user_id), reopened_at TEXT,
 note TEXT, UNIQUE(date_from,date_to), CHECK(date_from<=date_to));
CREATE INDEX IF NOT EXISTS ix_revenues_date ON revenues(revenue_date);
CREATE INDEX IF NOT EXISTS ix_expenses_date ON expenses(expense_date);
CREATE TABLE IF NOT EXISTS journal_corrections(
 correction_id INTEGER PRIMARY KEY AUTOINCREMENT,
 original_journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
 reversal_journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
 correction_reason TEXT NOT NULL,
 created_by INTEGER REFERENCES users(user_id),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK(original_journal_id<>reversal_journal_id));
CREATE INDEX IF NOT EXISTS ix_journal_date ON journal_entries(journal_date);
CREATE INDEX IF NOT EXISTS ix_collections_date ON waffarha_collections(collection_date);
"""

class ClosingConnection(sqlite3.Connection):
    """SQLite connection that always closes after a with-block."""
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if exc_type is None:
                self.commit()
            else:
                self.rollback()
        finally:
            self.close()
        return False


def register_archived_document(data, user_id=None, path=DB_PATH):
    """Register an electronic document and its searchable metadata."""
    name=str(data.get("document_name") or "").strip()
    dtype=str(data.get("document_type") or "").strip()
    file_path=str(data.get("file_path") or "").strip()
    if not name or not dtype or not file_path:
        raise ValueError("اسم المستند ونوعه والملف الإلكتروني بيانات إلزامية.")
    with get_connection(path) as c:
        cur=c.execute("""INSERT INTO archived_documents
          (document_code,document_name,document_type,issuing_party,document_date,expiry_date,department,
           linked_type,linked_id,keywords,notes,file_path,original_file_path,mime_type,page_count,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (data.get("document_code"),name,dtype,data.get("issuing_party"),data.get("document_date"),
           data.get("expiry_date"),data.get("department"),data.get("linked_type"),data.get("linked_id"),
           data.get("keywords"),data.get("notes"),file_path,data.get("original_file_path"),
           data.get("mime_type"),int(data.get("page_count") or 1),user_id))
        document_id=int(cur.lastrowid)
        qc_cols={r[1] for r in c.execute("PRAGMA table_info(document_quality_control)")}
        if qc_cols:
            source=Path(data.get("original_file_path") or file_path)
            digest=None
            size=None
            try:
                digest=hashlib.sha256(source.read_bytes()).hexdigest()
                size=source.stat().st_size
            except OSError:
                pass
            c.execute("""INSERT OR IGNORE INTO document_quality_control
              (document_id,source_filename,source_sha256,source_size_bytes,category_code,program_location,
               source_kind,quality_status,quality_notes)
              VALUES(?,?,?,?,?,?,?,'PENDING_REVIEW',?)""",
              (document_id,source.name,digest,size,data.get("category_code") or "OTHER",
               data.get("program_location") or "الأرشيف العام","USER_UPLOAD",
               "مستند جديد؛ يلزم مراجعة وضوح الصفحات واكتمال البيانات والارتباط قبل الاعتماد."))
            c.execute("""INSERT INTO document_review_history
              (document_id,old_status,new_status,review_notes,reviewer_id)
              VALUES(?,NULL,'PENDING_REVIEW',?,?)""",
              (document_id,"تسجيل أولي؛ المستند لم يعتمد بعد.",user_id))
            if data.get("category_code") or data.get("program_location"):
                module_map={"ASSETS":"fixed_assets","INVENTORY":"fixed_assets","FINANCIAL_REPORTS":"reports",
                            "GOVERNANCE":"settings","SHAREHOLDERS":"settings","CONTRACTS_SITES":"settings","TENDERS":"settings"}
                c.execute("""INSERT OR IGNORE INTO archived_document_links
                  (document_id,module_code,entity_type,entity_id,relation_label,notes,created_by)
                  VALUES(?,?,?,?,?,?,?)""",
                  (document_id,module_map.get(data.get("category_code"),"settings"),
                   data.get("category_code"),None,data.get("program_location") or "الأرشيف العام",
                   "ربط تصنيفي أولي؛ يراجع مدير النظام دقة الارتباط.",user_id))
        return document_id

def search_archived_documents(term="", document_type=None, path=DB_PATH):
    term=f"%{str(term or '').strip()}%"
    with get_connection(path) as c:
        rows=c.execute("""SELECT * FROM archived_documents WHERE is_archived=0
          AND (?='%%' OR document_name LIKE ? OR document_code LIKE ? OR issuing_party LIKE ? OR keywords LIKE ? OR notes LIKE ?)
          AND (? IS NULL OR document_type=?) ORDER BY document_date DESC,document_id DESC""",
          (term,term,term,term,term,term,document_type,document_type)).fetchall()
        return [dict(r) for r in rows]

def archive_document(document_id, reason, user_id=None, path=DB_PATH):
    reason=str(reason or "").strip()
    if not reason: raise ValueError("اكتب سبب الأرشفة/الإلغاء.")
    with get_connection(path) as c:
        cur=c.execute("UPDATE archived_documents SET is_archived=1,archived_at=CURRENT_TIMESTAMP,archive_reason=? WHERE document_id=? AND is_archived=0",(reason,int(document_id)))
        if not cur.rowcount: raise ValueError("المستند غير موجود أو مؤرشف بالفعل.")

def _seed_reference_document_archive(c):
    """Copy supplied source documents into the user's archive and register QC metadata once."""
    bundle_root=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent.parent))
    source_dir=bundle_root/"docs"/"source_archive"
    manifest_path=bundle_root/"docs"/"source_archive_manifest.json"
    if not manifest_path.is_file():
        return
    try:
        manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError,ValueError):
        return
    target_dir=USER_DATA_HOME/"ARCHIVE"/"SOURCE_DOCUMENTS"
    target_dir.mkdir(parents=True,exist_ok=True)
    for item in manifest:
        filename=str(item.get("source_filename") or "").strip()
        source=source_dir/filename
        if not filename or not source.is_file():
            continue
        code=str(item.get("document_code") or "").strip()
        if not code:
            continue
        existing=c.execute("SELECT document_id FROM archived_documents WHERE document_code=?",(code,)).fetchone()
        if existing:
            continue
        digest=hashlib.sha256(source.read_bytes()).hexdigest()
        destination=target_dir/filename
        if not destination.exists():
            shutil.copy2(source,destination)
        mime=(__import__("mimetypes").guess_type(filename)[0] or "application/octet-stream")
        original_path=str(destination)
        derived_from=item.get("derived_from")
        original_row=None
        if derived_from:
            original_row=c.execute("SELECT document_id,file_path FROM archived_documents WHERE document_code=?",(derived_from,)).fetchone()
            if original_row:
                original_path=str(original_row["file_path"])
        cur=c.execute("""INSERT INTO archived_documents
          (document_code,document_name,document_type,issuing_party,document_date,department,
           keywords,notes,file_path,original_file_path,mime_type,page_count,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,NULL)""",
          (code,item.get("document_name") or filename,item.get("document_type") or "مستند",
           item.get("issuing_party"),item.get("document_date"),item.get("category_code"),
           " ".join([str(item.get("category_code") or ""),str(item.get("program_location") or ""),filename]),
           item.get("quality_notes"),str(destination),original_path,mime,int(item.get("page_count") or 1)))
        document_id=int(cur.lastrowid)
        c.execute("""INSERT INTO document_quality_control
          (document_id,source_filename,source_sha256,source_size_bytes,category_code,program_location,
           source_kind,quality_status,quality_notes)
          VALUES(?,?,?,?,?,?,? ,?,?)""",
          (document_id,filename,digest,destination.stat().st_size,item.get("category_code") or "OTHER",
           item.get("program_location") or "الأرشيف العام",item.get("source_kind") or "SUPPLIED_SOURCE",
           item.get("quality_status") or "PENDING_REVIEW",item.get("quality_notes") or "يلزم فحص المصدر قبل الاعتماد."))
        c.execute("""INSERT INTO document_review_history
          (document_id,old_status,new_status,review_notes,reviewer_id)
          VALUES(?,NULL,?,?,NULL)""",
          (document_id,item.get("quality_status") or "PENDING_REVIEW","إدخال أولي من المستند المرسل؛ لم يتم اعتماده نهائياً."))
        module_map={
          "ASSETS":"fixed_assets","INVENTORY":"fixed_assets","COMPANY_LEGAL":"settings",
          "GOVERNANCE":"settings","SHAREHOLDERS":"settings","CONTRACTS_SITES":"settings",
          "TENDERS":"settings","FINANCIAL_REPORTS":"reports","SOFTWARE_QA":"settings",
          "SOURCE_SUPPORT":"settings"
        }
        module=module_map.get(item.get("category_code"),"settings")
        c.execute("""INSERT OR IGNORE INTO archived_document_links
          (document_id,module_code,entity_type,entity_id,relation_label,notes)
          VALUES(?,?,?,?,?,?)""",
          (document_id,module,item.get("category_code"),None,
           item.get("program_location") or "الأرشيف العام",
           "ربط تصنيفي مبدئي؛ يلزم اختيار السجل التفصيلي عند وجود رقم أصل/عقد/مساهم."))
        if original_row:
            c.execute("""INSERT OR IGNORE INTO archived_document_links
              (document_id,module_code,entity_type,entity_id,relation_label,notes)
              VALUES(?,?,?,?,?,?)""",
              (document_id,module,"DERIVED_FROM",int(original_row["document_id"]),
               "نسخة محسنة مشتقة من المستند الأصلي","الأصل محفوظ دون تعديل؛ هذه نسخة عرض محسنة فقط."))


def _seed_corporate_governance_records(c):
    """Import the supplied company/shareholder/board attendance facts once, without treating attendance as a legal appointment."""
    bundle_root=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent.parent))
    seed_path=bundle_root/"docs"/"corporate_governance_seed.json"
    if not seed_path.is_file():
        return
    try:
        seed=json.loads(seed_path.read_text(encoding="utf-8"))
    except (OSError,ValueError):
        return
    c.executescript("""
      CREATE TABLE IF NOT EXISTS company_legal_profile(
        profile_id INTEGER PRIMARY KEY CHECK(profile_id=1),
        company_name TEXT NOT NULL, legal_form TEXT, governing_law TEXT,
        commercial_register TEXT, authorized_capital REAL, issued_capital REAL,
        paid_capital REAL, source_document_code TEXT, source_date TEXT,
        verification_status TEXT NOT NULL DEFAULT 'PENDING_VERIFICATION',
        notes TEXT, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
      );
      CREATE TABLE IF NOT EXISTS board_position_history(
        board_history_id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_key TEXT NOT NULL UNIQUE, full_name TEXT NOT NULL,
        position_title TEXT NOT NULL, position_code TEXT NOT NULL,
        source_attendance_date TEXT, effective_from TEXT, effective_to TEXT,
        decision_date TEXT, decision_document_code TEXT,
        source_document_code TEXT, verification_status TEXT NOT NULL DEFAULT 'PENDING_VERIFICATION',
        notes TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
      );
      CREATE INDEX IF NOT EXISTS ix_board_position_history_name
        ON board_position_history(full_name,source_attendance_date);
      CREATE INDEX IF NOT EXISTS ix_board_position_history_dates
        ON board_position_history(effective_from,effective_to);
    """)
    shareholder_cols={r[1] for r in c.execute("PRAGMA table_info(academy_shareholders)")}
    for col,definition in {
      "source_key":"TEXT", "source_document_code":"TEXT", "source_date":"TEXT",
      "source_status":"TEXT NOT NULL DEFAULT 'PENDING_RECONCILIATION'"
    }.items():
      if col not in shareholder_cols:
        c.execute(f"ALTER TABLE academy_shareholders ADD COLUMN {col} {definition}")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_academy_shareholders_source_key ON academy_shareholders(source_key) WHERE source_key IS NOT NULL")
    company=seed.get("company") or {}
    c.execute("""INSERT INTO company_legal_profile
      (profile_id,company_name,legal_form,governing_law,commercial_register,authorized_capital,
       issued_capital,paid_capital,source_document_code,source_date,verification_status,notes)
      VALUES(1,?,?,?,?,?,?,?,?,?,'PENDING_VERIFICATION',?)
      ON CONFLICT(profile_id) DO NOTHING""",
      (company.get("name") or "شركة أكوا لودو للرياضة Aqua Ludo",company.get("legal_form"),
       company.get("law"),company.get("commercial_register"),company.get("authorized_capital"),
       company.get("issued_capital"),company.get("paid_capital"),"SRC-CORP-SHAREHOLDER-DATA",
       seed.get("source_date"),"بيانات مستخرجة من المستندات المرسلة؛ يلزم التحقق من آخر سجل تجاري وعقد تأسيس ساري. لا تنشئ هذه البيانات قيد رأس مال."))
    source_date=str(seed.get("source_date") or "2026-07-18")
    shareholder_doc="SRC-SHAREHOLDERS-20260718-ORIG"
    for item in seed.get("shareholders",[]):
      row_no=int(item.get("row_no") or 0)
      source_key=f"SHAREHOLDER-ATTENDANCE-{source_date}-{row_no:03d}"
      name=str(item.get("full_name") or "").strip()
      if not name: continue
      c.execute("""INSERT OR IGNORE INTO academy_shareholders
        (full_name,member_type,share_count,share_value,joined_date,is_active,notes,source_key,source_document_code,source_date,source_status)
        VALUES(?,'مستثمر',?,0,NULL,1,?,?,?,?,?)""",
        (name,int(item.get("share_count") or 0),
         "مستورد من كشف حضور المساهمين؛ سعر السهم غير محدد بالمستند. لا يمثل هذا الاستيراد إثباتاً للملكية الحالية أو قيداً مالياً.",
         source_key,shareholder_doc,source_date,"PENDING_RECONCILIATION"))
    board_doc="SRC-BOARD-20260718-ORIG"
    for item in seed.get("board_attendance",[]):
      row_no=int(item.get("row_no") or 0)
      name=str(item.get("full_name") or "").strip()
      title=str(item.get("position_as_stated") or "عضو مجلس إدارة").strip()
      if not name: continue
      positions=[]
      if "رئيس مجلس الإدارة" in title:
        positions.append(("CHAIRPERSON","رئيس مجلس الإدارة"))
      if "عضو منتدب" in title:
        positions.append(("MANAGING_DIRECTOR","العضو المنتدب"))
      if not positions:
        positions.append(("BOARD_MEMBER",title or "عضو مجلس إدارة"))
      for code,position_title in positions:
        source_key=f"BOARD-ATTENDANCE-{source_date}-{row_no:03d}-{code}"
        c.execute("""INSERT OR IGNORE INTO board_position_history
          (source_key,full_name,position_title,position_code,source_attendance_date,
           effective_from,effective_to,decision_date,decision_document_code,source_document_code,
           verification_status,notes)
          VALUES(?,?,?,?,?,NULL,NULL,NULL,NULL,?,'PENDING_VERIFICATION',?)""",
          (source_key,name,position_title,code,source_date,board_doc,
           "صفة واردة في كشف حضور بتاريخ 18/07/2026 فقط؛ لا تعتبر تاريخ بداية تعيين أو دليلاً على استمرار المنصب. يلزم قرار تشكيل/تعيين لإثبات تاريخ السريان."))
    # Link governance source documents to the imported master records without forcing name matching.
    doc_rows={r[0]:r[1] for r in c.execute("SELECT document_code,document_id FROM archived_documents WHERE document_code IN (?,?,?)",
      (shareholder_doc,board_doc,"SRC-CORP-SHAREHOLDER-DATA")).fetchall()}
    for row in c.execute("SELECT shareholder_id,source_key FROM academy_shareholders WHERE source_key IS NOT NULL").fetchall():
      doc_id=doc_rows.get(shareholder_doc)
      if doc_id:
        c.execute("INSERT OR IGNORE INTO archived_document_links(document_id,module_code,entity_type,entity_id,relation_label,notes) VALUES(?,?,?,?,?,?)",
          (doc_id,"settings","SHAREHOLDER",int(row[0]),"كشف حضور المساهمين – سجل مساهم مستورد","ربط بمصدر الكشف؛ يلزم مطابقة الاسم والملكية الحالية قبل الاعتماد."))
    for row in c.execute("SELECT board_history_id,source_key FROM board_position_history").fetchall():
      doc_id=doc_rows.get(board_doc)
      if doc_id:
        c.execute("INSERT OR IGNORE INTO archived_document_links(document_id,module_code,entity_type,entity_id,relation_label,notes) VALUES(?,?,?,?,?,?)",
          (doc_id,"settings","BOARD_POSITION_HISTORY",int(row[0]),"كشف حضور المجلس – سجل صفة واردة","كشف حضور تاريخي؛ لا يثبت قرار التعيين أو استمرار المنصب."))
    if doc_rows.get("SRC-CORP-SHAREHOLDER-DATA"):
      c.execute("INSERT OR IGNORE INTO archived_document_links(document_id,module_code,entity_type,entity_id,relation_label,notes) VALUES(?,?,?,?,?,?)",
        (doc_rows["SRC-CORP-SHAREHOLDER-DATA"],"settings","COMPANY_PROFILE",1,"بيانات الشركة والمساهمين – مصدر منظم","نسخة منظمة مشتقة؛ المرجع الأصلي هو المستندات الرسمية المرفقة."))


def list_document_quality_register(term="", category=None, status=None, path=DB_PATH):
    term=f"%{str(term or '').strip()}%"
    with get_connection(path) as c:
        rows=c.execute("""SELECT d.*,q.source_filename,q.source_sha256,q.category_code,
          q.program_location,q.source_kind,q.quality_status,q.quality_notes,q.reviewed_at
          FROM archived_documents d JOIN document_quality_control q USING(document_id)
          WHERE d.is_archived=0
            AND (?='%%' OR d.document_name LIKE ? OR d.document_code LIKE ? OR
                 q.source_filename LIKE ? OR d.issuing_party LIKE ? OR d.keywords LIKE ? OR q.quality_notes LIKE ?)
            AND (? IS NULL OR q.category_code=?)
            AND (? IS NULL OR q.quality_status=?)
          ORDER BY q.category_code,d.document_date DESC,d.document_id""",
          (term,term,term,term,term,term,term,category,category,status,status)).fetchall()
        return [dict(r) for r in rows]


def update_document_quality_status(document_id, new_status, review_notes, user_id=None, path=DB_PATH):
    allowed={"PENDING_REVIEW","PENDING_VERIFICATION","PENDING_RECONCILIATION","DRAFT_REVIEW",
             "DERIVED_REVIEW","NEEDS_INFO","APPROVED","REJECTED","MISSING_FILE","HASH_MISMATCH"}
    status=str(new_status or "").strip().upper()
    notes=str(review_notes or "").strip()
    if status not in allowed:
        raise ValueError("حالة مراجعة المستند غير صحيحة.")
    if not notes:
        raise ValueError("اكتب نتيجة المراجعة أو سبب تغيير الحالة.")
    with get_connection(path) as c:
        row=c.execute("SELECT quality_status FROM document_quality_control WHERE document_id=?",(int(document_id),)).fetchone()
        if not row:
            raise ValueError("سجل ضبط الجودة غير موجود.")
        old=row[0]
        c.execute("""UPDATE document_quality_control SET quality_status=?,quality_notes=?,
          reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP WHERE document_id=?""",
          (status,notes,user_id,int(document_id)))
        c.execute("""INSERT INTO document_review_history
          (document_id,old_status,new_status,review_notes,reviewer_id)
          VALUES(?,?,?,?,?)""",(int(document_id),old,status,notes,user_id))
        audit(c,user_id,"DOCUMENT_QC_STATUS", "archived_documents",int(document_id),
              f"{old} -> {status}: {notes}")


def link_archived_document(document_id, module_code, relation_label, entity_type=None,
                           entity_id=None, notes="", user_id=None, path=DB_PATH):
    module=str(module_code or "").strip()
    label=str(relation_label or "").strip()
    if not module or not label:
        raise ValueError("وحدة البرنامج واسم علاقة المستند مطلوبان.")
    with get_connection(path) as c:
        c.execute("""INSERT OR IGNORE INTO archived_document_links
          (document_id,module_code,entity_type,entity_id,relation_label,notes,created_by)
          VALUES(?,?,?,?,?,?,?)""",
          (int(document_id),module,entity_type,entity_id,label,str(notes or "").strip(),user_id))


def verify_archived_document_integrity(document_id, path=DB_PATH):
    with get_connection(path) as c:
        row=c.execute("""SELECT d.file_path,q.source_sha256 FROM archived_documents d
          JOIN document_quality_control q USING(document_id) WHERE d.document_id=?""",
          (int(document_id),)).fetchone()
        if not row:
            raise ValueError("المستند غير موجود.")
        target=Path(row[0])
        if not target.is_file():
            return {"ok":False,"status":"MISSING_FILE","message":"الملف غير موجود في الأرشيف."}
        digest=hashlib.sha256(target.read_bytes()).hexdigest()
        if row[1] and digest!=row[1]:
            return {"ok":False,"status":"HASH_MISMATCH","message":"بصمة الملف لا تطابق النسخة المسجلة."}
        return {"ok":True,"status":"OK","message":"الملف موجود وبصمته سليمة."}


def get_connection(path=DB_PATH):
    con=sqlite3.connect(path, factory=ClosingConnection)
    con.row_factory=sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=5000")
    return con

def make_password(password, salt=None):
    salt=salt or secrets.token_hex(16)
    digest=hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),bytes.fromhex(salt),300000).hex()
    return salt,digest

def verify_password(password,salt,digest):
    return hmac.compare_digest(make_password(password,salt)[1],digest)

def initialize(path=DB_PATH):
    if Path(path) == DB_PATH:
        _install_seed_database()
    with get_connection(path) as c:
        c.executescript(SCHEMA)
        c.executescript("""
        CREATE TABLE IF NOT EXISTS equipment_incidents (
          incident_id INTEGER PRIMARY KEY AUTOINCREMENT,
          incident_date TEXT NOT NULL, party_name TEXT NOT NULL, party_type TEXT NOT NULL DEFAULT 'CUSTOMER',
          activity_name TEXT, incident_type TEXT NOT NULL, item_type TEXT NOT NULL,
          asset_id INTEGER REFERENCES fixed_assets(asset_id), equipment_id INTEGER REFERENCES equipment_inventory(equipment_id),
          item_name TEXT NOT NULL, quantity REAL NOT NULL DEFAULT 1 CHECK(quantity>0),
          unit_cost REAL, carrying_value REAL, compensation_due REAL NOT NULL DEFAULT 0 CHECK(compensation_due>=0),
          compensation_received REAL NOT NULL DEFAULT 0 CHECK(compensation_received>=0),
          receipt_date TEXT, receipt_method TEXT, description TEXT NOT NULL,
          accounting_status TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
          approval_status TEXT NOT NULL DEFAULT 'DRAFT', notes TEXT, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT
        );
        CREATE INDEX IF NOT EXISTS ix_equipment_incidents_date ON equipment_incidents(incident_date);
        CREATE INDEX IF NOT EXISTS ix_equipment_incidents_item ON equipment_incidents(asset_id,equipment_id);
        CREATE INDEX IF NOT EXISTS ix_equipment_incidents_party ON equipment_incidents(party_name);
        CREATE TABLE IF NOT EXISTS archived_documents (
          document_id INTEGER PRIMARY KEY AUTOINCREMENT,
          document_code TEXT UNIQUE, document_name TEXT NOT NULL, document_type TEXT NOT NULL,
          issuing_party TEXT, document_date TEXT, expiry_date TEXT, department TEXT,
          linked_type TEXT, linked_id INTEGER, keywords TEXT, notes TEXT,
          file_path TEXT NOT NULL, original_file_path TEXT, mime_type TEXT,
          page_count INTEGER NOT NULL DEFAULT 1, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, is_archived INTEGER NOT NULL DEFAULT 0,
          archived_at TEXT, archive_reason TEXT
        );
        CREATE INDEX IF NOT EXISTS ix_archived_documents_date ON archived_documents(document_date);
        CREATE INDEX IF NOT EXISTS ix_archived_documents_type ON archived_documents(document_type);
        CREATE INDEX IF NOT EXISTS ix_archived_documents_link ON archived_documents(linked_type,linked_id);
        CREATE TABLE IF NOT EXISTS document_quality_control (
          document_id INTEGER PRIMARY KEY REFERENCES archived_documents(document_id),
          source_filename TEXT NOT NULL,
          source_sha256 TEXT,
          source_size_bytes INTEGER,
          category_code TEXT NOT NULL DEFAULT 'OTHER',
          program_location TEXT NOT NULL DEFAULT 'الأرشيف العام',
          source_kind TEXT NOT NULL DEFAULT 'USER_UPLOAD',
          quality_status TEXT NOT NULL DEFAULT 'PENDING_REVIEW'
            CHECK(quality_status IN ('PENDING_REVIEW','PENDING_VERIFICATION','PENDING_RECONCILIATION',
              'DRAFT_REVIEW','DERIVED_REVIEW','NEEDS_INFO','APPROVED','REJECTED','MISSING_FILE','HASH_MISMATCH')),
          quality_notes TEXT,
          reviewed_by INTEGER REFERENCES users(user_id),
          reviewed_at TEXT,
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_document_qc_category ON document_quality_control(category_code,quality_status);
        CREATE TABLE IF NOT EXISTS document_review_history (
          review_id INTEGER PRIMARY KEY AUTOINCREMENT,
          document_id INTEGER NOT NULL REFERENCES archived_documents(document_id),
          old_status TEXT, new_status TEXT NOT NULL, review_notes TEXT,
          reviewer_id INTEGER REFERENCES users(user_id),
          reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_document_review_history_doc
          ON document_review_history(document_id,reviewed_at);
        CREATE TRIGGER IF NOT EXISTS trg_document_review_history_no_update
          BEFORE UPDATE ON document_review_history
          BEGIN SELECT RAISE(ABORT,'Document review history is append-only'); END;
        CREATE TRIGGER IF NOT EXISTS trg_document_review_history_no_delete
          BEFORE DELETE ON document_review_history
          BEGIN SELECT RAISE(ABORT,'Document review history cannot be deleted'); END;
        CREATE TABLE IF NOT EXISTS archived_document_links (
          link_id INTEGER PRIMARY KEY AUTOINCREMENT,
          document_id INTEGER NOT NULL REFERENCES archived_documents(document_id),
          module_code TEXT NOT NULL,
          entity_type TEXT,
          entity_id INTEGER,
          relation_label TEXT NOT NULL,
          notes TEXT,
          created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(document_id,module_code,entity_type,entity_id,relation_label)
        );
        """)
        if Path(path) == DB_PATH:
            _seed_reference_document_archive(c)
        # Stage399: system ledger accounts remain available to posting but are
        # hidden from the administrator's manually maintained account directory.
        account_columns={row[1] for row in c.execute("PRAGMA table_info(accounts)")}
        if "system_managed" not in account_columns:
            c.execute("ALTER TABLE accounts ADD COLUMN system_managed INTEGER NOT NULL DEFAULT 0")
        system_codes=[str(row[0]) for row in DEFAULT_ACCOUNTS]
        system_codes += ["208","411","412","5105","5106","5107","5300","6210","6211"]
        c.executemany("UPDATE accounts SET system_managed=1 WHERE account_code=?",
                      [(code,) for code in sorted(set(system_codes))])

        # Stage398: financial-source cancellation is soft-only. Keep source rows,
        # original journal headers/lines and operational children for audit history.
        for table in ("revenues", "expenses"):
            existing={r[1] for r in c.execute(f"PRAGMA table_info({table})")}
            for col,definition in {
                "is_cancelled":"INTEGER NOT NULL DEFAULT 0 CHECK(is_cancelled IN (0,1))",
                "cancelled_at":"TEXT", "cancellation_reason":"TEXT",
                "cancelled_by":"INTEGER REFERENCES users(user_id)"
            }.items():
                if col not in existing:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS subscription_sale_cancellations (
          cancellation_id INTEGER PRIMARY KEY AUTOINCREMENT,
          sale_id INTEGER NOT NULL UNIQUE REFERENCES subscription_sales(sale_id),
          cancellation_date TEXT NOT NULL, reason TEXT NOT NULL,
          original_journal_ids TEXT NOT NULL DEFAULT '[]',
          created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        # Stage385: immutable source cancellation register; created for every database at startup.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS financial_source_cancellations (
          cancellation_id INTEGER PRIMARY KEY AUTOINCREMENT,
          source_type TEXT NOT NULL, source_id INTEGER NOT NULL,
          reversal_date TEXT NOT NULL, reason TEXT NOT NULL,
          reversal_journals TEXT NOT NULL, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(source_type,source_id));
        CREATE INDEX IF NOT EXISTS ix_financial_source_cancellations_source
          ON financial_source_cancellations(source_type,source_id);
        """)
        # Stage334: canonical captain identities with spelling aliases; history remains intact.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS captain_aliases(
          alias_captain_id INTEGER PRIMARY KEY REFERENCES captains(captain_id),
          canonical_captain_id INTEGER NOT NULL REFERENCES captains(captain_id),
          alias_name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          CHECK(alias_captain_id<>canonical_captain_id));
        CREATE INDEX IF NOT EXISTS ix_captain_alias_canonical ON captain_aliases(canonical_captain_id);
        """)
        captain_alias_groups={
          "عمر الجيوشي":("عمر الجيوش","عمر الجيوشى"),
          "حمزة احمد":("حزة احمد","حزة أحمد","خكزة احمد","خكزة أحمد","حكزة احمد","حكزة أحمد","حمزه احمد","حمزة أحمد"),
        }
        for canonical_name,alias_names in captain_alias_groups.items():
            canonical=c.execute("SELECT captain_id FROM captains WHERE TRIM(captain_name)=? ORDER BY captain_id LIMIT 1",(canonical_name,)).fetchone()
            found=[]
            for alias_name in alias_names:
                row=c.execute("SELECT captain_id FROM captains WHERE TRIM(captain_name)=? ORDER BY captain_id LIMIT 1",(alias_name,)).fetchone()
                if row: found.append((int(row[0]),alias_name))
            if canonical is None and found:
                canonical_id,first_alias=found.pop(0)
                c.execute("UPDATE captains SET captain_name=? WHERE captain_id=?",(canonical_name,canonical_id))
            elif canonical is not None:
                canonical_id=int(canonical[0])
            else:
                continue
            for alias_id,alias_name in found:
                if alias_id!=canonical_id:
                    c.execute("INSERT OR IGNORE INTO captain_aliases(alias_captain_id,canonical_captain_id,alias_name) VALUES(?,?,?)",(alias_id,canonical_id,alias_name))
        # Stage303: staff register, additive and safe for existing operating data.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS staff_members(
          staff_id INTEGER PRIMARY KEY AUTOINCREMENT,
          full_name TEXT NOT NULL,
          staff_type TEXT NOT NULL CHECK(staff_type IN ('موظف','عامل','فني','عمالة مؤقتة','عامل يومية','أخرى')),
          job_title TEXT NOT NULL,
          wage_type TEXT NOT NULL CHECK(wage_type IN ('شهري','يومي','حسب المهمة')),
          agreed_wage REAL NOT NULL DEFAULT 0 CHECK(agreed_wage>=0),
          phone TEXT, start_date TEXT, active INTEGER NOT NULL DEFAULT 1,
          notes TEXT, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_staff_members_name ON staff_members(full_name);
        CREATE TABLE IF NOT EXISTS staff_attendance(
          attendance_id INTEGER PRIMARY KEY AUTOINCREMENT, staff_id INTEGER NOT NULL REFERENCES staff_members(staff_id),
          attendance_date TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('حاضر','غائب','إجازة','مأمورية')),
          check_in TEXT, check_out TEXT, overtime_hours REAL NOT NULL DEFAULT 0 CHECK(overtime_hours>=0),
          notes TEXT, created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(staff_id,attendance_date));
        CREATE INDEX IF NOT EXISTS ix_staff_attendance_date ON staff_attendance(attendance_date,staff_id);
        CREATE TABLE IF NOT EXISTS staff_payroll_runs(
          payroll_id INTEGER PRIMARY KEY AUTOINCREMENT, period_from TEXT NOT NULL, period_to TEXT NOT NULL,
          payroll_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'مستحق' CHECK(status IN ('مستحق','مكتمل','ملغي')),
          notes TEXT, accrual_journal_id INTEGER REFERENCES journal_entries(journal_id),
          created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          CHECK(period_to>=period_from));
        CREATE TABLE IF NOT EXISTS staff_payroll_lines(
          line_id INTEGER PRIMARY KEY AUTOINCREMENT, payroll_id INTEGER NOT NULL REFERENCES staff_payroll_runs(payroll_id),
          staff_id INTEGER NOT NULL REFERENCES staff_members(staff_id), wage_type TEXT NOT NULL, base_amount REAL NOT NULL CHECK(base_amount>=0),
          additions REAL NOT NULL DEFAULT 0 CHECK(additions>=0), deductions REAL NOT NULL DEFAULT 0 CHECK(deductions>=0),
          net_amount REAL NOT NULL CHECK(net_amount>=0), paid_amount REAL NOT NULL DEFAULT 0 CHECK(paid_amount>=0),
          UNIQUE(payroll_id,staff_id));
        CREATE TABLE IF NOT EXISTS staff_payroll_payments(
          payment_id INTEGER PRIMARY KEY AUTOINCREMENT, line_id INTEGER NOT NULL REFERENCES staff_payroll_lines(line_id),
          payment_date TEXT NOT NULL, amount REAL NOT NULL CHECK(amount>0), payment_account_code TEXT NOT NULL REFERENCES accounts(account_code),
          journal_id INTEGER NOT NULL REFERENCES journal_entries(journal_id), receipt_no TEXT NOT NULL UNIQUE,
          created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS ix_staff_payroll_period ON staff_payroll_runs(period_from,period_to);
        """)
        # Stage305: numbered general receipts and payment vouchers. These are
        # independent treasury documents; they never create revenue/expense source rows.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS treasury_vouchers(
          voucher_id INTEGER PRIMARY KEY AUTOINCREMENT,
          voucher_no TEXT NOT NULL UNIQUE,
          voucher_type TEXT NOT NULL CHECK(voucher_type IN ('RECEIPT','PAYMENT')),
          voucher_date TEXT NOT NULL,
          party_name TEXT NOT NULL,
          description TEXT NOT NULL,
          amount REAL NOT NULL CHECK(amount>0),
          cash_account_code TEXT NOT NULL REFERENCES accounts(account_code),
          offset_account_code TEXT NOT NULL REFERENCES accounts(account_code),
          journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
          status TEXT NOT NULL DEFAULT 'POSTED' CHECK(status IN ('POSTED','VOID')),
          notes TEXT, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_treasury_vouchers_date ON treasury_vouchers(voucher_date,voucher_type);
        """)
        c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type,system_managed) VALUES('208','مستحقات العاملين والموظفين','LIABILITY',1)")
        # Stage308: link advances to staff IDs and preserve a separately auditable
        # final-settlement workflow. Existing historical advances remain untouched.
        advance_cols={r[1] for r in c.execute("PRAGMA table_info(staff_advances)")}
        if "staff_id" not in advance_cols:
            c.execute("ALTER TABLE staff_advances ADD COLUMN staff_id INTEGER REFERENCES staff_members(staff_id)")
        c.executescript("""
        CREATE INDEX IF NOT EXISTS ix_staff_advances_staff ON staff_advances(staff_id,advance_date);
        CREATE TABLE IF NOT EXISTS staff_final_settlements(
          settlement_id INTEGER PRIMARY KEY AUTOINCREMENT,
          settlement_no TEXT NOT NULL UNIQUE,
          staff_id INTEGER NOT NULL REFERENCES staff_members(staff_id),
          settlement_date TEXT NOT NULL,
          reason TEXT NOT NULL,
          benefits_amount REAL NOT NULL CHECK(benefits_amount>=0),
          deductions_amount REAL NOT NULL DEFAULT 0 CHECK(deductions_amount>=0),
          advance_offset REAL NOT NULL DEFAULT 0 CHECK(advance_offset>=0),
          net_amount REAL NOT NULL CHECK(net_amount>=0),
          paid_amount REAL NOT NULL DEFAULT 0 CHECK(paid_amount>=0),
          status TEXT NOT NULL DEFAULT 'مستحق' CHECK(status IN ('مستحق','مكتمل','ملغي')),
          accrual_journal_id INTEGER REFERENCES journal_entries(journal_id),
          advance_journal_id INTEGER REFERENCES journal_entries(journal_id),
          created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS staff_final_settlement_payments(
          payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
          settlement_id INTEGER NOT NULL REFERENCES staff_final_settlements(settlement_id),
          payment_date TEXT NOT NULL, amount REAL NOT NULL CHECK(amount>0),
          payment_account_code TEXT NOT NULL REFERENCES accounts(account_code),
          journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
          receipt_no TEXT NOT NULL UNIQUE, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
        settlement_cols={r[1] for r in c.execute("PRAGMA table_info(staff_final_settlements)")}
        if "approval_status" not in settlement_cols:
            c.execute("ALTER TABLE staff_final_settlements ADD COLUMN approval_status TEXT NOT NULL DEFAULT 'بانتظار الاعتماد'")
        if "approved_by" not in settlement_cols:
            c.execute("ALTER TABLE staff_final_settlements ADD COLUMN approved_by INTEGER REFERENCES users(user_id)")
        if "approved_at" not in settlement_cols:
            c.execute("ALTER TABLE staff_final_settlements ADD COLUMN approved_at TEXT")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS staff_advance_offsets(
          offset_id INTEGER PRIMARY KEY AUTOINCREMENT,
          advance_id INTEGER NOT NULL REFERENCES staff_advances(advance_id),
          settlement_id INTEGER NOT NULL REFERENCES staff_final_settlements(settlement_id),
          amount REAL NOT NULL CHECK(amount>0), created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(advance_id,settlement_id)
        );
        CREATE INDEX IF NOT EXISTS ix_staff_advance_offsets_settlement ON staff_advance_offsets(settlement_id);
        """)
        # Stage295: immutable audit trail for safely cancelling a captain cash payout.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS captain_payment_cancellations(
          cancellation_id INTEGER PRIMARY KEY AUTOINCREMENT,
          payment_id INTEGER NOT NULL UNIQUE REFERENCES captain_payments(payment_id),
          cancellation_date TEXT NOT NULL, reason TEXT NOT NULL,
          original_amount REAL NOT NULL, original_journal_id INTEGER NOT NULL REFERENCES journal_entries(journal_id),
          reversal_journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
          created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
        # Stage296: additive, history-safe migration for flexible kayak settlements
        # and transport allowances. Existing revenue/expense/journal rows are untouched.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS transport_allowance_details(
          transport_id INTEGER PRIMARY KEY AUTOINCREMENT,
          expense_id INTEGER NOT NULL UNIQUE REFERENCES expenses(expense_id),
          allowance_type TEXT NOT NULL,
          beneficiary_name TEXT NOT NULL,
          allowance_date TEXT NOT NULL,
          reason TEXT NOT NULL,
          origin TEXT, destination TEXT,
          amount REAL NOT NULL CHECK(amount>0),
          payment_account_code TEXT NOT NULL REFERENCES accounts(account_code),
          notes TEXT,
          created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_transport_allowance_date
          ON transport_allowance_details(allowance_date,beneficiary_name);
        """)
        transport_cols={r[1] for r in c.execute("PRAGMA table_info(transport_allowance_details)")}
        for col,definition in {
            "status":"TEXT NOT NULL DEFAULT 'ACTIVE'",
            "cancellation_journal_id":"INTEGER REFERENCES journal_entries(journal_id)",
            "cancellation_date":"TEXT",
            "cancellation_reason":"TEXT",
            "cancelled_by":"INTEGER REFERENCES users(user_id)",
            "cancelled_at":"TEXT"
        }.items():
            if col not in transport_cols:
                c.execute(f"ALTER TABLE transport_allowance_details ADD COLUMN {col} {definition}")
        # Expense accounts for transport/road fees; INSERT OR IGNORE preserves any
        # existing account name or balance if the account is already present.
        c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type,system_managed) VALUES('5107','بدل انتقالات ومواصلات','EXPENSE',1)")
        c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type,system_managed) VALUES('5300','رسوم طرق وانتقالات عمل','EXPENSE',1)")
        # Stage 232: optional accompanying rowing captain; additive, preserving all historic sessions.
        rowing_cols={r[1] for r in c.execute("PRAGMA table_info(rowing_sessions)")}
        if "assistant_captain_id" not in rowing_cols:
            c.execute("ALTER TABLE rowing_sessions ADD COLUMN assistant_captain_id INTEGER REFERENCES captains(captain_id)")
        # Stage 262: normalize the academy's primary bank display name without changing
        # account code, balances, journal lines, or any historical transactions.
        c.execute("UPDATE accounts SET account_name=? WHERE account_code='102'", ("بنك كريدي أجريكول مصر",))
        # Stage 110: explicit party-to-ledger mapping; additive and history-safe.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS party_accounts(
          party_account_id INTEGER PRIMARY KEY AUTOINCREMENT,
          party_type TEXT NOT NULL CHECK(party_type IN ('SUPPLIER','CUSTOMER','BOARD_MEMBER','OTHER')),
          party_id INTEGER, party_name TEXT NOT NULL,
          account_code TEXT NOT NULL UNIQUE REFERENCES accounts(account_code),
          created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(party_type,party_id)
        );
        CREATE INDEX IF NOT EXISTS ix_party_accounts_name ON party_accounts(party_name);
        CREATE TABLE IF NOT EXISTS party_transactions(
          party_transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
          party_account_id INTEGER NOT NULL REFERENCES party_accounts(party_account_id),
          transaction_date TEXT NOT NULL,
          transaction_kind TEXT NOT NULL CHECK(transaction_kind IN ('CHARGE','PARTY_CREDIT','RECEIPT','PAYMENT')),
          amount REAL NOT NULL CHECK(amount>0),
          offset_account_code TEXT NOT NULL REFERENCES accounts(account_code),
          journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
          notes TEXT, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_party_transactions_date ON party_transactions(transaction_date,party_account_id);
        """)
        # Stage283: dedicated kayak fleet ownership, actual boat operating days,
        # monthly owner settlements and partial payments. This is additive only.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS kayak_owners(
          owner_id INTEGER PRIMARY KEY AUTOINCREMENT,
          owner_name TEXT NOT NULL COLLATE NOCASE UNIQUE,
          owner_type TEXT NOT NULL CHECK(owner_type IN ('EXTERNAL','ACADEMY')),
          default_share_percent REAL NOT NULL DEFAULT 17 CHECK(default_share_percent>=0 AND default_share_percent<=100),
          party_account_id INTEGER UNIQUE REFERENCES party_accounts(party_account_id),
          phone TEXT, email TEXT, notes TEXT,
          is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
          created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          CHECK((owner_type='EXTERNAL' AND party_account_id IS NOT NULL) OR (owner_type='ACADEMY' AND party_account_id IS NULL))
        );
        CREATE INDEX IF NOT EXISTS ix_kayak_owners_active ON kayak_owners(is_active,owner_name);
        CREATE TABLE IF NOT EXISTS kayak_fleet_boats(
          kayak_boat_id INTEGER PRIMARY KEY AUTOINCREMENT,
          boat_code TEXT NOT NULL UNIQUE,
          boat_name TEXT NOT NULL,
          owner_id INTEGER NOT NULL REFERENCES kayak_owners(owner_id),
          active_from TEXT, active_to TEXT,
          is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
          notes TEXT,
          created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          CHECK(active_to IS NULL OR active_from IS NULL OR active_to>=active_from)
        );
        CREATE INDEX IF NOT EXISTS ix_kayak_fleet_owner ON kayak_fleet_boats(owner_id,is_active,boat_name);
        CREATE TABLE IF NOT EXISTS kayak_boat_operations(
          operation_id INTEGER PRIMARY KEY AUTOINCREMENT,
          kayak_boat_id INTEGER NOT NULL REFERENCES kayak_fleet_boats(kayak_boat_id),
          operation_date TEXT NOT NULL,
          notes TEXT,
          created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(kayak_boat_id,operation_date)
        );
        CREATE INDEX IF NOT EXISTS ix_kayak_boat_operations_date ON kayak_boat_operations(operation_date,kayak_boat_id);
        CREATE TABLE IF NOT EXISTS kayak_owner_settlements(
          settlement_id INTEGER PRIMARY KEY AUTOINCREMENT,
          owner_id INTEGER NOT NULL REFERENCES kayak_owners(owner_id),
          owner_name_snapshot TEXT NOT NULL,
          period_start TEXT NOT NULL, period_end TEXT NOT NULL,
          total_kayak_revenue REAL NOT NULL DEFAULT 0,
          refunds_amount REAL NOT NULL DEFAULT 0,
          captain_wages_amount REAL NOT NULL DEFAULT 0,
          net_revenue REAL NOT NULL DEFAULT 0,
          total_operating_boat_days INTEGER NOT NULL DEFAULT 0,
          owner_operating_boat_days INTEGER NOT NULL DEFAULT 0,
          boat_day_rate REAL NOT NULL DEFAULT 0,
          share_percent REAL NOT NULL CHECK(share_percent>=0 AND share_percent<=100),
          due_amount REAL NOT NULL DEFAULT 0,
          status TEXT NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','APPROVED','REVERSED')),
          journal_id INTEGER UNIQUE REFERENCES journal_entries(journal_id),
          reversal_journal_id INTEGER UNIQUE REFERENCES journal_entries(journal_id),
          created_by INTEGER REFERENCES users(user_id), approved_by INTEGER REFERENCES users(user_id),
          approved_at TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          CHECK(period_start<=period_end),
          UNIQUE(owner_id,period_start,period_end)
        );
        CREATE INDEX IF NOT EXISTS ix_kayak_owner_settlement_period ON kayak_owner_settlements(period_start,period_end,owner_id);
        CREATE TABLE IF NOT EXISTS kayak_owner_settlement_details(
          detail_id INTEGER PRIMARY KEY AUTOINCREMENT,
          settlement_id INTEGER NOT NULL REFERENCES kayak_owner_settlements(settlement_id) ON DELETE CASCADE,
          kayak_boat_id INTEGER REFERENCES kayak_fleet_boats(kayak_boat_id),
          boat_code_snapshot TEXT NOT NULL, boat_name_snapshot TEXT NOT NULL,
          operating_days INTEGER NOT NULL DEFAULT 0,
          share_percent REAL NOT NULL DEFAULT 0,
          due_amount REAL NOT NULL DEFAULT 0,
          UNIQUE(settlement_id,boat_code_snapshot)
        );
        CREATE TABLE IF NOT EXISTS kayak_owner_payments(
          payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
          settlement_id INTEGER NOT NULL REFERENCES kayak_owner_settlements(settlement_id),
          payment_date TEXT NOT NULL,
          amount REAL NOT NULL CHECK(amount>0),
          payment_account_code TEXT NOT NULL REFERENCES accounts(account_code),
          journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
          notes TEXT, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_kayak_owner_payments_settlement ON kayak_owner_payments(settlement_id,payment_date);
        CREATE TABLE IF NOT EXISTS academy_shareholders(
          shareholder_id INTEGER PRIMARY KEY AUTOINCREMENT,
          full_name TEXT NOT NULL,
          member_type TEXT NOT NULL DEFAULT 'مستثمر' CHECK(member_type IN ('عضو مجلس إدارة','مستثمر','شريك')),
          phone TEXT, email TEXT, address TEXT,
          share_count INTEGER NOT NULL DEFAULT 0 CHECK(share_count>=0),
          share_value REAL NOT NULL DEFAULT 0 CHECK(share_value>=0),
          joined_date TEXT,
          is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
          notes TEXT, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_academy_shareholders_active ON academy_shareholders(is_active,full_name);
        CREATE TABLE IF NOT EXISTS shareholder_transfers(transfer_id INTEGER PRIMARY KEY AUTOINCREMENT, transfer_date TEXT NOT NULL, from_shareholder_id INTEGER NOT NULL REFERENCES academy_shareholders(shareholder_id), to_shareholder_id INTEGER NOT NULL REFERENCES academy_shareholders(shareholder_id), share_count INTEGER NOT NULL CHECK(share_count>0), price_per_share REAL NOT NULL DEFAULT 0 CHECK(price_per_share>=0), total_value REAL NOT NULL DEFAULT 0 CHECK(total_value>=0), document_no TEXT, notes TEXT, created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, CHECK(from_shareholder_id<>to_shareholder_id));
        CREATE INDEX IF NOT EXISTS ix_shareholder_transfers_date ON shareholder_transfers(transfer_date,transfer_id);
        CREATE TABLE IF NOT EXISTS capital_movements(movement_id INTEGER PRIMARY KEY AUTOINCREMENT, shareholder_id INTEGER NOT NULL REFERENCES academy_shareholders(shareholder_id), movement_type TEXT NOT NULL CHECK(movement_type IN ('CONTRIBUTION','WITHDRAWAL')), movement_date TEXT NOT NULL, amount REAL NOT NULL CHECK(amount>0), payment_method TEXT NOT NULL DEFAULT 'نقدي', reference_no TEXT, document_no TEXT, approval_status TEXT NOT NULL DEFAULT 'PENDING' CHECK(approval_status IN ('PENDING','APPROVED','REJECTED')), notes TEXT, created_by INTEGER REFERENCES users(user_id), approved_by INTEGER REFERENCES users(user_id), approved_at TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS ix_capital_movements_date ON capital_movements(movement_date,shareholder_id);
        CREATE TABLE IF NOT EXISTS board_meetings(meeting_id INTEGER PRIMARY KEY AUTOINCREMENT, meeting_no TEXT NOT NULL UNIQUE, meeting_date TEXT NOT NULL, meeting_time TEXT, location TEXT, meeting_type TEXT NOT NULL DEFAULT 'عادي', chairperson TEXT, attendees TEXT NOT NULL DEFAULT '', agenda TEXT NOT NULL DEFAULT '', resolutions TEXT NOT NULL DEFAULT '', responsible_person TEXT, due_date TEXT, status TEXT NOT NULL DEFAULT 'مفتوح' CHECK(status IN ('مفتوح','قيد التنفيذ','منفذ','مؤجل','ملغي')), notes TEXT, created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS ix_board_meetings_date ON board_meetings(meeting_date,meeting_no);
        """)
        settlement_cols={r[1] for r in c.execute("PRAGMA table_info(kayak_owner_settlements)")}
        for col, definition in (
            ("direct_operating_costs_amount", "REAL NOT NULL DEFAULT 0"),
            ("total_boat_count_snapshot", "INTEGER NOT NULL DEFAULT 30"),
            ("owner_boat_count_snapshot", "INTEGER NOT NULL DEFAULT 0"),
            ("operating_days_snapshot", "INTEGER NOT NULL DEFAULT 0"),
            ("manual_formula_snapshot", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if col not in settlement_cols:
                c.execute(f"ALTER TABLE kayak_owner_settlements ADD COLUMN {col} {definition}")
        # Stage 283 policy: kayak and rowing customers pay before service/subscription use.
        # Do not generate one receivable subledger per customer. Existing explicitly
        # created customer ledgers are preserved, but no automatic accounts are added.
        # Stage 83: safely widen the historical captain-rate constraint.
        # Recovery is idempotent: an interrupted earlier attempt may have left
        # rowing_sessions_v83 behind. The original rowing_sessions table remains
        # authoritative whenever it still exists, so the stale temporary table
        # can be rebuilt without losing source records.
        table_names={r[0] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        rowing_sql=(c.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='rowing_sessions'"
        ).fetchone() or [None])[0] or ''
        old_rate_constraint = (
            "captain_rate IN (90,100)" in rowing_sql.replace(" ", "").replace("\n", "")
            or "captain_rate IN (90,100)" in rowing_sql
        )
        if old_rate_constraint:
            has_source = "rowing_sessions" in table_names
            has_temp = "rowing_sessions_v83" in table_names
            if has_source:
                # Commit prior additive migrations before changing FK mode.
                c.commit()
                c.execute("PRAGMA foreign_keys=OFF")
                try:
                    c.execute("BEGIN IMMEDIATE")
                    if has_temp:
                        c.execute("DROP TABLE rowing_sessions_v83")
                    c.execute("""
                        CREATE TABLE rowing_sessions_v83(
                          rowing_session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                          session_date TEXT NOT NULL, start_time TEXT NOT NULL,
                          end_time TEXT NOT NULL, duration_minutes INTEGER NOT NULL,
                          boat_id INTEGER NOT NULL REFERENCES boats(boat_id),
                          captain_id INTEGER NOT NULL REFERENCES captains(captain_id),
                          assistant_captain_id INTEGER REFERENCES captains(captain_id),
                          participant_count INTEGER NOT NULL CHECK(participant_count BETWEEN 1 AND 4),
                          captain_rate REAL NOT NULL CHECK(captain_rate IN (80,90,100)),
                          status TEXT NOT NULL DEFAULT 'COMPLETED',
                          wage_journal_id INTEGER UNIQUE REFERENCES journal_entries(journal_id),
                          notes TEXT, created_by INTEGER REFERENCES users(user_id),
                          created_at TEXT DEFAULT CURRENT_TIMESTAMP
                        )
                    """)
                    source_cols={r[1] for r in c.execute("PRAGMA table_info(rowing_sessions)")}
                    target_cols=[r[1] for r in c.execute("PRAGMA table_info(rowing_sessions_v83)")]
                    copy_cols=[name for name in target_cols if name in source_cols]
                    cols=", ".join('"'+name+'"' for name in copy_cols)
                    c.execute(
                        f"INSERT INTO rowing_sessions_v83 ({cols}) SELECT {cols} FROM rowing_sessions"
                    )
                    source_count=c.execute("SELECT COUNT(*) FROM rowing_sessions").fetchone()[0]
                    copied_count=c.execute("SELECT COUNT(*) FROM rowing_sessions_v83").fetchone()[0]
                    if source_count != copied_count:
                        raise RuntimeError(
                            f"Stage 83 migration row-count mismatch: {source_count} != {copied_count}"
                        )
                    c.execute("DROP TABLE rowing_sessions")
                    c.execute("ALTER TABLE rowing_sessions_v83 RENAME TO rowing_sessions")
                    c.commit()
                except Exception:
                    c.rollback()
                    raise
                finally:
                    c.execute("PRAGMA foreign_keys=ON")
            elif has_temp:
                # Recovery for the rare case where the source was already
                # dropped by an interrupted legacy migration.
                c.execute("ALTER TABLE rowing_sessions_v83 RENAME TO rowing_sessions")
        revenue_cols={r[1] for r in c.execute('PRAGMA table_info(revenues)')}
        for col,definition in {
            'waffarha_commission_amount':'REAL NOT NULL DEFAULT 0',
            'waffarha_receivable_amount':'REAL NOT NULL DEFAULT 0',
            'operation_date':'TEXT',
            'calculation_type':"TEXT NOT NULL DEFAULT 'DIRECT'",
            'quantity':'REAL NOT NULL DEFAULT 1',
            'unit_price':'REAL NOT NULL DEFAULT 0'
        }.items():
            if col not in revenue_cols:
                c.execute(f'ALTER TABLE revenues ADD COLUMN {col} {definition}')
        # Stage 86: gross revenue and allowed discounts are stored separately; legacy rows remain unchanged.
        revenue_cols={r[1] for r in c.execute('PRAGMA table_info(revenues)')}
        for col,definition in {'gross_amount':'REAL NOT NULL DEFAULT 0','discount_amount':'REAL NOT NULL DEFAULT 0'}.items():
            if col not in revenue_cols:
                c.execute(f'ALTER TABLE revenues ADD COLUMN {col} {definition}')
        c.execute('UPDATE revenues SET gross_amount=total_amount WHERE gross_amount=0')
        c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type,system_managed) VALUES('412','خصومات مسموح بها للعملاء','CONTRA_REVENUE',1)")
        # Historical records keep their original receivable value; commission applies only to new entries.
        c.execute('UPDATE revenues SET waffarha_receivable_amount=waffarha_amount WHERE waffarha_receivable_amount=0 AND waffarha_amount>0 AND waffarha_commission_amount=0')
        # Stage 73: suppliers and institutional platform receivables. Additive migration only.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS suppliers(
          supplier_id INTEGER PRIMARY KEY AUTOINCREMENT, supplier_name TEXT NOT NULL,
          phone TEXT, email TEXT, tax_number TEXT, address TEXT, notes TEXT,
          is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
          created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE UNIQUE INDEX IF NOT EXISTS ux_suppliers_name ON suppliers(LOWER(TRIM(supplier_name)));
        CREATE TABLE IF NOT EXISTS institutional_services(
          service_id INTEGER PRIMARY KEY AUTOINCREMENT,
          platform_code TEXT NOT NULL CHECK(platform_code IN ('WAFFARHA','TALABAT','TRIBS')),
          service_date TEXT NOT NULL, external_reference TEXT, description TEXT NOT NULL,
          gross_amount REAL NOT NULL CHECK(gross_amount>0),
          commission_amount REAL NOT NULL DEFAULT 0 CHECK(commission_amount>=0 AND commission_amount<=gross_amount),
          receivable_amount REAL NOT NULL CHECK(receivable_amount>0),
          created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE UNIQUE INDEX IF NOT EXISTS ux_institutional_service_ref
          ON institutional_services(platform_code,external_reference) WHERE external_reference IS NOT NULL AND TRIM(external_reference)<>'';
        CREATE INDEX IF NOT EXISTS ix_institutional_services_date ON institutional_services(platform_code,service_date);
        CREATE TABLE IF NOT EXISTS institutional_collections(
          collection_id INTEGER PRIMARY KEY AUTOINCREMENT, service_id INTEGER NOT NULL REFERENCES institutional_services(service_id),
          collection_date TEXT NOT NULL, amount REAL NOT NULL CHECK(amount>0),
          bank_account_code TEXT NOT NULL REFERENCES accounts(account_code),
          transfer_reference TEXT, notes TEXT, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS ix_institutional_collections_service ON institutional_collections(service_id,collection_date);
        """)
        institutional_cols={r[1] for r in c.execute('PRAGMA table_info(institutional_services)')}
        if 'discount_amount' not in institutional_cols:
            c.execute("ALTER TABLE institutional_services ADD COLUMN discount_amount REAL NOT NULL DEFAULT 0")
        # Stage 78: bank transfer fees are tracked separately; existing transfers remain unchanged.
        transfer_columns={row[1] for row in c.execute("PRAGMA table_info(account_transfers)")}
        for column,definition in {"fee_amount":"REAL NOT NULL DEFAULT 0", "fee_account_code":"TEXT REFERENCES accounts(account_code)"}.items():
            if column not in transfer_columns:
                c.execute(f"ALTER TABLE account_transfers ADD COLUMN {column} {definition}")
        expense_columns={row[1] for row in c.execute("PRAGMA table_info(expenses)")}
        if "supplier_id" not in expense_columns:
            c.execute("ALTER TABLE expenses ADD COLUMN supplier_id INTEGER REFERENCES suppliers(supplier_id)")
        if "invoice_amount" not in expense_columns:
            c.execute("ALTER TABLE expenses ADD COLUMN invoice_amount REAL NOT NULL DEFAULT 0")
            c.execute("UPDATE expenses SET invoice_amount=amount WHERE invoice_amount=0")
        if "discount_amount" not in expense_columns:
            c.execute("ALTER TABLE expenses ADD COLUMN discount_amount REAL NOT NULL DEFAULT 0")
        if "discount_kind" not in expense_columns:
            # Preserve legacy postings: earlier discounts were credited to earned-discount income (411).
            c.execute("ALTER TABLE expenses ADD COLUMN discount_kind TEXT NOT NULL DEFAULT 'EARNED'")
        _ensure_stage47_schema(c)
        _ensure_stage49_schema(c)
        # Forward-compatible migration for activation/deactivation of boats.
        boat_columns = {row[1] for row in c.execute("PRAGMA table_info(boats)")}
        boat_migrations={"boat_code":"TEXT","boat_type":"TEXT","participant_capacity":"INTEGER NOT NULL DEFAULT 1",
                         "status":"TEXT NOT NULL DEFAULT 'AVAILABLE'","notes":"TEXT","is_active":"INTEGER NOT NULL DEFAULT 1"}
        for column,definition in boat_migrations.items():
            if column not in boat_columns:
                c.execute(f"ALTER TABLE boats ADD COLUMN {column} {definition}")
        # Stage 39: contact profiles and explicit WhatsApp consent; additive only.
        for table, migrations in {
            "customers": {"whatsapp_opt_in":"INTEGER NOT NULL DEFAULT 0", "whatsapp_opt_in_at":"TEXT", "email":"TEXT", "address":"TEXT", "tax_number":"TEXT", "is_active":"INTEGER NOT NULL DEFAULT 1"},
            "captains": {"whatsapp_opt_in":"INTEGER NOT NULL DEFAULT 0", "whatsapp_opt_in_at":"TEXT", "email":"TEXT"},
        }.items():
            existing={row[1] for row in c.execute(f"PRAGMA table_info({table})")}
            for column,definition in migrations.items():
                if column not in existing:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        # Stage 55: link subscription sales to customer profiles without changing historic balances.
        subscription_columns = {row[1] for row in c.execute("PRAGMA table_info(subscription_sales)")}
        if "customer_id" not in subscription_columns:
            c.execute("ALTER TABLE subscription_sales ADD COLUMN customer_id INTEGER REFERENCES customers(customer_id)")
        # New per-participant attendance table is created by SCHEMA for fresh and existing databases.
        # Preserve existing payout history while recording the actual settlement account.
        captain_payment_columns = {row[1] for row in c.execute("PRAGMA table_info(captain_payments)")}
        if "payment_account_code" not in captain_payment_columns:
            c.execute("ALTER TABLE captain_payments ADD COLUMN payment_account_code TEXT NOT NULL DEFAULT '101' REFERENCES accounts(account_code)")
        # Stage391: distinguish the month whose rowing wages are being settled
        # from the actual cash payment date. Legacy rows retain their payment month.
        if "payroll_period" not in captain_payment_columns:
            c.execute("ALTER TABLE captain_payments ADD COLUMN payroll_period TEXT")
        c.execute("UPDATE captain_payments SET payroll_period=substr(payment_date,1,7) WHERE wage_type='ROWING_MONTHLY' AND (payroll_period IS NULL OR TRIM(payroll_period)='')")
        # Stage 57: enrich advance reservations and keep historical records intact.
        reservation_columns={row[1] for row in c.execute("PRAGMA table_info(reservations)")}
        reservation_migrations={
            "booking_type":"TEXT NOT NULL DEFAULT 'INDIVIDUAL'", "group_name":"TEXT",
            "supervisor_name":"TEXT", "contact_phone":"TEXT", "booking_day":"TEXT",
            "unit_price":"REAL NOT NULL DEFAULT 0", "discount_type":"TEXT NOT NULL DEFAULT 'NONE'",
            "discount_value":"REAL NOT NULL DEFAULT 0", "discount_amount":"REAL NOT NULL DEFAULT 0",
            "net_amount":"REAL NOT NULL DEFAULT 0", "paid_amount":"REAL NOT NULL DEFAULT 0",
            "remaining_amount":"REAL NOT NULL DEFAULT 0", "discount_status":"TEXT NOT NULL DEFAULT 'PROPOSED'",
            "entity_type":"TEXT", "entity_name":"TEXT", "event_location":"TEXT", "governorate":"TEXT"
        }
        for column,definition in reservation_migrations.items():
            if column not in reservation_columns:
                c.execute(f"ALTER TABLE reservations ADD COLUMN {column} {definition}")
        # Stage 59: approved discounts and traceable customer advances. Additive only.
        for column,definition in {"discount_approved_by":"INTEGER REFERENCES users(user_id)","discount_approved_at":"TEXT"}.items():
            if column not in reservation_columns:
                c.execute(f"ALTER TABLE reservations ADD COLUMN {column} {definition}")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS reservation_deposits(
          deposit_id INTEGER PRIMARY KEY AUTOINCREMENT,
          reservation_id INTEGER NOT NULL REFERENCES reservations(reservation_id),
          deposit_date TEXT NOT NULL, amount REAL NOT NULL CHECK(amount>0),
          payment_account_code TEXT NOT NULL REFERENCES accounts(account_code),
          journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
          applied_amount REAL NOT NULL DEFAULT 0 CHECK(applied_amount>=0 AND applied_amount<=amount),
          notes TEXT, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS ix_reservation_deposits_reservation ON reservation_deposits(reservation_id);
        """)
        # Stage 62: keep Kayak customers and Rowing trainees in separate, auditable lists.
        # A customer may belong to both segments; historic operational evidence is used only where explicit links exist.
        # Stage 77: daily opening/closing control for Kayak and Rowing. Additive only.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS daily_operations(
          operation_day_id INTEGER PRIMARY KEY AUTOINCREMENT,
          activity_code TEXT NOT NULL CHECK(activity_code IN ('KAYAKING','ROWING')),
          operation_date TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN','CLOSED')),
          opened_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          opened_by INTEGER REFERENCES users(user_id),
          closed_at TEXT, closed_by INTEGER REFERENCES users(user_id),
          opening_notes TEXT, closing_notes TEXT,
          UNIQUE(activity_code,operation_date),
          CHECK((status='OPEN' AND closed_at IS NULL) OR (status='CLOSED' AND closed_at IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS ix_daily_operations_date ON daily_operations(operation_date,activity_code);
        """)
        c.executescript("""
        CREATE TABLE IF NOT EXISTS customer_segments(
          customer_id INTEGER NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
          segment_code TEXT NOT NULL CHECK(segment_code IN ('KAYAK','ROWING')),
          assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          assigned_by INTEGER REFERENCES users(user_id),
          source TEXT NOT NULL DEFAULT 'MANUAL',
          PRIMARY KEY(customer_id,segment_code));
        CREATE INDEX IF NOT EXISTS ix_customer_segments_segment ON customer_segments(segment_code,customer_id);
        """)
        # Stage 66: visit history for customer follow-up; does not alter accounting history.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS customer_visits(
          visit_id INTEGER PRIMARY KEY AUTOINCREMENT,
          customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
          visit_date TEXT NOT NULL,
          activity_code TEXT NOT NULL,
          party_size INTEGER NOT NULL DEFAULT 1 CHECK(party_size BETWEEN 1 AND 100),
          notes TEXT,
          created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS ix_customer_visits_customer_date ON customer_visits(customer_id,visit_date DESC,visit_id DESC);
        """)
        c.execute("""INSERT OR IGNORE INTO customer_segments(customer_id,segment_code,source)
          SELECT DISTINCT customer_id,'ROWING','MIGRATION' FROM rowing_session_participants WHERE customer_id IS NOT NULL
          UNION SELECT DISTINCT customer_id,'ROWING','MIGRATION' FROM subscription_sales WHERE customer_id IS NOT NULL
          UNION SELECT DISTINCT r.customer_id,'ROWING','MIGRATION' FROM reservations r JOIN activities a USING(activity_id)
                WHERE r.customer_id IS NOT NULL AND UPPER(a.activity_name)='ROWING'
          UNION SELECT DISTINCT r.customer_id,'KAYAK','MIGRATION' FROM reservations r JOIN activities a USING(activity_id)
                WHERE r.customer_id IS NOT NULL AND UPPER(a.activity_name)='KAYAKING'
        """)
        # Backfill name-only legacy records only when the exact customer name is unique.
        c.execute("""INSERT OR IGNORE INTO customer_segments(customer_id,segment_code,source)
          SELECT cu.customer_id,'KAYAK','MIGRATION_UNIQUE_NAME'
          FROM customers cu JOIN revenues rv ON LOWER(TRIM(rv.customer_name))=LOWER(TRIM(cu.customer_name))
          JOIN activities a ON a.activity_id=rv.activity_id
          WHERE UPPER(a.activity_name)='KAYAKING' AND TRIM(COALESCE(rv.customer_name,''))<>''
            AND (SELECT COUNT(*) FROM customers cx WHERE LOWER(TRIM(cx.customer_name))=LOWER(TRIM(cu.customer_name)))=1
          UNION SELECT cu.customer_id,'ROWING','MIGRATION_UNIQUE_NAME'
          FROM customers cu JOIN subscription_sales ss ON LOWER(TRIM(ss.customer_name))=LOWER(TRIM(cu.customer_name))
          WHERE ss.customer_id IS NULL AND TRIM(COALESCE(ss.customer_name,''))<>''
            AND (SELECT COUNT(*) FROM customers cx WHERE LOWER(TRIM(cx.customer_name))=LOWER(TRIM(cu.customer_name)))=1
        """)
        # Backfill legacy bookings so their original quoted value remains the net due amount.
        c.execute("UPDATE reservations SET net_amount=total_amount WHERE net_amount=0 AND total_amount>0")
        c.execute("UPDATE reservations SET remaining_amount=MAX(0,net_amount-COALESCE(paid_amount,0)) WHERE remaining_amount=0 AND net_amount>0")
        kayak_assignment_columns={row[1] for row in c.execute("PRAGMA table_info(kayak_operation_captains)")}
        # Stage245: keep captain-rate date independent from the underlying revenue date.
        if "rate_date" not in kayak_assignment_columns:
            c.execute("ALTER TABLE kayak_operation_captains ADD COLUMN rate_date TEXT")
            c.execute("UPDATE kayak_operation_captains SET rate_date=(SELECT revenue_date FROM revenues WHERE revenues.revenue_id=kayak_operation_captains.revenue_id) WHERE rate_date IS NULL OR TRIM(rate_date)=''")
            kayak_assignment_columns.add("rate_date")
        if "group_number" not in kayak_assignment_columns:
            c.execute("ALTER TABLE kayak_operation_captains ADD COLUMN group_number INTEGER NOT NULL DEFAULT 1")
            kayak_assignment_columns.add("group_number")
        # Preserve legacy rates while distinguishing the dedicated launch-captain row.
        for column,definition in {
            "rate_mode":"TEXT NOT NULL DEFAULT 'FIXED'",
            "rate_value":"REAL NOT NULL DEFAULT 0",
            "rate_base_amount":"REAL NOT NULL DEFAULT 0",
            "assignment_role":"TEXT NOT NULL DEFAULT 'KAYAK'"
        }.items():
            if column not in kayak_assignment_columns:
                c.execute(f"ALTER TABLE kayak_operation_captains ADD COLUMN {column} {definition}")
                kayak_assignment_columns.add(column)
        # Stage403: optional national ID for personnel, suppliers and governance contacts.
        # Additive migration only; existing records remain valid and unchanged.
        for table in ("captains", "staff_members", "suppliers", "academy_shareholders"):
            existing_columns = {row[1] for row in c.execute(f'PRAGMA table_info("{table}")')}
            if "national_id" not in existing_columns:
                c.execute(f'ALTER TABLE "{table}" ADD COLUMN national_id TEXT')
        import security_adapter
        security_adapter.initialize(c)
        for code,name,typ in DEFAULT_ACCOUNTS:
            c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type,system_managed) VALUES(?,?,?,1)",(code,name,typ))
        for name,code in DEFAULT_ACTIVITIES:
            c.execute("INSERT OR IGNORE INTO activities(activity_name,revenue_account_code) VALUES(?,?)",(name,code))
        for plan in DEFAULT_PLANS:
            c.execute("INSERT OR IGNORE INTO subscription_plans(plan_id,plan_name,sessions_count,price,validity_days) VALUES(?,?,?,?,?)",plan)
        cats=[
            ("مصروفات تشغيلية","6200",None,None,0),("مصروفات مباشرة","6200",None,None,0),
            ("مصروفات غير مباشرة","6200",None,None,0),("أجور كاياك","5101",1,1,0),
            ("أجور تجديف","5102",1,2,0),("تأجير مراكب من الغير","5116",None,None,0),
            ("إيجار جراج المراكب","6200",None,None,0),
            ("نسبة الكهرباء والمياه","6200",None,None,0),
            ("صيانة المراكب والمعدات","6200",None,None,0),
            ("خامات ومستلزمات الصيانة","6200",None,None,0),
            ("مستلزمات كهربائية","6200",None,None,0),
            ("مستلزمات سباكة","6200",None,None,0),
            ("أجور ومرتبات عمالة مؤقتة","6200",None,None,0),
            ("أجور ومرتبات المحاسبين","6200",None,None,0),
            ("أتعاب المحاسب القانوني","6202",None,None,0),
            ("أجر ومرتب المدير التنفيذي","6200",None,None,0),
            ("مصروفات ومصنعية نظير خدمات","6200",None,None,0),
            ("الدعاية والإعلان","6200",None,None,0),
            ("النظافة والأمن والحراسة","6200",None,None,0),
            ("الاتصالات والإنترنت","6200",None,None,0),
            ("الأدوات المكتبية والمطبوعات","6200",None,None,0),
            ("الانتقالات والنقل","6200",None,None,0),
            ("الضيافة والاستقبال","6200",None,None,0),
            ("التراخيص والرسوم الحكومية","6200",None,None,0),
            ("السلامة والإسعافات الأولية ومهمات الوقاية","6200",None,None,0),
            ("صيانة أجهزة الحاسب والطابعات","6200",None,None,0),
            ("التدريب وتأهيل العاملين","6200",None,None,0),
            ("تحويلات بين الحسابات","6200",None,None,1)
        ]
        for row in cats:
            c.execute("INSERT OR IGNORE INTO expense_categories(category_name,expense_account_code,main_category_id,sub_category_id,is_transfer) VALUES(?,?,?,?,?)",row)
        # Stage 97: structured expense taxonomy. Additive/idempotent; historical expenses are untouched.
        main_names = [
            (1,"الأجور والمرتبات والمصنعية"),(2,"مصروفات التشغيل والنشاط"),
            (3,"المصروفات العمومية والإدارية"),(4,"المصروفات التسويقية والبيعية"),
            (5,"المصروفات البنكية والتمويلية"),(6,"الإهلاك المحاسبي للأصول الثابتة"),
            (7,"المصروفات القانونية والاستشارية"),(8,"الرسوم والتراخيص والتصاريح"),
            (9,"التأمينات والتأمين"),(10,"المصروفات الأخرى والنثرية"),
            (11,"اقتناء الأصول الثابتة"),(12,"السلف والعهد"),(13,"التحويلات الداخلية")]
        c.executemany("INSERT OR IGNORE INTO expense_main_categories(main_category_id,main_category_name) VALUES(?,?)",main_names)
        # Stage 124: show the approved Arabic main-category labels without changing IDs,
        # subcategory relationships, historic expenses, or journal entries.
        c.executemany("UPDATE expense_main_categories SET main_category_name=? WHERE main_category_id=?",
                      [(name,main_id) for main_id,name in main_names])
        sub_rows = [
            (1,"أجور كباتن الكاياك اليومية","5101","CAPTAIN_WAGE"),(1,"أجور كباتن التجديف الشهرية","5102","CAPTAIN_WAGE"),
            (1,"راتب المدير التنفيذي","5103","EXPENSE"),(1,"راتب المحاسب الداخلي","5103","EXPENSE"),
            (1,"راتب إدارة الموقع","5103","EXPENSE"),(1,"أجور العمالة","5104","EXPENSE"),
            (1,"بدل البحارة","5104","EXPENSE"),(1,"أجور ومصنعية عمال صيانة القوارب واللنشات","5104","EXPENSE"),
            (1,"أجور عمالة طارئة ومؤقتة","5104","EXPENSE"),
            (2,"وقود (بنزين)","5200","EXPENSE"),(2,"زيوت ومواد تشغيل","5200","EXPENSE"),
            (2,"مواد ومستلزمات النظافة","5200","EXPENSE"),(2,"مواد ومستلزمات كهربائية","5200","EXPENSE"),
            (2,"مستلزمات تشغيل القوارب واللنشات","5200","EXPENSE"),(2,"مستلزمات صحية وسباكة","5200","EXPENSE"),
            (2,"إيجار قوارب من الغير","5116","EXPENSE"),(2,"إيجار مقر الأكاديمية بنادي التجديف بجامعة القاهرة","5200","EXPENSE"),
            (2,"مستلزمات الأمانات وحفظ المتعلقات الشخصية","5200","EXPENSE"),(2,"نظافة والمحافظة على البيئة والموقع","5200","EXPENSE"),
            (2,"صيانة مقر الأكاديمية والمنشآت","5200","EXPENSE"),(2,"خامات ومون ومستلزمات صيانة المراكب واللنشات","5200","EXPENSE"),
            (2,"نسبة استهلاك الكهرباء والمياه","5200","EXPENSE"),
            (3,"اتصالات وإنترنت","5300","EXPENSE"),(3,"مواد ومستلزمات مكتبية وقرطاسية","5300","EXPENSE"),
            (3,"انتقالات ومواصلات ومصاريف طرق","5300","EXPENSE"),(3,"رسوم انتظار ووقوف","5300","EXPENSE"),
            (3,"إيجار المقر الإداري للشركة","5300","EXPENSE"),(3,"ضيافة واستقبال","5300","EXPENSE"),
            (3,"كراسات الشروط والمناقصات","5300","EXPENSE"),(3,"مراسلات وخدمات بريدية","5300","EXPENSE"),
            (3,"مطبوعات ونماذج وسجلات تشغيلية","5300","EXPENSE"),
            (4,"حملات إعلانية وتسويقية","5400","EXPENSE"),(4,"تصميم وإنتاج المحتوى التسويقي","5400","EXPENSE"),(4,"العمولات","5400","EXPENSE"),
            (5,"مصاريف بنكية وعمولات","5500","EXPENSE"),(5,"رسوم تحويلات بنكية","5500","EXPENSE"),(5,"رسوم خدمات الدفع الإلكتروني","5500","EXPENSE"),
            (6,"إهلاك القوارب","5600","EXPENSE"),(6,"إهلاك اللنشات","5600","EXPENSE"),(6,"إهلاك الكاياكات","5600","EXPENSE"),
            (6,"إهلاك المعدات والأجهزة","5600","EXPENSE"),(6,"إهلاك الأثاث والتجهيزات","5600","EXPENSE"),
            (7,"أتعاب المحاسب الضريبي","5700","EXPENSE"),(7,"أتعاب المحاسب القانوني","6202","EXPENSE"),
            (7,"الخدمات القانونية","5700","EXPENSE"),(7,"الاستشارات الإدارية","5700","EXPENSE"),
            (8,"رسوم استخراج وتجديد التراخيص","5800","EXPENSE"),(8,"رسوم التصاريح والموافقات","5800","EXPENSE"),
            (8,"رسوم الجهات الحكومية والرسمية","5800","EXPENSE"),(8,"رسوم استخراج المستندات والشهادات","5800","EXPENSE"),
            (9,"اشتراكات التأمينات الاجتماعية للعاملين","5900","EXPENSE"),(9,"تأمين الأصول الثابتة","5900","EXPENSE"),
            (10,"إكراميات","6000","EXPENSE"),(10,"مصروفات متنوعة","6000","EXPENSE"),
            (11,"اقتناء القوارب","1501","ASSET"),(11,"اقتناء اللنشات بالمحركات","1502","ASSET"),
            (11,"اقتناء اللنشات بدون محركات","1502","ASSET"),(11,"اقتناء محركات اللنشات","1502","ASSET"),
            (11,"اقتناء معدات وأدوات النشاط","1503","ASSET"),(11,"تحسينات وتجهيزات ثابتة للمقر","1504","ASSET"),
            (12,"سلف العاملين والعهد","220","ADVANCE"),(12,"تسوية السلف والعهد","220","ADVANCE"),
            (12,"رد المتبقي من السلف والعهد","220","ADVANCE"),
            (13,"تحويل من الصندوق إلى البنك",None,"TRANSFER"),(13,"تحويل من البنك إلى الصندوق",None,"TRANSFER"),
            (13,"تحويل بين الحسابات البنكية",None,"TRANSFER"),(13,"تحويل من الصندوق الى اعضاء مجلس الادارة",None,"TRANSFER"),
            (13,"تحويل من البنك الى اعضاء مجلس الادارة",None,"TRANSFER")]
        # Stage 147 replaces the former seed insertion below with an idempotent migration;
        # existing subcategory rows are retained and the approved list is inserted once.
        # Stage 147: approved user expense taxonomy. Keep IDs and historical references;
        # only relabel/reparent taxonomy rows and add missing subcategories.
        approved_main_names = [
            (1,"الأجور والمرتبات"),(2,"مستلزمات تشغيل المعدات"),
            (3,"الصيانة وقطع الغيار"),(4,"المستلزمات والأدوات المساعدة"),
            (5,"الإيجارات"),(6,"المرافق والخدمات والتجميل"),
            (7,"البيئة ونظافة مياه النهر"),(8,"المصروفات الإدارية والعمومية"),
            (9,"التسويق والدعاية"),(10,"الرسوم والعمولات"),
            (11,"الإكراميات"),(12,"السلف المؤقتة"),(13,"مصروفات أخرى")]
        c.executemany("UPDATE expense_main_categories SET main_category_name=? WHERE main_category_id=?",
                      [(name,mid) for mid,name in approved_main_names])
        # Preserve every existing subcategory ID. Move legacy rows to the closest approved
        # group using their name; no expense or journal amount is changed.
        c.execute("CREATE TABLE IF NOT EXISTS schema_migrations(migration_key TEXT PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        already_migrated = c.execute("SELECT 1 FROM schema_migrations WHERE migration_key='stage147_expense_taxonomy'").fetchone()
        if not already_migrated:
            all_subs = c.execute("SELECT sub_category_id,main_category_id,sub_category_name FROM expense_subcategories").fetchall()
            for sr in all_subs:
                nm=str(sr[2] or "")
                low=nm.lower()
                target=None
                # Keep already-correct wage and environmental/facility assignments stable on re-runs.
                if int(sr[1])==1 and any(x in nm for x in ("أجور","أجر","راتب","مرتبات","بدل انتقال","مكافآت","حوافز")): target=1
                elif int(sr[1])==7 and any(x in nm for x in ("نهر","بيئة","مخلفات","نفايات")): target=7
                elif int(sr[1])==6 and any(x in nm for x in ("كهرباء","مياه","تشجير","تجميل","نظافة","خدمات عامة")): target=6
                elif any(x in nm for x in ("إكرام",)): target=11
                elif any(x in nm for x in ("سلف","عهد")): target=12
                elif any(x in nm for x in ("بنزين","وقود","زيوت","فلاتر","تشغيل")): target=2
                elif target is not None: pass
                elif any(x in nm for x in ("قطع غيار","صيانة","إصلاح","مصنعية","ورش")): target=3
                elif any(x in nm for x in ("حبال","سلاسل","أجنـاش","اجناش","خطافات","سترات","جاكيت","أقفال","دواليب","سلامة","إنقاذ")): target=4
                elif any(x in nm for x in ("إيجار","تأجير")): target=5
                elif any(x in nm for x in ("نهر","بيئة","مخلفات","نفايات")): target=7
                elif any(x in nm for x in ("كهرباء","مياه","تشجير","تجميل","نظافة","خدمات عامة")): target=6
                elif any(x in nm for x in ("إعلان","تسويق","تصميم","محتوى")): target=9
                elif any(x in nm for x in ("عمولة","رسوم","تراخيص","تصاريح")): target=10
                elif int(sr[1])==1: target=1
                elif int(sr[1]) in (3,7,9): target=8
                elif int(sr[1]) in (4,): target=9
                elif int(sr[1]) in (5,8): target=10
                elif int(sr[1])==12: target=12
                elif int(sr[1])==13: target=13
                elif int(sr[1]) in (6,11): target=13
                else: target=8
                if target and target!=int(sr[1]):
                    exists=c.execute("SELECT 1 FROM expense_subcategories WHERE main_category_id=? AND sub_category_name=? AND sub_category_id<>?",(target,nm,int(sr[0]))).fetchone()
                    if not exists:
                        c.execute("UPDATE expense_subcategories SET main_category_id=? WHERE sub_category_id=?",(target,int(sr[0])))
            c.execute("INSERT INTO schema_migrations(migration_key) VALUES(?)",("stage147_expense_taxonomy",))
        # Approved defaults. Codes point to existing ledger accounts; IDs are generated for new subitems.
        approved_subs = [
            (1,"أجور كباتن الكاياك اليومية",None,"CAPTAIN_WAGE"),
            (1,"أجور كباتن التجديف الشهرية",None,"CAPTAIN_WAGE"),
            (1,"أجور عمال الصيانة", "5104","EXPENSE"),
            (1,"أجور العمالة اليومية والمؤقتة","5104","EXPENSE"),
            (1,"مرتبات الموظفين والإداريين","5103","EXPENSE"),
            (1,"أجر متابعة وإدارة موقع الأكاديمية الإلكتروني","5103","EXPENSE"),
            (1,"المكافآت والحوافز والبدلات","5103","EXPENSE"),
            (1,"بدل انتقالات الموظفين","5107","EXPENSE"),
            (1,"بدل انتقالات الكباتن","5107","EXPENSE"),
            (1,"بدل انتقالات عمال الصيانة","5107","EXPENSE"),
            (1,"بدل انتقالات العاملين المؤقتين","5107","EXPENSE"),
            (2,"بنزين اللنش","5200","EXPENSE"),(2,"وقود ومستلزمات تشغيل المعدات الأخرى","5200","EXPENSE"),
            (2,"الزيوت والشحوم","5200","EXPENSE"),(2,"الفلاتر","5200","EXPENSE"),
            (2,"مستلزمات التشغيل المتكررة الأخرى","5200","EXPENSE"),
            (3,"قطع غيار الكاياك","5200","EXPENSE"),(3,"قطع غيار قوارب التجديف","5200","EXPENSE"),
            (3,"قطع غيار اللنش والمحرك","5200","EXPENSE"),(3,"قطع غيار الإرغوميتر","5200","EXPENSE"),
            (3,"قطع غيار وإصلاحات المقر","5300","EXPENSE"),(3,"الصيانة الدورية","5200","EXPENSE"),
            (3,"إصلاحات المحركات والمعدات","5200","EXPENSE"),(3,"مصنعية الورش والإصلاحات","5200","EXPENSE"),
            (4,"الأجنـاش والخطافات","5200","EXPENSE"),(4,"الحبال","5200","EXPENSE"),
            (4,"السلاسل الحديدية","5200","EXPENSE"),(4,"أدوات الربط والتثبيت","5200","EXPENSE"),
            (4,"السترات الواقية (Life Jackets)","5200","EXPENSE"),(4,"الأقفال","5200","EXPENSE"),
            (4,"مستلزمات دواليب الحفظ","5200","EXPENSE"),(4,"أدوات السلامة والإنقاذ","5200","EXPENSE"),
            (4,"مستلزمات تشغيل أخرى","5200","EXPENSE"),
            (5,"إيجار القوارب من الغير","5116","EXPENSE"),(5,"إيجار المقر والمنشآت","5300","EXPENSE"),
            (5,"إيجار المعدات","5200","EXPENSE"),(5,"إيجارات أخرى","5300","EXPENSE"),
            (6,"الكهرباء والمياه","5200","EXPENSE"),(6,"الإنترنت والاتصالات","5300","EXPENSE"),
            (6,"النظافة والخدمات العامة","5300","EXPENSE"),(6,"التشجير والتجميل","5300","EXPENSE"),
            (6,"صيانة وتجميل الموقع والمنشآت","5300","EXPENSE"),
            (7,"نظافة مياه النهر","5200","EXPENSE"),(7,"إزالة المخلفات والنفايات","5200","EXPENSE"),
            (7,"الحفاظ على البيئة المائية","5200","EXPENSE"),(7,"مستلزمات وأعمال النظافة البيئية","5200","EXPENSE"),
            (8,"الأدوات المكتبية والمطبوعات","5300","EXPENSE"),(8,"الأدوات الكهربائية","5300","EXPENSE"),
            (8,"أدوات ومستلزمات السباكة","5300","EXPENSE"),(8,"أدوات النجارة","5300","EXPENSE"),
            (8,"العدد اليدوية وأدوات الصيانة العامة","5300","EXPENSE"),(8,"مستلزمات الدهانات","5300","EXPENSE"),
            (8,"مستلزمات إصلاحات المباني","5300","EXPENSE"),(8,"مستلزمات النظافة الإدارية","5300","EXPENSE"),
            (8,"مصروفات البنك","5500","EXPENSE"),(8,"البرامج والاشتراكات","5300","EXPENSE"),
            (8,"الضيافة","5300","EXPENSE"),(8,"انتقالات ومأموريات العمل","5300","EXPENSE"),
            (8,"مصروفات إدارية أخرى","5300","EXPENSE"),
            (9,"الإعلانات والحملات التسويقية","5400","EXPENSE"),(9,"التصوير والتصميم","5400","EXPENSE"),
            (9,"المطبوعات الدعائية","5400","EXPENSE"),
            (10,"عمولات منصات التحصيل","6201","EXPENSE"),(10,"الرسوم الحكومية والتراخيص","5800","EXPENSE"),
            (10,"رسوم الخدمات والمعاملات","5500","EXPENSE"),
            (11,"إكراميات العاملين","6000","EXPENSE"),(11,"إكراميات عمال الخدمات والصيانة","6000","EXPENSE"),
            (11,"إكراميات أخرى","6000","EXPENSE"),
            (12,"سلف العاملين","220","ADVANCE"),(12,"سلف عمال الصيانة","220","ADVANCE"),
            (12,"سلف تشغيلية للمشتريات","220","ADVANCE"),(12,"سلف العهدة المؤقتة","220","ADVANCE"),
            (13,"مصروفات طارئة","6200","EXPENSE"),(13,"مصروفات غير مصنفة مؤقتًا","6200","EXPENSE"),
            (13,"اقتناء القوارب","1501","ASSET"),(13,"اقتناء اللنشات بالمحركات","1502","ASSET"),
            (13,"اقتناء اللنشات بدون محركات","1502","ASSET"),(13,"اقتناء محركات اللنشات","1502","ASSET"),
            (13,"اقتناء معدات وأدوات النشاط","1503","ASSET"),(13,"تحسينات وتجهيزات ثابتة للمقر","1504","ASSET"),
            (13,"تحويل من الصندوق إلى البنك",None,"TRANSFER"),(13,"تحويل من البنك إلى الصندوق",None,"TRANSFER"),
            (13,"تحويل بين الحسابات البنكية",None,"TRANSFER"),(13,"تحويل من الصندوق الى اعضاء مجلس الادارة",None,"TRANSFER"),
            (13,"تحويل من البنك الى اعضاء مجلس الادارة",None,"TRANSFER")]
        for mid,nm,ac,cl in approved_subs:
            if not c.execute("SELECT 1 FROM expense_subcategories WHERE main_category_id=? AND sub_category_name=?",(mid,nm)).fetchone():
                c.execute("INSERT INTO expense_subcategories(main_category_id,sub_category_name,account_code,classification) VALUES(?,?,?,?)",(mid,nm,ac,cl))
        # Keep legacy category bridge and denormalized expense category IDs aligned with the new parent.
        c.execute("UPDATE expense_categories SET main_category_id=(SELECT s.main_category_id FROM expense_subcategories s WHERE s.sub_category_id=expense_categories.sub_category_id) WHERE sub_category_id IS NOT NULL")
        c.execute("UPDATE expenses SET main_category_id=(SELECT s.main_category_id FROM expense_subcategories s WHERE s.sub_category_id=expenses.sub_category_id) WHERE sub_category_id IS NOT NULL")
        # Legacy expense_categories remains the posting/report bridge for ordinary expenses only.
        for tax in c.execute("SELECT main_category_id,sub_category_id,sub_category_name,account_code,classification FROM expense_subcategories").fetchall():
            main_id,sub_id,sub_name,account_code,classification=tax
            if classification != "EXPENSE" or not account_code:
                continue
            c.execute("INSERT INTO expense_categories(category_name,expense_account_code,main_category_id,sub_category_id,is_transfer) VALUES(?,?,?,?,0) ON CONFLICT(category_name) DO UPDATE SET expense_account_code=excluded.expense_account_code,main_category_id=excluded.main_category_id,sub_category_id=excluded.sub_category_id,is_transfer=0",
                      (sub_name,account_code,main_id,sub_id))
        # Approved rowing fleet; existing records are preserved and never overwritten.
        rowing_boats=[
          (1,"Skiff 01","Skiff","فردي",1,"سكيف (الأحمر)"),(2,"Yolette 01","Yolette","زوجي",2,""),
          (3,"Yolette 02","Yolette","ثلاثي",3,""),(4,"Yolette 03","Yolette","رباعي",4,""),
          (5,"Cutter 01","Cutter","رباعي",4,""),(6,"Skiff 02","Skiff","فردي",1,"سكيف ثقيل الوزن"),
          (7,"Skiff 03","Skiff","فردي",1,"سكيف خفيف الوزن"),(8,"Coastal Skiff 01","Skiff","فردي",1,"سكيف ساحلي (Coastal)"),
          (9,"Double 01","Double","زوجي",2,"دوبل ثقيل"),(10,"Double 02","Double","زوجي",2,"دوبل خفيف"),
          (11,"Pair 01","Pair","زوجي",2,"زوجي خفيف"),(12,"Pair 02","Pair","زوجي",2,"زوجي ثقيل"),
          (13,"Quatre 01","Quatre","رباعي",4,"أربعة مزدوج المجداف ثقيل (Quatre)"),
          (14,"Sweep Four 01","Four Sweep","رباعي",4,"أربعة سويب خفيف"),
          (15,"Yolette 04","Yolette","رباعي",4,"يوليتا سويب خشب"),(16,"Yolette 05","Yolette","رباعي",4,"يوليتا سكل خشب"),
          (17,"Coastal Pair 01","Pair","زوجي",2,"زوجي سكل ساحلي"),(18,"Coastal Pair 02","Pair","زوجي",2,"زوجي سكل ساحلي")]
        for bid,bname,btype,training,capacity,notes in rowing_boats:
            c.execute("INSERT OR IGNORE INTO boats(boat_id,boat_code,boat_name,boat_type,participant_capacity,status,notes,is_active) VALUES(?,?,?,?,?,'AVAILABLE',?,1)",
                      (bid,f"ROW-{bid:02d}",bname,btype,capacity,notes))

        # Stage332: beneficiary bank details plus immutable settlement snapshots.
        for table, columns in {
            "kayak_owners": {"bank_name": "TEXT", "bank_account_number": "TEXT", "bank_account_holder": "TEXT"},
            "kayak_owner_settlements": {"bank_name_snapshot": "TEXT", "bank_account_number_snapshot": "TEXT", "bank_account_holder_snapshot": "TEXT"},
        }.items():
            existing = {row[1] for row in c.execute(f'PRAGMA table_info("{table}")')}
            for column, sql_type in columns.items():
                if column not in existing:
                    c.execute(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {sql_type}')
        # Stage283: seed owner identities and editable boat placeholders from the user's declared fleet count.
        # No operating days, income, opening balances or journal entries are created.
        academy=c.execute("SELECT owner_id FROM kayak_owners WHERE owner_type='ACADEMY' AND owner_name=?",("الأكاديمية",)).fetchone()
        if academy:
            academy_id=int(academy["owner_id"])
        else:
            cur=c.execute("INSERT INTO kayak_owners(owner_name,owner_type,default_share_percent,notes) VALUES(?,?,0,?)",
                          ("الأكاديمية","ACADEMY","مالك داخلي؛ استكمل أسماء المراكب الفعلية"))
            academy_id=int(cur.lastrowid)
        boards=c.execute("SELECT owner_id FROM kayak_owners WHERE lower(owner_name)=lower(?)",("بوردز – Boards and Boats",)).fetchone()
        if boards:
            boards_id=int(boards["owner_id"])
        else:
            account_code="14990000"; suffix=0
            while c.execute("SELECT 1 FROM accounts WHERE account_code=?",(account_code,)).fetchone():
                suffix+=1; account_code=str(14990000+suffix)
            c.execute("INSERT INTO accounts(account_code,account_name,account_type,parent_code,system_managed) VALUES(?,?,? ,?,1)",
                      (account_code,"حساب شركة بوردز – Boards and Boats","LIABILITY","207"))
            pa=c.execute("INSERT INTO party_accounts(party_type,party_id,party_name,account_code) VALUES('OTHER',NULL,?,?)",
                         ("بوردز – Boards and Boats",account_code))
            cur=c.execute("INSERT INTO kayak_owners(owner_name,owner_type,default_share_percent,party_account_id,notes) VALUES(?,?,?,?,?)",
                          ("بوردز – Boards and Boats","EXTERNAL",17,int(pa.lastrowid),"نسبة مبدئية قابلة للتغيير حسب الاتفاق"))
            boards_id=int(cur.lastrowid)
        for owner_id,prefix,name,count in ((academy_id,"AKD","مركب الأكاديمية",13),(boards_id,"BRD","مركب بوردز",17)):
            for n in range(1,count+1):
                code=f"{prefix}-{n:02d}"
                if not c.execute("SELECT 1 FROM kayak_fleet_boats WHERE boat_code=?",(code,)).fetchone():
                    c.execute("INSERT INTO kayak_fleet_boats(boat_code,boat_name,owner_id,notes) VALUES(?,?,?,?)",
                              (code,f"{name} {n:02d}",owner_id,"اسم مؤقت؛ استبدله بالاسم الفعلي من نموذج أصحاب الكاياك"))
        # Stage369: physical boat/equipment exit permissions and return minutes.
        # This is a custody/operational register; it intentionally creates no GL entry.
        c.executescript("""
        CREATE TABLE IF NOT EXISTS asset_exit_permits(
          permit_id INTEGER PRIMARY KEY AUTOINCREMENT,
          permit_no TEXT NOT NULL UNIQUE,
          exit_date TEXT NOT NULL, exit_time TEXT NOT NULL,
          receiving_entity TEXT NOT NULL, receiver_name TEXT NOT NULL,
          national_id TEXT, contact_phone TEXT, job_title TEXT,
          purpose TEXT NOT NULL, destination TEXT, usage_duration TEXT,
          status TEXT NOT NULL DEFAULT 'OUT' CHECK(status IN ('OUT','RETURNED','CANCELLED')),
          return_date TEXT, return_time TEXT, return_received_by TEXT,
          return_receiver_name TEXT, return_condition_summary TEXT,
          notes TEXT, created_by INTEGER REFERENCES users(user_id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_asset_exit_date ON asset_exit_permits(exit_date,status);
        CREATE TABLE IF NOT EXISTS asset_exit_items(
          item_id INTEGER PRIMARY KEY AUTOINCREMENT,
          permit_id INTEGER NOT NULL REFERENCES asset_exit_permits(permit_id) ON DELETE CASCADE,
          item_type TEXT NOT NULL DEFAULT 'OTHER' CHECK(item_type IN ('BOAT','EQUIPMENT','OTHER')),
          asset_ref_id INTEGER,
          item_description TEXT NOT NULL,
          quantity REAL NOT NULL CHECK(quantity>0),
          specifications TEXT, condition_at_exit TEXT NOT NULL,
          condition_at_return TEXT, notes TEXT
        );
        CREATE INDEX IF NOT EXISTS ix_asset_exit_items_permit ON asset_exit_items(permit_id,item_id);
        """)
        _initialize_advanced_reports_schema(c)
        c.executescript("""
        CREATE TABLE IF NOT EXISTS subscription_classification_adjustments(
          adjustment_id INTEGER PRIMARY KEY AUTOINCREMENT,
          sale_id INTEGER NOT NULL UNIQUE REFERENCES subscription_sales(sale_id),
          original_journal_id INTEGER NOT NULL REFERENCES journal_entries(journal_id),
          adjustment_journal_id INTEGER UNIQUE REFERENCES journal_entries(journal_id),
          amount REAL NOT NULL CHECK(amount>0),
          status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','POSTED','NOT_REQUIRED')) ,
          notes TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_subscription_classification_status
          ON subscription_classification_adjustments(status,sale_id);
        """)
        # One-session products are single-session income, not monthly subscriptions.
        # Reclassify prior posted sales with a balanced adjustment entry; closed periods
        # remain pending and are never silently modified. This is idempotent.
        _reclassify_single_session_subscription_journals(c)
        if Path(path) == DB_PATH:
            _seed_corporate_governance_records(c)

def audit(c,user_id,action,obj_type=None,obj_id=None,details=""):
    c.execute("INSERT INTO audit_log(user_id,action,object_type,object_id,details) VALUES(?,?,?,?,?)",
              (user_id,action,obj_type,obj_id,details))

def post_journal(c,jdate,ttype,ref_id,description,lines,user_id=None):
    # Stage 60: a closed accounting date is immutable for every posting path.
    try:
        parsed_jdate=date.fromisoformat(str(jdate))
    except (TypeError,ValueError):
        raise ValueError("تاريخ القيد غير صحيح؛ استخدم YYYY-MM-DD.")
    if parsed_jdate.isoformat()!=str(jdate) or str(jdate)<ACCOUNTING_START_DATE:
        raise ValueError(f"تاريخ القيد يجب ألا يسبق بداية النظام {ACCOUNTING_START_DATE} وبصيغة YYYY-MM-DD.")
    closed=c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(str(jdate),str(jdate))).fetchone()
    if closed:
        raise ValueError("لا يمكن ترحيل قيد بتاريخ داخل فترة محاسبية مغلقة. راجع صلاحية إعادة فتح الفترة.")
    debit=round(sum(float(x[1]) for x in lines),2)
    credit=round(sum(float(x[2]) for x in lines),2)
    if abs(debit-credit)>0.009:
        raise ValueError(f"القيد غير متوازن: مدين {debit:.2f} ودائن {credit:.2f}")
    if debit<=0:
        raise ValueError("لا يمكن ترحيل قيد صفري.")
    cur=c.execute("INSERT INTO journal_entries(journal_date,transaction_type,reference_id,description,created_by) VALUES(?,?,?,?,?)",
                  (jdate,ttype,ref_id,description,user_id))
    jid=cur.lastrowid
    for code,d,cr in lines:
        c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(jid,code,float(d),float(cr)))
    return jid


def update_original_journal_in_transaction(c, journal_id, journal_date, description, lines, user_id=None):
    """Update one posted journal in place; preserve its journal_id and audit the change."""
    day=str(journal_date)
    try:
        parsed=date.fromisoformat(day)
    except (TypeError,ValueError):
        raise ValueError("تاريخ القيد غير صحيح؛ استخدم YYYY-MM-DD.")
    if parsed.isoformat()!=day or day<ACCOUNTING_START_DATE:
        raise ValueError(f"تاريخ القيد يجب ألا يسبق بداية النظام {ACCOUNTING_START_DATE}.")
    if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(day,day)).fetchone():
        raise ValueError("لا يمكن تعديل قيد داخل فترة محاسبية مغلقة.")
    normalized=[]
    for code,debit,credit in lines:
        d=round(float(debit),2); cr=round(float(credit),2)
        if d<0 or cr<0 or (d>0 and cr>0):
            raise ValueError("سطر القيد غير صحيح.")
        if not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND is_active=1",(str(code),)).fetchone():
            raise ValueError(f"الحساب {code} غير موجود أو غير نشط.")
        normalized.append((str(code),d,cr))
    debit=round(sum(x[1] for x in normalized),2); credit=round(sum(x[2] for x in normalized),2)
    if len(normalized)<2 or debit<=0 or abs(debit-credit)>0.009:
        raise ValueError("القيد المعدل غير متوازن أو غير مكتمل.")
    original=c.execute("SELECT * FROM journal_entries WHERE journal_id=?",(int(journal_id),)).fetchone()
    if not original or not int(original["is_posted"]):
        raise ValueError("القيد الأصلي غير موجود أو غير مرحّل.")
    if original["transaction_type"]=="REVERSAL":
        raise ValueError("لا يمكن تعديل قيد عكسي؛ يجب تحديد القيد الأصلي.")
    if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(str(original["journal_date"]),str(original["journal_date"]))).fetchone():
        raise ValueError("لا يمكن تعديل القيد الأصلي لأنه يقع داخل فترة محاسبية مغلقة.")
    old_lines=[dict(r) for r in c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(int(journal_id),))]
    c.execute("UPDATE journal_entries SET journal_date=?,description=? WHERE journal_id=?",(day,str(description),int(journal_id)))
    c.execute("DELETE FROM journal_lines WHERE journal_id=?",(int(journal_id),))
    for code,d,cr in normalized:
        c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(int(journal_id),code,d,cr))
    audit(c,user_id,"UPDATE_ORIGINAL_JOURNAL","journal_entries",int(journal_id),
          f"date {original['journal_date']} -> {day}; old_lines={old_lines}; new_lines={normalized}")
    return int(journal_id)


# Stage 35: audited correction framework. Only explicitly supported fields can be changed.
EDITABLE_FIELDS = {
    "customers": {"customer_name", "phone", "notes"},
    "captains": {"captain_name", "phone", "is_active"},
    "boats": {"boat_name", "boat_type", "participant_capacity", "status", "notes", "is_active"},
    "revenues": {"revenue_date", "description", "customer_name"},
    "expenses": {"expense_date", "description"},
    "subscription_sales": {"sale_date", "customer_name", "expiry_date", "status"},
    "captain_payments": {"notes"},
     "reservations": {"reservation_date", "reservation_time", "participants", "status", "notes",
                     "group_name", "supervisor_name", "contact_phone", "entity_type", "entity_name",
                     "event_location", "governorate"},
    "operation_permits": {"operation_date", "participants", "kayak_count", "external_boats_count", "external_boat_cost", "status", "notes"},
    "rowing_sessions": {"session_date", "start_time", "end_time", "notes", "status"},
    "equipment_inventory": {"equipment_name", "unit", "minimum_quantity", "condition_status", "notes"},
    "subscription_attendance": {"attendance_date", "activity_name", "notes"},
}
DATE_FIELDS = {"revenues":"revenue_date", "expenses":"expense_date", "subscription_sales":"sale_date",
               "reservations":"reservation_date",
               "operation_permits":"operation_date", "rowing_sessions":"session_date", "subscription_attendance":"attendance_date"}

def edit_record(table, record_id, changes, user_id, reason="", path=DB_PATH):
    """Audited edit with linked journal-date synchronization for supported financial records.
    Amount/account edits are deliberately excluded until reversal-and-repost workflows are implemented.
    """
    if table not in EDITABLE_FIELDS:
        raise ValueError("هذا النوع من السجلات غير مدعوم للتعديل الآمن.")
    if not isinstance(changes, dict) or not changes:
        raise ValueError("لم يتم تحديد بيانات للتعديل.")
    unknown=set(changes)-EDITABLE_FIELDS[table]
    if unknown:
        raise ValueError("لا يسمح بتعديل هذه الحقول من شاشة التصحيح: "+", ".join(sorted(unknown)))
    # Admin edits do not require a user-entered reason; the audit log stores
    # the changed fields and before/after values automatically.
    reason = str(reason or "").strip()[:500]

    # Stage 102: normalize and validate operational values before opening the
    # write transaction. SQLite's permissive typing must not accept text in
    # numeric fields or silently store negative capacities/counts.
    changes = dict(changes)
    integer_rules = {
        "participant_capacity": (1, "السعة"),
        "participants": (1, "عدد المشاركين"),
        "kayak_count": (0, "عدد الكاياك"),
        "external_boats_count": (0, "عدد المراكب الخارجية"),
        "is_active": (0, "حالة التفعيل"),
    }
    decimal_rules = {
        "quantity": (0.0, "الكمية"),
        "minimum_quantity": (0.0, "حد تنبيه إعادة الطلب"),
        "external_boat_cost": (0.0, "تكلفة تأجير المراكب الخارجية"),
    }
    for field, value in list(changes.items()):
        if field in integer_rules:
            minimum, label = integer_rules[field]
            try:
                number = float(str(value).strip())
                if not number.is_integer():
                    raise ValueError
                number = int(number)
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"{label}: أدخل رقمًا صحيحًا.")
            if number < minimum or (field == "is_active" and number not in (0, 1)):
                allowed = "0 أو 1" if field == "is_active" else f"لا يقل عن {minimum}"
                raise ValueError(f"{label}: القيمة {allowed}.")
            changes[field] = number
        elif field in decimal_rules:
            minimum, label = decimal_rules[field]
            try:
                number = float(str(value).strip())
                if not __import__("math").isfinite(number):
                    raise ValueError
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"{label}: أدخل قيمة رقمية صحيحة.")
            if number < minimum:
                raise ValueError(f"{label}: لا تقبل قيمة سالبة.")
            changes[field] = number
        elif isinstance(value, str):
            if "\x00" in value:
                raise ValueError("لا يمكن حفظ نص يحتوي على محرف غير صالح.")
            if len(value) > 4000:
                raise ValueError("النص المدخل طويل جدًا؛ الحد الأقصى 4000 حرف.")
            changes[field] = value.strip() if field not in {"notes", "description"} else value.strip()

    date_field=DATE_FIELDS.get(table)
    if table == "subscription_sales" and "expiry_date" in changes:
        from datetime import datetime
        raw_exp=str(changes["expiry_date"])
        parsed_exp=None
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
            try: parsed_exp=datetime.strptime(raw_exp,fmt).date(); break
            except ValueError: pass
        if parsed_exp is None: raise ValueError("صيغة تاريخ الانتهاء غير صحيحة.")
        changes=dict(changes); changes["expiry_date"]=parsed_exp.isoformat()
    if date_field and date_field in changes:
        from datetime import datetime
        raw=str(changes[date_field])
        parsed=None
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
            try: parsed=datetime.strptime(raw,fmt).date(); break
            except ValueError: pass
        if parsed is None: raise ValueError("صيغة التاريخ غير صحيحة.")
        changes=dict(changes); changes[date_field]=parsed.isoformat()
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        pk_map={"captain_payments":"payment_id","subscription_sales":"sale_id","rowing_sessions":"rowing_session_id","operation_permits":"permit_id","equipment_inventory":"equipment_id","subscription_attendance":"attendance_id"}
        pk=pk_map.get(table,table[:-1]+"_id")
        row=c.execute(f"SELECT * FROM {table} WHERE {pk}=?",(record_id,)).fetchone()
        if not row: raise ValueError("السجل المطلوب غير موجود.")
        if table in {'revenues','expenses'} and c.execute("SELECT 1 FROM source_financial_corrections WHERE source_type=? AND source_id=?",('REVENUE' if table=='revenues' else 'EXPENSE',int(record_id))).fetchone():
            raise ValueError("هذا السجل خضع لتصحيح مالي مرتبط بالقيود؛ يلزم إجراء مراجعة قبل أي تعديل إضافي.")
        # Never rewrite a posted journal date through the generic CRUD editor.
        # Financial source dates must go through a reversal-and-repost workflow.
        journal_linked_tables={"revenues","expenses","subscription_sales","captain_payments","rowing_sessions"}
        financial_date_fields={"revenue_date","expense_date","sale_date","payment_date","session_date"}
        if table in journal_linked_tables and financial_date_fields.intersection(changes):
            raise ValueError("لا يجوز تعديل تاريخ عملية مالية مرتبطة بقيد مرحّل من شاشة التعديل العامة؛ استخدم مسار التصحيح المحاسبي بقيد عكسي وإعادة ترحيل.")
        before={k:row[k] for k in changes}
        assignments=", ".join(f"{k}=?" for k in changes)
        key={'captain_payments':'payment_id','subscription_sales':'sale_id','rowing_sessions':'rowing_session_id','operation_permits':'permit_id','equipment_inventory':'equipment_id','subscription_attendance':'attendance_id'}.get(table,table[:-1]+'_id')
        c.execute(f"UPDATE {table} SET {assignments} WHERE {key}=?",tuple(changes.values())+(record_id,))
        # Keep journal dates aligned with the originating source record. Never rewrite journal amounts/accounts.
        if date_field and date_field in changes:
            ref_types={"revenues":["REVENUE","WAFFARHA_RECEIVABLE"],"expenses":["EXPENSE"],
                       "subscription_sales":["SUBSCRIPTION"],"captain_payments":["CAPTAIN_WAGE","ROWING_WAGE_SETTLEMENT"],
                       "rowing_sessions":["ROWING_SESSION_WAGE"]}
            types=ref_types.get(table,[])
            if table=="captain_payments":
                c.execute("UPDATE journal_entries SET journal_date=? WHERE reference_id=? AND transaction_type IN (?,?)",(changes[date_field],record_id,*types))
                if row['expense_id']:
                    c.execute("UPDATE expenses SET expense_date=? WHERE expense_id=?",(changes[date_field],row['expense_id']))
                    c.execute("UPDATE journal_entries SET journal_date=? WHERE reference_id=? AND transaction_type='EXPENSE'",(changes[date_field],row['expense_id']))
            elif table=="rowing_sessions":
                if row['wage_journal_id']:
                    c.execute("UPDATE journal_entries SET journal_date=? WHERE journal_id=?",(changes[date_field],row['wage_journal_id']))
            elif types:
                marks=','.join('?' for _ in types)
                c.execute(f"UPDATE journal_entries SET journal_date=? WHERE reference_id=? AND transaction_type IN ({marks})",(changes[date_field],record_id,*types))
        for field,new_value in changes.items():
            c.execute("INSERT INTO audit_log(user_id,action,object_type,object_id,details) VALUES(?,?,?,?,?)",
                      (user_id,"EDIT",table,record_id,f"{field}: {before[field]!r} -> {new_value!r}" + (f"; ملاحظة: {reason}" if reason else "")))
        return {"before":before,"after":changes}

def reverse_journal_entry(original_journal_id, reversal_date, reason, user_id, path=DB_PATH):
    """Legacy API name: cancel the original journal in place; never create a reversal entry."""
    if not reason or not str(reason).strip(): raise ValueError("سبب إلغاء القيد مطلوب.")
    try: day=date.fromisoformat(str(reversal_date)).isoformat()
    except (TypeError,ValueError): raise ValueError("تاريخ الإلغاء غير صحيح؛ استخدم YYYY-MM-DD.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("CREATE TABLE IF NOT EXISTS journal_cancellations (cancellation_id INTEGER PRIMARY KEY AUTOINCREMENT, original_journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id), cancellation_date TEXT NOT NULL, reason TEXT NOT NULL, created_by INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        original=c.execute("SELECT * FROM journal_entries WHERE journal_id=?",(int(original_journal_id),)).fetchone()
        if not original: raise ValueError("القيد الأصلي غير موجود.")
        if not int(original['is_posted']): raise ValueError("القيد الأصلي غير نشط بالفعل.")
        if original['transaction_type']=='REVERSAL': raise ValueError("لا يمكن إلغاء قيد عكسي تاريخي؛ راجع القيد الأصلي.")
        if day<str(original['journal_date']): raise ValueError("تاريخ الإلغاء لا يجوز أن يسبق تاريخ القيد الأصلي.")
        for check_day in (day,str(original['journal_date'])):
            period=c.execute("SELECT status FROM accounting_periods WHERE date_from<=? AND date_to>=? ORDER BY date_from DESC LIMIT 1",(check_day,check_day)).fetchone()
            if period and period['status']=='CLOSED': raise ValueError("لا يمكن الإلغاء داخل فترة محاسبية مغلقة.")
        lines=c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(int(original_journal_id),)).fetchall()
        debit=round(sum(float(x['debit']) for x in lines),2); credit=round(sum(float(x['credit']) for x in lines),2)
        if len(lines)<2 or debit<=0 or abs(debit-credit)>0.009: raise ValueError("القيد الأصلي غير متوازن أو غير مكتمل.")
        cur=c.execute("INSERT INTO journal_cancellations(original_journal_id,cancellation_date,reason,created_by) VALUES(?,?,?,?)",(int(original_journal_id),day,str(reason).strip(),user_id))
        c.execute("UPDATE journal_entries SET is_posted=0 WHERE journal_id=?",(int(original_journal_id),))
        audit(c,user_id,"CANCEL_ORIGINAL_JOURNAL","journal_entries",int(original_journal_id),f"cancellation_id={cur.lastrowid}; date={day}; reason={reason}; no_reversal=true")
        return {"cancellation_id":int(cur.lastrowid),"original_journal_id":int(original_journal_id),"reversal_journal_id":None,"amount":debit,"cancellation_date":day,"reason":str(reason).strip()}


def journal_correction_history(original_journal_id=None, path=DB_PATH):
    with get_connection(path) as c:
        sql = """SELECT x.*, o.journal_date original_date, o.description original_description,
                 r.journal_date reversal_date, r.description reversal_description
                 FROM journal_corrections x
                 JOIN journal_entries o ON o.journal_id=x.original_journal_id
                 JOIN journal_entries r ON r.journal_id=x.reversal_journal_id"""
        params=()
        if original_journal_id is not None:
            sql += " WHERE x.original_journal_id=?"
            params=(int(original_journal_id),)
        sql += " ORDER BY x.correction_id DESC"
        return [dict(row) for row in c.execute(sql, params)]


def audit_history(table, record_id, path=DB_PATH):
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("SELECT * FROM audit_log WHERE object_type=? AND object_id=? ORDER BY audit_id DESC",(table,record_id))]

def assign_customer_segment(customer_id, segment_code, user_id=None, path=DB_PATH, source="MANUAL"):
    segment=str(segment_code or "").strip().upper()
    if segment not in {"KAYAK","ROWING"}:
        raise ValueError("نوع ملف العميل يجب أن يكون KAYAK أو ROWING.")
    with get_connection(path) as c:
        if not c.execute("SELECT 1 FROM customers WHERE customer_id=?",(int(customer_id),)).fetchone():
            raise ValueError("ملف العميل غير موجود.")
        c.execute("INSERT OR IGNORE INTO customer_segments(customer_id,segment_code,assigned_by,source) VALUES(?,?,?,?)",
                  (int(customer_id),segment,user_id,source))
        audit(c,user_id,"ASSIGN_SEGMENT","customer_segments",int(customer_id),f"segment={segment}; source={source}") if user_id else None
        return True

def update_customer_profile(customer_id, data, user_id=None, path=DB_PATH):
    """Atomically update customer contact fields and manual segment tags with audit history."""
    cid=int(customer_id)
    allowed={"customer_name","phone","email","address","tax_number","notes","whatsapp_opt_in"}
    changes={k:data[k] for k in allowed if k in data}
    if not str(changes.get("customer_name", "")).strip():
        raise ValueError("اسم العميل مطلوب.")
    if "whatsapp_opt_in" in changes:
        changes["whatsapp_opt_in"]=int(bool(changes["whatsapp_opt_in"]))
    raw=data.get("manual_segments", [])
    if isinstance(raw,str): raw=[raw] if raw.strip() else []
    segments=[]
    for value in (raw or []):
        code=str(value or "").strip().upper()
        if code and code not in {"KAYAK","ROWING"}:
            raise ValueError("تصنيف العميل غير صحيح.")
        if code and code not in segments: segments.append(code)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT * FROM customers WHERE customer_id=?",(cid,)).fetchone()
        if not row: raise ValueError("ملف العميل غير موجود.")
        for field,value in changes.items():
            before=row[field]
            if before != value:
                if field=="whatsapp_opt_in":
                    c.execute("UPDATE customers SET whatsapp_opt_in=?, whatsapp_opt_in_at=CASE WHEN ?=1 THEN COALESCE(whatsapp_opt_in_at,CURRENT_TIMESTAMP) ELSE NULL END WHERE customer_id=?",(value,value,cid))
                else:
                    c.execute(f"UPDATE customers SET {field}=? WHERE customer_id=?",(value,cid))
                    if field=="customer_name":
                        c.execute("UPDATE party_accounts SET party_name=? WHERE party_type='CUSTOMER' AND party_id=?",(str(value).strip(),cid))
                        c.execute("UPDATE accounts SET account_name=? WHERE account_code=(SELECT account_code FROM party_accounts WHERE party_type='CUSTOMER' AND party_id=?)",("حساب عميل - "+str(value).strip(),cid))
                audit(c,user_id,"UPDATE","customers",cid,f"{field}: {before!r} -> {value!r}")
        before_segments=[r[0] for r in c.execute("SELECT segment_code FROM customer_segments WHERE customer_id=? AND source='MANUAL' ORDER BY segment_code",(cid,))]
        if before_segments != sorted(segments):
            c.execute("DELETE FROM customer_segments WHERE customer_id=? AND source='MANUAL'",(cid,))
            for code in segments:
                c.execute("INSERT INTO customer_segments(customer_id,segment_code,assigned_by,source) VALUES(?,?,?,'MANUAL')",(cid,code,user_id))
            audit(c,user_id,"UPDATE_SEGMENTS","customers",cid,f"manual_segments: {','.join(before_segments)} -> {','.join(sorted(segments))}")
        effective=[r[0] for r in c.execute("SELECT segment_code FROM customer_segments WHERE customer_id=? ORDER BY segment_code",(cid,))]
        return {"customer_id":cid,"manual_segments":sorted(segments),"effective_segments":effective}

def set_customer_manual_segments(customer_id, segment_codes, user_id=None, path=DB_PATH):
    """Replace only manually assigned customer segments; preserve operationally-derived classifications."""
    try:
        cid=int(customer_id)
    except (TypeError, ValueError):
        raise ValueError("رقم العميل غير صحيح.")
    if isinstance(segment_codes, str):
        segment_codes=[segment_codes] if segment_codes.strip() else []
    normalized=[]
    for value in (segment_codes or []):
        code=str(value or "").strip().upper()
        if code and code not in {"KAYAK", "ROWING"}:
            raise ValueError("تصنيف العميل غير صحيح.")
        if code and code not in normalized:
            normalized.append(code)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM customers WHERE customer_id=?", (cid,)).fetchone():
            raise ValueError("ملف العميل غير موجود.")
        before=[r[0] for r in c.execute("SELECT segment_code FROM customer_segments WHERE customer_id=? AND source='MANUAL' ORDER BY segment_code", (cid,))]
        c.execute("DELETE FROM customer_segments WHERE customer_id=? AND source='MANUAL'", (cid,))
        for code in normalized:
            c.execute("INSERT INTO customer_segments(customer_id,segment_code,assigned_by,source) VALUES(?,?,?,'MANUAL')", (cid,code,user_id))
        audit(c,user_id,"UPDATE_SEGMENTS","customers",cid,f"manual_segments: {','.join(before)} -> {','.join(normalized)}")
        effective=[r[0] for r in c.execute("SELECT segment_code FROM customer_segments WHERE customer_id=? ORDER BY segment_code", (cid,))]
        return {"manual_segments":normalized,"effective_segments":effective}

def customer_segment_list(segment_code, path=DB_PATH):
    segment=str(segment_code or "").strip().upper()
    if segment not in {"KAYAK","ROWING"}:
        raise ValueError("نوع القائمة غير صحيح.")
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("""SELECT cu.*,
            CASE WHEN EXISTS(SELECT 1 FROM customer_segments x WHERE x.customer_id=cu.customer_id AND x.segment_code='KAYAK') THEN 'كاياك' ELSE '' END kayak_flag,
            CASE WHEN EXISTS(SELECT 1 FROM customer_segments x WHERE x.customer_id=cu.customer_id AND x.segment_code='ROWING') THEN 'تجديف' ELSE '' END rowing_flag
            FROM customers cu JOIN customer_segments cs ON cs.customer_id=cu.customer_id
            WHERE cs.segment_code=? ORDER BY cu.customer_name,cu.customer_id""",(segment,))]

def add_customer(data,path=DB_PATH,user_id=None):
    name=str(data.get("customer_name"," ")).strip()
    if not name: raise ValueError("اسم العميل مطلوب.")
    phone=str(data.get("phone","")).strip()
    opt_in=int(bool(data.get("whatsapp_opt_in",False)))
    segment=str(data.get("segment_code","") or "").strip().upper()
    if segment and segment not in {"KAYAK","ROWING"}: raise ValueError("نوع ملف العميل غير صحيح.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        cur=c.execute("INSERT INTO customers(customer_name,phone,notes,email,address,tax_number,whatsapp_opt_in,whatsapp_opt_in_at) VALUES(?,?,?,?,?,?,?,CASE WHEN ?=1 THEN CURRENT_TIMESTAMP ELSE NULL END)",
                      (name,phone,data.get("notes",""),data.get("email",""),data.get("address",""),data.get("tax_number",""),opt_in,opt_in))
        customer_id=cur.lastrowid
        # Customers are operational records, not automatic receivable accounts.
        # Kayak cash/bank/Vodafone collections are journaled directly to the revenue account.
        if segment:
            c.execute("INSERT INTO customer_segments(customer_id,segment_code,assigned_by,source) VALUES(?,?,?,'MANUAL')",
                      (customer_id,segment,user_id))
        if data.get("visit_date"):
            visit_date=str(data["visit_date"])
            datetime.strptime(visit_date,"%Y-%m-%d")
            activity=str(data.get("visit_activity") or ("ROWING" if segment=="ROWING" else "KAYAKING")).upper()
            party_size=int(data.get("party_size",1) or 1)
            if party_size<1 or party_size>100: raise ValueError("عدد الأفراد يجب أن يكون من 1 إلى 100.")
            c.execute("INSERT INTO customer_visits(customer_id,visit_date,activity_code,party_size,notes,created_by) VALUES(?,?,?,?,?,?)",
                      (customer_id,visit_date,activity,party_size,data.get("visit_notes",""),user_id))
        audit(c,user_id,"CREATE","customers",customer_id,"إضافة ملف عميل" + (f"؛ النوع={segment}" if segment else "")) if user_id else None
        return customer_id

def delete_customer(customer_id, user_id=None, path=DB_PATH):
    """Delete a duplicate customer only when no operational records depend on it.

    A verified SQLite backup is created first. Visit and segment metadata are
    removed with the customer; bookings, subscriptions, attendance and other
    operational history are never cascaded or silently discarded.
    """
    customer_id = int(customer_id)
    # Verify the backup before touching the live database.
    backup_path = create_backup(path)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        customer = c.execute(
            "SELECT customer_id, customer_name FROM customers WHERE customer_id=?",
            (customer_id,),
        ).fetchone()
        if customer is None:
            raise ValueError("ملف العميل غير موجود أو سبق حذفه.")

        # Discover every declared FK to customers instead of relying on a
        # brittle hand-maintained list of tables.
        linked = []
        tables = [r[0] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )]
        for table in tables:
            if table == "customers":
                continue
            safe_metadata = table in {"customer_segments", "customer_visits"}
            for fk in c.execute(f'PRAGMA foreign_key_list("{table}")').fetchall():
                if str(fk[2]).lower() != "customers":
                    continue
                column = str(fk[3])
                count = c.execute(
                    f'SELECT COUNT(*) FROM "{table}" WHERE "{column}"=?',
                    (customer_id,),
                ).fetchone()[0]
                if count and not safe_metadata:
                    linked.append((table, int(count)))

        if linked:
            details = "، ".join(f"{table}: {count}" for table, count in linked)
            raise ValueError(
                "لا يمكن حذف هذا العميل مباشرة لوجود سجلات تشغيلية مرتبطة به "
                f"({details}). احتفظ بالسجلات أو عالجها أولاً؛ لم يتم حذف أي بيانات."
            )

        c.execute("DELETE FROM customer_visits WHERE customer_id=?", (customer_id,))
        c.execute("DELETE FROM customer_segments WHERE customer_id=?", (customer_id,))
        c.execute("DELETE FROM customers WHERE customer_id=?", (customer_id,))
        audit(c, user_id, "DELETE", "customers", customer_id,
              f"حذف ملف العميل المكرر: {customer['customer_name']}؛ backup={backup_path.name}")
        return {"customer_id": customer_id, "customer_name": customer["customer_name"],
                "backup_path": str(backup_path)}


def record_customer_visit(customer_id, visit_date, activity_code, party_size=1, user_id=None, notes="", path=DB_PATH):
    """Record a dated customer visit and group size for retention/follow-up."""
    datetime.strptime(str(visit_date), "%Y-%m-%d")
    activity=str(activity_code or "").strip().upper()
    if activity not in {"ROWING","KAYAKING","ERGOMETER","LANCH","SUP","YOGA","OTHER"}:
        raise ValueError("نوع النشاط غير صحيح.")
    count=int(party_size)
    if not 1 <= count <= 100:
        raise ValueError("عدد الأفراد يجب أن يكون من 1 إلى 100.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM customers WHERE customer_id=? AND COALESCE(is_active,1)=1",(int(customer_id),)).fetchone():
            raise ValueError("ملف العميل غير موجود أو غير نشط.")
        cur=c.execute("INSERT INTO customer_visits(customer_id,visit_date,activity_code,party_size,notes,created_by) VALUES(?,?,?,?,?,?)",
                      (int(customer_id),str(visit_date),activity,count,notes,user_id))
        segment="ROWING" if activity=="ROWING" else "KAYAK" if activity=="KAYAKING" else None
        if segment:
            c.execute("INSERT OR IGNORE INTO customer_segments(customer_id,segment_code,assigned_by,source) VALUES(?,?,?,'RECEPTION_VISIT')",
                      (int(customer_id),segment,user_id))
        audit(c,user_id,"CREATE","customer_visits",cur.lastrowid,
              f"customer_id={customer_id}; activity={activity}; party_size={count}")
        return cur.lastrowid


def customer_activity_history(customer_id, path=DB_PATH):
    """Return visit history plus latest actual rowing attendance summary."""
    with get_connection(path) as c:
        customer=c.execute("SELECT customer_id,customer_name,phone FROM customers WHERE customer_id=?",(int(customer_id),)).fetchone()
        if not customer: raise ValueError("ملف العميل غير موجود.")
        visits=[dict(r) for r in c.execute("SELECT * FROM customer_visits WHERE customer_id=? ORDER BY visit_date DESC,visit_id DESC LIMIT 200",(int(customer_id),))]
        rowing=c.execute("""SELECT rs.session_date,rs.participant_count,rs.start_time,rs.end_time,rs.rowing_session_id,
            cp.captain_name,b.boat_name
            FROM rowing_session_participants p JOIN rowing_sessions rs USING(rowing_session_id)
            LEFT JOIN captains cp USING(captain_id) LEFT JOIN boats b USING(boat_id)
            WHERE p.customer_id=? AND rs.status='COMPLETED'
            ORDER BY rs.session_date DESC,rs.rowing_session_id DESC LIMIT 1""",(int(customer_id),)).fetchone()
        return {"customer":dict(customer),"visits":visits,"last_rowing":dict(rowing) if rowing else None}


def update_contact_profile(kind, record_id, data, user_id, path=DB_PATH):
    """Update customer/captain contact details and consent with an audit trail."""
    config={"customers":("customer_id",("customer_name","phone","email","notes","whatsapp_opt_in")),
            "captains":("captain_id",("captain_name","phone","email","national_id","whatsapp_opt_in"))}
    if kind not in config: raise ValueError("نوع الملف غير مدعوم.")
    pk, allowed=config[kind]
    changes={k:data[k] for k in allowed if k in data}
    if not changes: raise ValueError("لا توجد بيانات لتعديلها.")
    name_field="customer_name" if kind=="customers" else "captain_name"
    if name_field in changes and not str(changes[name_field]).strip(): raise ValueError("الاسم مطلوب.")
    if "whatsapp_opt_in" in changes: changes["whatsapp_opt_in"]=int(bool(changes["whatsapp_opt_in"]))
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute(f"SELECT * FROM {kind} WHERE {pk}=?",(record_id,)).fetchone()
        if not row: raise ValueError("الملف المطلوب غير موجود.")
        before={k:row[k] for k in changes}
        sets=", ".join(f"{k}=?" for k in changes)
        c.execute(f"UPDATE {kind} SET {sets}"+(", whatsapp_opt_in_at=CASE WHEN ?=1 THEN COALESCE(whatsapp_opt_in_at,CURRENT_TIMESTAMP) ELSE NULL END" if "whatsapp_opt_in" in changes else "")+f" WHERE {pk}=?",
                  tuple(changes.values())+((changes["whatsapp_opt_in"],) if "whatsapp_opt_in" in changes else ())+ (record_id,))
        for field,value in changes.items():
            audit(c,user_id,"UPDATE",kind,record_id,f"{field}: {before[field]!r} -> {value!r}")
        return {"before":before,"after":changes}

def update_master_record(kind, record_id, data, user_id=None, path=DB_PATH):
    """Safely edit non-financial master data with allow-listed fields and audit trail."""
    configs = {
        "boats": ("boat_id", {"boat_code", "boat_name", "boat_type", "participant_capacity", "status", "notes"}),
        "suppliers": ("supplier_id", {"supplier_name", "phone", "email", "national_id", "tax_number", "address", "notes"}),
        "captains": ("captain_id", {"captain_name", "phone", "email", "national_id", "whatsapp_opt_in"}),
    }
    if kind not in configs:
        raise ValueError("نوع السجل غير مدعوم للتعديل.")
    pk, allowed = configs[kind]
    changes = {k: v for k, v in data.items() if k in allowed}
    if not changes:
        raise ValueError("لا توجد حقول مسموح بتعديلها.")
    name_field = {"boats": "boat_name", "suppliers": "supplier_name", "captains": "captain_name"}[kind]
    if name_field in changes and not str(changes[name_field] or "").strip():
        raise ValueError("الاسم مطلوب.")
    if kind == "boats" and "participant_capacity" in changes:
        try: capacity = int(changes["participant_capacity"])
        except (TypeError, ValueError): raise ValueError("سعة المركب يجب أن تكون رقمًا صحيحًا.")
        if str(changes["participant_capacity"]).strip() != str(capacity) or capacity < 1 or capacity > 100:
            raise ValueError("سعة المركب يجب أن تكون من 1 إلى 100.")
        changes["participant_capacity"] = capacity
    if kind == "captains" and "whatsapp_opt_in" in changes:
        changes["whatsapp_opt_in"] = int(bool(changes["whatsapp_opt_in"]))
    if kind == "boats" and "boat_code" in changes:
        changes["boat_code"] = str(changes["boat_code"] or "").strip() or None
    for field in (name_field, "phone", "email", "tax_number", "address", "notes", "boat_type", "status"):
        if field in changes and changes[field] is not None:
            changes[field] = str(changes[field]).strip()
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(f'SELECT * FROM "{kind}" WHERE "{pk}"=?', (int(record_id),)).fetchone()
        if row is None:
            raise ValueError("السجل المطلوب غير موجود.")
        before = {k: row[k] for k in changes}
        sets = ", ".join(f'"{k}"=?' for k in changes)
        sql = f'UPDATE "{kind}" SET {sets}'
        params = list(changes.values())
        if kind == "captains" and "whatsapp_opt_in" in changes:
            sql += ", whatsapp_opt_in_at=CASE WHEN ?=1 THEN COALESCE(whatsapp_opt_in_at,CURRENT_TIMESTAMP) ELSE NULL END"
            params.append(changes["whatsapp_opt_in"])
        sql += f' WHERE "{pk}"=?'
        params.append(int(record_id))
        c.execute(sql, tuple(params))
        for field, value in changes.items():
            audit(c, user_id, "UPDATE", kind, int(record_id), f"{field}: {before[field]!r} -> {value!r}")
        return {"before": before, "after": changes}


def set_master_record_active(kind, record_id, active, user_id=None, path=DB_PATH):
    """Archive/restore master records; never physically delete linked operational masters."""
    if kind not in {"captains", "suppliers", "boats"}:
        raise ValueError("نوع السجل غير مدعوم للإيقاف أو الاستعادة.")
    active = bool(active)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(f'SELECT * FROM "{kind}" WHERE {"captain_id" if kind == "captains" else "supplier_id" if kind == "suppliers" else "boat_id"}=?', (int(record_id),)).fetchone()
        if row is None:
            raise ValueError("السجل المطلوب غير موجود.")
        if kind == "boats":
            old = row["status"]
            new = "AVAILABLE" if active else "INACTIVE"
            # Keep both the operational status and the common active flag in sync.
            c.execute("UPDATE boats SET status=?, is_active=? WHERE boat_id=?", (new, int(active), int(record_id)))
        else:
            pk = "captain_id" if kind == "captains" else "supplier_id"
            old = int(row["is_active"])
            new = int(active)
            c.execute(f'UPDATE "{kind}" SET is_active=? WHERE "{pk}"=?', (new, int(record_id)))
        audit(c, user_id, "RESTORE" if active else "DEACTIVATE", kind, int(record_id), f"active/status: {old!r} -> {new!r}")
        return {"record_id": int(record_id), "active": active, "previous": old, "current": new}


def add_boat(data,path=DB_PATH):
    capacity=int(data.get("participant_capacity",1))
    if capacity<1: raise ValueError("سعة المركب يجب أن تكون واحدًا على الأقل.")
    with get_connection(path) as c:
        cur=c.execute("INSERT INTO boats(boat_code,boat_name,boat_type,participant_capacity,status,notes) VALUES(?,?,?,?,?,?)",
                      (data.get("boat_code") or None,data["boat_name"],data.get("boat_type","KAYAK"),capacity,
                       data.get("status","AVAILABLE"),data.get("notes","")))
        return cur.lastrowid

def add_reservation(data,user_id,path=DB_PATH):
    participants=int(data["participants"])
    if participants<1: raise ValueError("عدد المشاركين يجب أن يكون أكبر من صفر.")
    unit_price=round(float(data.get("unit_price",0) or 0),2)
    entered_total=round(float(data.get("total_amount",0) or 0),2)
    amount=round(unit_price*participants,2) if unit_price>0 else entered_total
    if unit_price<0 or entered_total<0: raise ValueError("المبلغ لا يمكن أن يكون سالبًا.")
    discount_type=str(data.get("discount_type","NONE") or "NONE").upper()
    discount_value=round(float(data.get("discount_value",0) or 0),2)
    if discount_value<0: raise ValueError("الخصم المقترح لا يمكن أن يكون سالبًا.")
    if discount_type not in {"NONE","PERCENT","AMOUNT"}: raise ValueError("نوع الخصم غير صحيح.")
    if discount_type=="PERCENT" and discount_value>100: raise ValueError("نسبة الخصم لا يمكن أن تتجاوز 100%.")
    discount_amount=round(amount*discount_value/100,2) if discount_type=="PERCENT" else (min(amount,discount_value) if discount_type=="AMOUNT" else 0)
    net_amount=round(max(0,amount-discount_amount),2)
    paid_amount=round(float(data.get("paid_amount",0) or 0),2)
    if paid_amount<0 or paid_amount>net_amount: raise ValueError("المبلغ المدفوع يجب أن يكون بين صفر وصافي المطلوب.")
    remaining_amount=round(net_amount-paid_amount,2)
    booking_type=str(data.get("booking_type","INDIVIDUAL")).upper()
    if booking_type not in {"INDIVIDUAL","GROUP"}: raise ValueError("نوع الحجز يجب أن يكون أفراد أو مجموعة.")
    supervisor=str(data.get("supervisor_name","") or "").strip()
    phone=str(data.get("contact_phone","") or "").strip()
    if booking_type=="GROUP" and not str(data.get("group_name","") or "").strip():
        raise ValueError("أدخل اسم المجموعة.")
    if supervisor and not phone: raise ValueError("أدخل رقم التواصل الخاص بالمشرف.")
    try: datetime.strptime(data["reservation_date"],"%Y-%m-%d")
    except (TypeError,ValueError): raise ValueError("تاريخ الحجز غير صحيح.")
    with get_connection(path) as c:
        cur=c.execute("""INSERT INTO reservations(reservation_date,reservation_time,customer_id,activity_id,participants,total_amount,status,notes,created_by,booking_type,group_name,supervisor_name,contact_phone,booking_day,
            unit_price,discount_type,discount_value,discount_amount,net_amount,paid_amount,remaining_amount,discount_status,entity_type,entity_name,event_location,governorate)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(data["reservation_date"],data.get("reservation_time",""),data.get("customer_id"),
            data.get("activity_id"),participants,amount,data.get("status","CONFIRMED"),data.get("notes",""),user_id,booking_type,
            data.get("group_name") or None,supervisor or None,phone or None,data.get("booking_day") or None,
            unit_price,discount_type,discount_value,discount_amount,net_amount,paid_amount,remaining_amount,
            data.get("discount_status",("NONE" if discount_type=="NONE" else "PROPOSED")),data.get("entity_type") or None,data.get("entity_name") or None,
            data.get("event_location") or None,data.get("governorate") or None))
        rid=cur.lastrowid
        if data.get("customer_id") and data.get("activity_id"):
            activity_name=c.execute("SELECT UPPER(activity_name) FROM activities WHERE activity_id=?",(data["activity_id"],)).fetchone()
            segment={"KAYAKING":"KAYAK","ROWING":"ROWING"}.get(activity_name[0] if activity_name else "")
            if segment:
                c.execute("INSERT OR IGNORE INTO customer_segments(customer_id,segment_code,assigned_by,source) VALUES(?,?,?,'RESERVATION')",
                          (int(data["customer_id"]),segment,user_id))
        audit(c,user_id,"CREATE","reservations",rid,
              f"booking_type={booking_type};participants={participants};gross={amount};discount={discount_amount};net={net_amount};entity={data.get('entity_name') or ''}")
        return rid


def approve_reservation_discount(reservation_id, user_id, reason="", path=DB_PATH):
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT * FROM reservations WHERE reservation_id=?",(int(reservation_id),)).fetchone()
        if not r: raise ValueError("الحجز غير موجود.")
        if r["discount_status"]=="APPROVED": raise ValueError("تم اعتماد خصم هذا الحجز من قبل.")
        if r["discount_status"] not in {"PROPOSED","NONE"}: raise ValueError("حالة الخصم لا تسمح بالاعتماد.")
        c.execute("UPDATE reservations SET discount_status='APPROVED',discount_approved_by=?,discount_approved_at=CURRENT_TIMESTAMP WHERE reservation_id=?",(user_id,int(reservation_id)))
        audit(c,user_id,"APPROVE_DISCOUNT","reservations",int(reservation_id),reason or "اعتماد الخصم المقترح")
        return dict(c.execute("SELECT * FROM reservations WHERE reservation_id=?",(int(reservation_id),)).fetchone())

def record_reservation_deposit(data, user_id, path=DB_PATH):
    amount=round(float(data.get("amount",0) or 0),2)
    if amount<=0: raise ValueError("قيمة العربون يجب أن تكون أكبر من صفر.")
    try: datetime.strptime(str(data["deposit_date"]),"%Y-%m-%d")
    except (KeyError,TypeError,ValueError): raise ValueError("تاريخ العربون غير صحيح.")
    method=str(data.get("payment_method","Cash")).strip().lower()
    account_map={"cash":"101","نقدي":"101","bank":"102","bank transfer":"102","تحويل بنكي":"102","vodafone":"104","vodafone cash":"104","فودافون كاش":"104"}
    account=account_map.get(method)
    if not account: raise ValueError("وسيلة العربون يجب أن تكون نقدي أو تحويل بنكي أو فودافون كاش.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT * FROM reservations WHERE reservation_id=?",(int(data["reservation_id"]),)).fetchone()
        if not r: raise ValueError("الحجز غير موجود.")
        if r["status"] in {"CANCELLED","NO_SHOW"}: raise ValueError("لا يمكن تحصيل عربون لحجز ملغى أو لم يحضر صاحبه.")
        if r["discount_status"]=="PROPOSED": raise ValueError("يجب اعتماد الخصم المقترح قبل تحصيل العربون.")
        paid=float(r["paid_amount"] or 0); net=float(r["net_amount"] or r["total_amount"])
        if amount>net-paid+0.009: raise ValueError("قيمة العربون تتجاوز المتبقي على الحجز.")
        jid=post_journal(c,data["deposit_date"],"RESERVATION_DEPOSIT",int(data["reservation_id"]),"عربون حجز رقم "+str(data["reservation_id"]),[(account,amount,0),("210",0,amount)],user_id)
        cur=c.execute("INSERT INTO reservation_deposits(reservation_id,deposit_date,amount,payment_account_code,journal_id,notes,created_by) VALUES(?,?,?,?,?,?,?)",
            (int(data["reservation_id"]),data["deposit_date"],amount,account,jid,data.get("notes",""),user_id))
        did=cur.lastrowid
        new_paid=round(paid+amount,2)
        c.execute("UPDATE reservations SET paid_amount=?,remaining_amount=? WHERE reservation_id=?",(new_paid,round(max(0,net-new_paid),2),int(data["reservation_id"])))
        audit(c,user_id,"RECEIVE_DEPOSIT","reservation_deposits",did,f"reservation={data['reservation_id']};amount={amount};account={account};journal={jid}")
        return did

def get_day_close_readiness(day, path=DB_PATH):
    """Check only missing kayak operation-rate assignments.

    Kayak daily rates are paid immediately when each operation is completed.
    A separate captain_payments voucher is an accounting/documentation record,
    not a condition for the wage to be considered paid. Multiple operations and
    multiple cash vouchers for one captain on one day are therefore valid.
    """
    try:
        day_value = datetime.strptime(str(day), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ValueError("تاريخ إغلاق اليوم غير صحيح.")
    day_text = day_value.isoformat()
    with get_connection(path) as c:
        kayak = c.execute("""SELECT r.revenue_id,r.revenue_date,r.customer_name,r.description,r.total_amount
          FROM revenues r JOIN activities a USING(activity_id)
          WHERE date(COALESCE(r.operation_date,r.revenue_date))=date(?)
            AND UPPER(a.activity_name)='KAYAKING'
            AND NOT EXISTS(SELECT 1 FROM kayak_operation_captains k WHERE k.revenue_id=r.revenue_id)
          ORDER BY r.revenue_id""", (day_text,)).fetchall()
    return {
        "ready": not kayak,
        "missing_kayak_rates": [dict(x) for x in kayak],
        # Always empty by policy: kayak operations are paid at the time of the ride.
        "missing_kayak_payments": [],
        "missing_rowing_wages": [],
        "kayak_wage_policy": "PAID_IMMEDIATELY_PER_OPERATION",
    }


def assert_day_close_ready(day, path=DB_PATH):
    result = get_day_close_readiness(day, path)
    if not result["ready"]:
        kayak_ids = ", ".join(str(x["revenue_id"]) for x in result["missing_kayak_rates"]) or "لا يوجد"
        raise ValueError(
            f"لا يمكن إغلاق اليوم قبل تسجيل ريت كل عملية كاياك. "
            f"عمليات كاياك بلا ريت: {kayak_ids}. "
            f"أجور الكاياك مدفوعة فور التشغيل ولا يوجد رصيد مستحق أو شرط سند صرف منفصل."
        )
    return True


def get_month_close_readiness(month, path=DB_PATH, as_of=None):
    """Return monthly rowing activity totals without treating session rates as liabilities.

    The schema stores the actual payment date but does not store a separate
    payroll-period field. Therefore this function must not guess that a payment
    made in a later month belongs to the prior month, nor create an arrears
    status from operational session rates.
    """
    try:
        month_text=str(month).strip()
        month_date=date.fromisoformat(month_text + "-01") if len(month_text)==7 else date.fromisoformat(month_text)
    except (TypeError,ValueError):
        raise ValueError("الشهر يجب أن يكون بصيغة YYYY-MM.")
    month_start=month_date.replace(day=1)
    next_month=date(month_start.year+1,1,1) if month_start.month==12 else date(month_start.year,month_start.month+1,1)
    month_end=date.fromordinal(next_month.toordinal()-1)
    try:
        current_day=date.fromisoformat(str(as_of)) if as_of is not None else date.today()
    except (TypeError,ValueError):
        raise ValueError("تاريخ الفحص غير صحيح.")
    with get_connection(path) as c:
        rows=c.execute("""SELECT cp.captain_id,cp.captain_name,
                ROUND(COALESCE(SUM(s.captain_rate),0),2) operational_rate,
                COUNT(s.rowing_session_id) sessions_count
            FROM captains cp LEFT JOIN rowing_sessions s ON s.captain_id=cp.captain_id
              AND s.status='COMPLETED' AND s.session_date BETWEEN ? AND ?
            WHERE cp.is_active=1 GROUP BY cp.captain_id,cp.captain_name
            ORDER BY cp.captain_name""",(month_start.isoformat(),month_end.isoformat())).fetchall()
        paid_rows=c.execute("""SELECT p.captain_id,cp.captain_name,
                ROUND(SUM(p.amount),2) paid_amount,COUNT(*) payment_count
            FROM captain_payments p JOIN captains cp ON cp.captain_id=p.captain_id
            WHERE p.wage_type='ROWING_MONTHLY' AND p.payment_date BETWEEN ? AND ?
              AND COALESCE(p.payment_account_code,'101')='101'
              AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
            GROUP BY p.captain_id,cp.captain_name ORDER BY cp.captain_name""",
            (month_start.isoformat(),month_end.isoformat())).fetchall()
    paid_by_captain=[{'captain_id':int(r['captain_id']),'captain_name':r['captain_name'],
        'paid_amount':round(float(r['paid_amount'] or 0),2),'payment_count':int(r['payment_count'] or 0)} for r in paid_rows]
    return {
        'month':month_start.strftime('%Y-%m'),'month_start':month_start.isoformat(),
        'month_end':month_end.isoformat(),'payment_due':False,'ready':True,
        'missing_rowing_wage_journals':[],'missing_monthly_payments':[],
        'operational_rate_total':round(sum(float(r['operational_rate'] or 0) for r in rows),2),
        'accrued_total':0.0,'paid_total':round(sum(r['paid_amount'] for r in paid_by_captain),2),
        'paid_count':sum(r['payment_count'] for r in paid_by_captain),
        'paid_by_captain':paid_by_captain,'remaining_total':0.0,
        'note':'ريت الجلسات بيانات تشغيلية فقط. الأجور المعروضة هي سندات الصرف النقدي الفعلية بتاريخ دفعها؛ ولا يُفترض انتماء دفعة لاحقة إلى شهر سابق.'
    }

def assert_month_close_ready(month, path=DB_PATH, as_of=None):
    result=get_month_close_readiness(month,path,as_of)
    if not result['ready']:
        unpaid=', '.join(f"{r['captain_name']}: مستحق {r['accrued_amount']:.2f} / مدفوع {r['paid_amount']:.2f} / سندات {r['payment_count']}" for r in result['missing_monthly_payments']) or 'لا يوجد'
        unposted=', '.join(f"{r['captain_name']} - سيشن {r['rowing_session_id']}" for r in result['missing_rowing_wage_journals']) or 'لا يوجد'
        if not result['payment_due']:
            raise ValueError(f"تعذر إقفال شهر التجديف {result['month']}")
        raise ValueError(f"تعذر إقفال شهر التجديف {result['month']}")
    return True


def add_operation_permit(data,user_id,path=DB_PATH):
    participants=int(data["participants"]); kayaks=int(data.get("kayak_count",0)); external=int(data.get("external_boats_count",0))
    cost=round(float(data.get("external_boat_cost",0) or 0),2)
    if participants<1 or kayaks<0 or external<0 or cost<0: raise ValueError("بيانات إذن التشغيل غير صحيحة.")
    try:
        datetime.strptime(data["operation_date"],"%Y-%m-%d")
    except (TypeError, ValueError):
        raise ValueError("تاريخ التشغيل يجب أن يكون بصيغة YYYY-MM-DD.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        reservation=c.execute("SELECT * FROM reservations WHERE reservation_id=?",(data["reservation_id"],)).fetchone()
        if not reservation: raise ValueError("الحجز المرتبط غير موجود.")
        if reservation["status"]=="CANCELLED": raise ValueError("لا يمكن إصدار إذن تشغيل لحجز ملغى.")
        if participants != int(reservation["participants"]):
            raise ValueError(f"عدد المشاركين ({participants}) يجب أن يطابق عدد أفراد الحجز ({reservation['participants']}).")
        if data.get("captain_id") is not None:
            captain=c.execute("SELECT captain_id FROM captains WHERE captain_id=? AND is_active=1",(data["captain_id"],)).fetchone()
            if not captain: raise ValueError("الكابتن المختار غير موجود أو غير نشط.")
        cur=c.execute("""INSERT INTO operation_permits(reservation_id,operation_date,participants,kayak_count,captain_id,
            external_boats_count,external_boat_cost,notes,created_by)
            VALUES(?,?,?,?,?,?,?,?,?)""",(data["reservation_id"],data["operation_date"],participants,kayaks,data.get("captain_id"),
            external,cost,data.get("notes",""),user_id))
        pid=cur.lastrowid
        c.execute("UPDATE reservations SET status='OPERATING' WHERE reservation_id=?",(data["reservation_id"],))
        audit(c,user_id,"CREATE","operation_permits",pid)
        return pid

# Stage 47: source-linked financial correction. Revenues and ordinary expenses only.
SOURCE_CORRECTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS source_financial_corrections(
 correction_id INTEGER PRIMARY KEY AUTOINCREMENT,
 source_type TEXT NOT NULL CHECK(source_type IN ('REVENUE','EXPENSE')),
 source_id INTEGER NOT NULL, correction_date TEXT NOT NULL, reason TEXT NOT NULL,
 old_values TEXT NOT NULL, new_values TEXT NOT NULL,
 reversal_journal_ids TEXT NOT NULL, replacement_journal_ids TEXT NOT NULL,
 created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(source_type,source_id));
"""

def _ensure_stage47_schema(c):
    c.executescript(SOURCE_CORRECTION_SCHEMA)

def _stage47_check_date(c, value, label):
    try:
        parsed=date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise ValueError(f"{label} غير صحيح؛ استخدم YYYY-MM-DD.")
    if parsed.isoformat()!=str(value) or str(value)<ACCOUNTING_START_DATE:
        raise ValueError(f"{label} يجب ألا يسبق بداية النظام {ACCOUNTING_START_DATE} وبصيغة YYYY-MM-DD.")
    period=c.execute("SELECT status FROM accounting_periods WHERE date_from<=? AND date_to>=? ORDER BY date_from DESC LIMIT 1",(value,value)).fetchone()
    if period and period['status']=='CLOSED':
        raise ValueError(f"{label} يقع داخل فترة محاسبية مغلقة.")

def _stage47_reverse_in_transaction(c, journal_id, reversal_date, reason, user_id):
    """Compatibility helper: deactivate the original journal, never post an opposite entry."""
    if not str(reason or '').strip(): raise ValueError("سبب إلغاء القيد مطلوب.")
    day=date.fromisoformat(str(reversal_date)).isoformat()
    row=c.execute("SELECT journal_date,is_posted,transaction_type FROM journal_entries WHERE journal_id=?",(int(journal_id),)).fetchone()
    if not row or not int(row['is_posted']): raise ValueError("القيد الأصلي غير موجود أو غير نشط.")
    if row['transaction_type']=='REVERSAL': raise ValueError("لا يمكن إلغاء قيد عكسي تاريخي.")
    for check_day in (day,str(row['journal_date'])):
        period=c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(check_day,check_day)).fetchone()
        if period: raise ValueError("لا يمكن الإلغاء داخل فترة محاسبية مغلقة.")
    c.execute("CREATE TABLE IF NOT EXISTS journal_cancellations (cancellation_id INTEGER PRIMARY KEY AUTOINCREMENT, original_journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id), cancellation_date TEXT NOT NULL, reason TEXT NOT NULL, created_by INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    cur=c.execute("INSERT INTO journal_cancellations(original_journal_id,cancellation_date,reason,created_by) VALUES(?,?,?,?)",(int(journal_id),day,str(reason).strip(),user_id))
    c.execute("UPDATE journal_entries SET is_posted=0 WHERE journal_id=?",(int(journal_id),))
    audit(c,user_id,"CANCEL_ORIGINAL_JOURNAL","journal_entries",int(journal_id),f"cancellation_id={cur.lastrowid}; no_reversal=true; reason={reason}")
    return int(cur.lastrowid)


def correct_source_financial_record(source_type, source_id, changes, correction_date, reason, user_id, path=DB_PATH):
    """Atomic source + journal correction for REVENUE and non-captain EXPENSE records."""
    source_type=str(source_type or '').upper()
    if source_type not in {'REVENUE','EXPENSE'}:
        raise ValueError('هذا النوع غير مدعوم في المرحلة 47؛ أجور الكباتن والاشتراكات تحتاج قواعد مستقلة.')
    if not isinstance(changes,dict) or not changes:
        raise ValueError('حدد البيانات المطلوب تصحيحها.')
    # Admin-only correction. The system records before/after values automatically;
    # do not force the administrator to type a correction reason.
    reason=str(reason or '').strip() or 'تصحيح مالي بواسطة المدير'
    allowed={
      'REVENUE':{'revenue_date','description','customer_name','total_amount','gross_amount','discount_amount','cash_amount','bank_amount','vodafone_amount','waffarha_amount','revenue_account_code'},
      'EXPENSE':{'expense_date','description','amount','invoice_amount','discount_amount','discount_kind','cash_amount','bank_amount','vodafone_amount','other_bank_amount','expense_account_code','activity_id','supplier_id','main_category_id','sub_category_id','category_id'}}[source_type]
    unknown=set(changes)-allowed
    if unknown: raise ValueError('حقول غير مسموح بتصحيحها: '+', '.join(sorted(unknown)))
    try: correction_day=date.fromisoformat(str(correction_date))
    except (TypeError,ValueError): raise ValueError('تاريخ التصحيح غير صحيح؛ استخدم YYYY-MM-DD.')
    if correction_day.isoformat()!=str(correction_date): raise ValueError('تاريخ التصحيح غير صحيح؛ استخدم YYYY-MM-DD.')
    table='revenues' if source_type=='REVENUE' else 'expenses'
    pk='revenue_id' if source_type=='REVENUE' else 'expense_id'
    date_field='revenue_date' if source_type=='REVENUE' else 'expense_date'
    amount_field='total_amount' if source_type=='REVENUE' else 'amount'
    account_field='revenue_account_code' if source_type=='REVENUE' else 'expense_account_code'
    split_fields=('cash_amount','bank_amount','vodafone_amount','waffarha_amount') if source_type=='REVENUE' else ('cash_amount','bank_amount','vodafone_amount','other_bank_amount')
    journal_types=('REVENUE','WAFFARHA_RECEIVABLE') if source_type=='REVENUE' else ('EXPENSE',)
    with get_connection(path) as c:
        c.execute('BEGIN IMMEDIATE')
        _ensure_stage47_schema(c)
        actor=c.execute('SELECT role,is_active FROM users WHERE user_id=?',(int(user_id),)).fetchone() if user_id is not None else None
        if not actor or actor['role']!='admin' or not actor['is_active']:
            raise PermissionError('تصحيح الإيرادات والمصروفات متاح للمدير فقط.')
        _stage47_check_date(c,str(correction_date),'تاريخ التصحيح')
        row=c.execute(f'SELECT * FROM {table} WHERE {pk}=?',(int(source_id),)).fetchone()
        if not row: raise ValueError('سجل العملية الأصلي غير موجود.')
        if source_type=='REVENUE':
            dependent_fields={'total_amount','gross_amount','discount_amount','cash_amount','bank_amount','vodafone_amount','waffarha_amount','revenue_account_code'}
            if dependent_fields.intersection(changes):
                active_collections=c.execute("""SELECT COUNT(*) FROM waffarha_collections wc
                    WHERE wc.revenue_id=? AND NOT EXISTS (SELECT 1 FROM financial_source_cancellations x
                    WHERE x.source_type='WAFFARHA_COLLECTION' AND x.source_id=wc.collection_id)""",(int(source_id),)).fetchone()[0]
                active_refunds=c.execute("""SELECT COUNT(*) FROM refunds rf WHERE rf.source_type='REVENUE' AND rf.source_id=?
                    AND NOT EXISTS (SELECT 1 FROM financial_source_cancellations x
                    WHERE x.source_type='REFUND' AND x.source_id=rf.refund_id)""",(int(source_id),)).fetchone()[0]
                if active_collections or active_refunds:
                    raise ValueError('لا يمكن تغيير مبالغ أو وسائل سداد الإيراد قبل عكس التحصيلات والمردودات التابعة له. عالج العمليات التابعة أولاً ثم أعد التصحيح.')
        if source_type=='EXPENSE' and c.execute('SELECT 1 FROM captain_payments WHERE expense_id=?',(int(source_id),)).fetchone():
            raise ValueError('هذا المصروف مرتبط بأجر كابتن؛ لا تستخدم تصحيح المصروفات العادي.')
        if c.execute('SELECT 1 FROM source_financial_corrections WHERE source_type=? AND source_id=?',(source_type,int(source_id))).fetchone():
            raise ValueError('سبق تصحيح سجل المصدر؛ يلزم إجراء مراجعة مستقل قبل تصحيح جديد.')
        old={k:row[k] for k in row.keys()}
        new=dict(old); new.update(changes)
        if source_type=='EXPENSE' and ({'main_category_id','sub_category_id'} & set(changes)):
            if changes.get('main_category_id') in (None,'') or changes.get('sub_category_id') in (None,''):
                raise ValueError('اختر البند الرئيسي والبند الفرعي معًا عند تعديل تصنيف المصروف.')
            tax=c.execute("""SELECT s.main_category_id,s.sub_category_id,s.account_code,s.classification,ec.category_id
                FROM expense_subcategories s JOIN expense_main_categories m ON m.main_category_id=s.main_category_id
                LEFT JOIN expense_categories ec ON ec.main_category_id=s.main_category_id AND ec.sub_category_id=s.sub_category_id
                WHERE s.sub_category_id=? AND s.main_category_id=? AND s.is_active=1 AND m.is_active=1""",
                (int(changes['sub_category_id']),int(changes['main_category_id']))).fetchone()
            if not tax:
                raise ValueError('البند الفرعي غير تابع للبند الرئيسي أو غير نشط.')
            if tax['classification']!='EXPENSE' or not tax['category_id'] or not tax['account_code']:
                raise ValueError('هذا البند يتبع نموذجًا محاسبيًا آخر، ولا يمكن تحويله إلى مصروف عادي.')
            if 'expense_account_code' in changes and str(changes['expense_account_code'])!=str(tax['account_code']):
                raise ValueError('حساب المصروف يجب أن يطابق الحساب المرتبط بالبند الفرعي.')
            changes['main_category_id']=int(tax['main_category_id'])
            changes['sub_category_id']=int(tax['sub_category_id'])
            changes['category_id']=int(tax['category_id'])
            changes['expense_account_code']=str(tax['account_code'])
            new.update(changes)
        if source_type=='EXPENSE' and 'activity_id' in changes and changes['activity_id'] not in (None,''):
            if not c.execute('SELECT 1 FROM activities WHERE activity_id=? AND is_active=1',(int(changes['activity_id']),)).fetchone():
                raise ValueError('النشاط المرتبط بالمصروف غير موجود أو غير نشط.')
            changes['activity_id']=int(changes['activity_id']); new['activity_id']=changes['activity_id']
        if source_type=='EXPENSE' and 'supplier_id' in changes and changes['supplier_id'] not in (None,''):
            if not c.execute('SELECT 1 FROM suppliers WHERE supplier_id=? AND is_active=1',(int(changes['supplier_id']),)).fetchone():
                raise ValueError('المورد المحدد غير موجود أو غير نشط.')
            changes['supplier_id']=int(changes['supplier_id']); new['supplier_id']=changes['supplier_id']
        # Legacy source records may predate the configured system start date.
        # Validate the stored original date format only; enforce the start-date
        # and closed-period rules on the correction date and replacement date.
        try:
            original_day=date.fromisoformat(str(old[date_field]))
        except (TypeError, ValueError):
            raise ValueError('تاريخ العملية الأصلي غير صحيح؛ يلزم مراجعته قبل التصحيح.')
        if original_day.isoformat()!=str(old[date_field]):
            raise ValueError('تاريخ العملية الأصلي غير صحيح؛ يلزم مراجعته قبل التصحيح.')
        _stage47_check_date(c,str(new[date_field]),'تاريخ العملية بعد التصحيح')
        amount=round(float(new[amount_field]),2)
        splits={k:round(float(new.get(k,0) or 0),2) for k in split_fields}
        if amount<=0 or any(v<0 for v in splits.values()) or abs(amount-sum(splits.values()))>0.009:
            raise ValueError('الإجمالي يجب أن يساوي مجموع وسائل التحصيل أو الدفع، وجميع القيم غير سالبة.')
        if source_type=='REVENUE':
            gross=round(float(new.get('gross_amount') if 'gross_amount' in changes else amount + float(new.get('discount_amount',0) or 0)),2)
            discount=round(float(new.get('discount_amount',0) or 0),2)
            if discount<0 or gross<=0 or abs(gross-discount-amount)>0.009:
                raise ValueError('إجمالي الإيراد يجب أن يساوي صافي الإيراد مضافًا إليه الخصم.')
        else:
            invoice=round(float(new.get('invoice_amount') if 'invoice_amount' in changes else amount + float(new.get('discount_amount',0) or 0)),2)
            discount=round(float(new.get('discount_amount',0) or 0),2)
            discount_kind=str(new.get('discount_kind','EARNED') or 'EARNED').upper()
            if discount_kind not in {'NONE','INVOICE','EARNED'} or discount<0 or invoice<=0 or abs(invoice-discount-amount)>0.009:
                raise ValueError('قيمة الفاتورة يجب أن تساوي صافي المدفوع مضافًا إليه الخصم، ونوع الخصم غير صحيح.')
        account=str(new[account_field])
        if not c.execute('SELECT 1 FROM accounts WHERE account_code=? AND is_active=1',(account,)).fetchone():
            raise ValueError('الحساب المختار غير موجود أو غير نشط.')
        marks=','.join('?' for _ in journal_types)
        linked=c.execute(f"SELECT journal_id FROM journal_entries WHERE reference_id=? AND transaction_type IN ({marks}) AND is_posted=1 ORDER BY journal_id",
                         (int(source_id),*journal_types)).fetchall()
        if not linked: raise ValueError('لم يتم العثور على قيد مرحّل مرتبط بالمصدر؛ أوقفنا التصحيح للمراجعة.')
        # Approved policy: update every original journal in place; never reverse or repost.
        reversal_journal_ids=[]
        replacement_journal_ids=[]
        replacement_specs=[]
        for linked_row in linked:
            journal_id=int(linked_row['journal_id'])
            journal=c.execute('SELECT transaction_type FROM journal_entries WHERE journal_id=?',(journal_id,)).fetchone()
            jtype=str(journal['transaction_type'])
            if source_type=='REVENUE' and jtype=='REVENUE':
                collected=splits['cash_amount']+splits['bank_amount']+splits['vodafone_amount']
                lines=[]
                for key,code in (('cash_amount','101'),('bank_amount','102'),('vodafone_amount','104')):
                    if splits[key]: lines.append((code,splits[key],0))
                if discount: lines.append(('412',discount,0))
                if collected or discount: lines.append((account,0,collected+discount))
                description=new.get('description') or 'إيراد بعد التصحيح'
            elif source_type=='REVENUE' and jtype=='WAFFARHA_RECEIVABLE':
                amount_waffarha=splits['waffarha_amount']
                commission=round(amount_waffarha*0.10,2)
                receivable=round(amount_waffarha-commission,2)
                lines=[('203',receivable,0),('6201',commission,0),('209',0,amount_waffarha)] if amount_waffarha else []
                description='إثبات مستحق وافرها بعد خصم عمولة 10% بعد التصحيح'
                c.execute('UPDATE revenues SET waffarha_commission_amount=?,waffarha_receivable_amount=? WHERE revenue_id=?',
                          (commission,receivable,int(source_id)))
            elif source_type=='EXPENSE' and jtype=='EXPENSE':
                invoice=round(float(new.get('invoice_amount') if 'invoice_amount' in changes else amount+discount),2)
                discount_kind=str(new.get('discount_kind','EARNED') or 'EARNED').upper()
                expense_debit=round(invoice-discount,2) if discount_kind=='INVOICE' else invoice
                lines=[(account,expense_debit,0)]
                if discount and discount_kind=='EARNED': lines.append(('411',0,discount))
                for key,code in (('cash_amount','101'),('bank_amount','102'),('other_bank_amount','103'),('vodafone_amount','104')):
                    if splits[key]: lines.append((code,0,splits[key]))
                description=new.get('description') or 'مصروف بعد التصحيح'
            else:
                raise ValueError('نوع القيد المرتبط غير متوقع؛ أوقفنا التصحيح دون تغيير البيانات.')
            if not lines:
                raise ValueError('لا يمكن إنشاء قيد بديل صفري؛ راجع توزيع المبالغ.')
            debit_total=round(sum(float(x[1]) for x in lines),2)
            credit_total=round(sum(float(x[2]) for x in lines),2)
            if abs(debit_total-credit_total)>0.009:
                raise ValueError(f'القيد البديل غير متوازن. مدين {debit_total:.2f} ودائن {credit_total:.2f}.')
            replacement_specs.append((journal_id,jtype,description,lines))

        # Validate all source links before writing anything; the enclosing
        # BEGIN IMMEDIATE transaction rolls back the entire operation on error.
        for journal_id,_,_,_ in replacement_specs:
            original=c.execute('SELECT journal_date,is_posted FROM journal_entries WHERE journal_id=?',(journal_id,)).fetchone()
            if not original or not int(original['is_posted']):
                raise ValueError(f'القيد الأصلي رقم {journal_id} غير موجود أو غير نشط.')

        assignments=','.join(f'{k}=?' for k in changes)
        c.execute(f'UPDATE {table} SET {assignments} WHERE {pk}=?',tuple(changes.values())+(int(source_id),))
        for journal_id,jtype,description,lines in replacement_specs:
            update_original_journal_in_transaction(c,journal_id,new[date_field],description,lines,user_id)

        import json
        c.execute("""INSERT INTO source_financial_corrections(source_type,source_id,correction_date,reason,old_values,new_values,reversal_journal_ids,replacement_journal_ids,created_by)
          VALUES(?,?,?,?,?,?,?,?,?)""",(source_type,int(source_id),str(correction_date),reason,
          json.dumps({k:old[k] for k in changes},ensure_ascii=False,default=str),
          json.dumps({k:new[k] for k in changes},ensure_ascii=False,default=str),
          json.dumps(reversal_journal_ids),json.dumps(replacement_journal_ids),user_id))
        audit(c,user_id,'CORRECT_FINANCIAL_SOURCE_IN_PLACE',table,int(source_id),
              f'{reason}; updated_original_journals={[x[0] for x in replacement_specs]}')
        return {'source_type':source_type,'source_id':int(source_id),'updated_journal_ids':[x[0] for x in replacement_specs],
                'reversal_journal_ids':reversal_journal_ids,'replacement_journal_ids':replacement_journal_ids,
                'old_values':{k:old[k] for k in changes},'new_values':{k:new[k] for k in changes}}

def source_financial_correction_history(source_type=None, source_id=None, path=DB_PATH):
    with get_connection(path) as c:
        _ensure_stage47_schema(c)
        sql='SELECT * FROM source_financial_corrections WHERE 1=1'; params=[]
        if source_type: sql+=' AND source_type=?'; params.append(str(source_type).upper())
        if source_id is not None: sql+=' AND source_id=?'; params.append(int(source_id))
        sql+=' ORDER BY correction_id DESC'
        return [dict(r) for r in c.execute(sql,params).fetchall()]

def add_revenue_item(item_name, activity_id, revenue_account_code, user_id=None, path=DB_PATH):
    name=str(item_name or "").strip()
    if not name: raise ValueError("اسم بند الإيراد مطلوب.")
    with get_connection(path) as c:
        activity=c.execute("SELECT activity_id FROM activities WHERE activity_id=? AND is_active=1",(activity_id,)).fetchone()
        account=c.execute("SELECT account_code FROM accounts WHERE account_code=? AND is_active=1",(revenue_account_code,)).fetchone()
        if not activity or not account: raise ValueError("النشاط أو حساب الإيراد غير نشط أو غير موجود.")
        cur=c.execute("INSERT INTO revenue_items(item_name,activity_id,revenue_account_code,created_by) VALUES(?,?,?,?)",(name,int(activity_id),str(revenue_account_code),user_id))
        return cur.lastrowid

def rename_revenue_item(item_id, item_name, user_id=None, path=DB_PATH):
    name=str(item_name or "").strip()
    if not name: raise ValueError("اسم بند الإيراد مطلوب.")
    with get_connection(path) as c:
        cur=c.execute("UPDATE revenue_items SET item_name=?,updated_at=CURRENT_TIMESTAMP WHERE revenue_item_id=?",(name,int(item_id)))
        if not cur.rowcount: raise ValueError("بند الإيراد غير موجود.")
        if user_id is not None:
            try: c.execute("INSERT INTO audit_log(user_id,action,entity_type,entity_id,details) VALUES(?,?,?,?,?)",(user_id,"EDIT","revenue_items",int(item_id),"Revenue item renamed"))
            except sqlite3.Error: pass

def set_revenue_item_active(item_id, is_active, user_id=None, path=DB_PATH):
    with get_connection(path) as c:
        cur=c.execute("UPDATE revenue_items SET is_active=?,updated_at=CURRENT_TIMESTAMP WHERE revenue_item_id=?",(1 if is_active else 0,int(item_id)))
        if not cur.rowcount: raise ValueError("بند الإيراد غير موجود.")
        if user_id is not None:
            try: c.execute("INSERT INTO audit_log(user_id,action,entity_type,entity_id,details) VALUES(?,?,?,?,?)",(user_id,"ACTIVATE" if is_active else "DEACTIVATE","revenue_items",int(item_id),"Revenue catalog status changed"))
            except sqlite3.Error: pass

def _rowing_session_price_limits(c):
    """Return the one-session reference price and cheapest multi-session package."""
    one=c.execute("SELECT MAX(price) FROM subscription_plans WHERE is_active=1 AND sessions_count=1").fetchone()[0]
    monthly=c.execute("SELECT MIN(price) FROM subscription_plans WHERE is_active=1 AND sessions_count>1 AND validity_days>=28").fetchone()[0]
    return (float(one) if one is not None else None, float(monthly) if monthly is not None else None)


def _validate_rowing_session_unit_price(c, amount, quantity=1):
    """Validate arithmetic only; historical/session prices are user-entered facts.

    Do not compare a recorded session price with a subscription plan price:
    old and exceptional prices must remain recordable exactly as charged.
    """
    qty=1.0 if quantity is None or quantity=="" else float(quantity)
    if qty<=0:
        raise ValueError("عدد السيشنات أو الأفراد يجب أن يكون أكبر من صفر.")
    try:
        gross=float(amount or 0)
    except (TypeError, ValueError):
        raise ValueError("قيمة الإيراد يجب أن تكون رقماً صحيحاً.")
    if gross < 0:
        raise ValueError("قيمة الإيراد لا يمكن أن تكون سالبة.")
    return round(gross/qty,2)


def _subscription_revenue_classification(plan):
    """A one-session rowing product is session revenue; multi-session plans are subscriptions."""
    if int(plan["sessions_count"] or 0)==1:
        return "ROWING_SESSION", "401", "إيراد سيشن تجديف"
    return "ROWING_SUBSCRIPTION", "404", "إيراد اشتراك تجديف"


def _reclassify_single_session_subscription_journals(c):
    """History-safe reclassification of old one-session sales from 404 to 401.

    Existing source records and original journal entries are preserved. Closed
    periods are marked pending until an authorised period correction is possible.
    """
    rows=c.execute("""SELECT ss.sale_id,ss.sale_date,ss.amount,je.journal_id
        FROM subscription_sales ss JOIN subscription_plans sp USING(plan_id)
        JOIN journal_entries je ON je.transaction_type='SUBSCRIPTION' AND je.reference_id=ss.sale_id AND je.is_posted=1
        WHERE sp.sessions_count=1
          AND NOT EXISTS(SELECT 1 FROM subscription_classification_adjustments x WHERE x.sale_id=ss.sale_id)
        ORDER BY ss.sale_id""").fetchall()
    for row in rows:
        sale_id=int(row["sale_id"]); amount=round(float(row["amount"] or 0),2)
        original=int(row["journal_id"])
        lines=c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?",(original,)).fetchall()
        credit_404=round(sum(float(x["credit"] or 0) for x in lines if str(x["account_code"])=="404"),2)
        credit_401=round(sum(float(x["credit"] or 0) for x in lines if str(x["account_code"])=="401"),2)
        if credit_401>=amount-0.009 and credit_404<0.01:
            c.execute("INSERT INTO subscription_classification_adjustments(sale_id,original_journal_id,amount,status,notes) VALUES(?,?,?,'NOT_REQUIRED',?)",
                      (sale_id,original,amount,"القيد الأصلي مصنف بالفعل كإيراد سيشن 401"))
            continue
        if credit_404<amount-0.009:
            # Do not guess when the historical journal does not match the source sale.
            c.execute("INSERT INTO subscription_classification_adjustments(sale_id,original_journal_id,amount,status,notes) VALUES(?,?,?,'PENDING',?)",
                      (sale_id,original,amount,"يلزم فحص القيد الأصلي؛ رصيد 404 لا يطابق قيمة عملية البيع"))
            continue
        closed=c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",
                         (str(row["sale_date"]),str(row["sale_date"]))).fetchone()
        if closed:
            c.execute("INSERT INTO subscription_classification_adjustments(sale_id,original_journal_id,amount,status,notes) VALUES(?,?,?,'PENDING',?)",
                      (sale_id,original,amount,"الفترة مغلقة؛ التصنيف معلق ولا يتم تعديل الفترة المغلقة تلقائياً"))
            continue
        jid=post_journal(c,str(row["sale_date"]),"SUBSCRIPTION_SESSION_RECLASS",sale_id,
                         f"إعادة تصنيف بيع سيشن تجديف واحد رقم {sale_id} من الاشتراكات إلى إيراد السيشن",
                         [("404",amount,0),("401",0,amount)],None)
        c.execute("INSERT INTO subscription_classification_adjustments(sale_id,original_journal_id,adjustment_journal_id,amount,status,notes) VALUES(?,?,?,?,'POSTED',?)",
                  (sale_id,original,jid,amount,"إعادة تصنيف متوازنة؛ إجمالي الإيراد لم يتغير"))


def pending_subscription_classification_adjustments(path=DB_PATH):
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("""SELECT x.*,ss.sale_date,ss.customer_name,sp.plan_name
            FROM subscription_classification_adjustments x JOIN subscription_sales ss USING(sale_id)
            JOIN subscription_plans sp USING(plan_id) WHERE x.status='PENDING' ORDER BY ss.sale_date,x.sale_id""").fetchall()]


def add_revenue(data,user_id,path=DB_PATH):
    """Register gross revenue, allowed discount, net receipts and balanced journal."""
    gross=round(float(data.get("total_amount",0) or 0),2)
    discount=round(float(data.get("discount_amount",0) or 0),2)
    if gross<=0: raise ValueError("إجمالي الإيراد يجب أن يكون أكبر من صفر.")
    if discount<0 or discount>=gross: raise ValueError("الخصم المسموح به يجب أن يكون صفرًا أو أقل من إجمالي الإيراد.")
    net=round(gross-discount,2)
    parts={k:round(float(data.get(k,0) or 0),2) for k in
           ("cash_amount","bank_amount","vodafone_amount","waffarha_amount")}
    if any(v<0 for v in parts.values()) or abs(net-sum(parts.values()))>0.009:
        raise ValueError("يجب أن يساوي مجموع وسائل التحصيل صافي الإيراد بعد الخصم.")
    revenue_date=str(data["revenue_date"])
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        activity=c.execute("SELECT activity_id,activity_name,revenue_account_code FROM activities WHERE activity_id=? AND is_active=1",(int(data["activity_id"]),)).fetchone()
        if not activity: raise ValueError("النشاط المحدد غير موجود أو غير نشط.")
        calc_type=str(data.get("calculation_type") or ("ROWING_SESSION" if str(activity["activity_name"]).upper()=="ROWING" else "DIRECT"))
        quantity=float(data.get("quantity") or 1)
        unit_price=float(data.get("unit_price") or (gross/quantity if quantity>0 else 0))
        if str(activity["activity_name"]).upper()=="ROWING" and calc_type.upper() not in {"ROWING_SUBSCRIPTION","SUBSCRIPTION"}:
            unit_price=_validate_rowing_session_unit_price(c,gross,quantity)
            calc_type="ROWING_SESSION"
        revenue_account=str(data.get("revenue_account_code") or activity["revenue_account_code"] or "")
        if not revenue_account or not c.execute("SELECT 1 FROM accounts WHERE account_code=?",(revenue_account,)).fetchone():
            raise ValueError("حساب الإيراد غير صحيح.")
        revenue_values = [
            ("revenue_date", revenue_date), ("activity_id", int(data["activity_id"])),
            ("description", str(data.get("description") or "إيراد")), ("customer_name", data.get("customer_name")),
            ("total_amount", net), ("cash_amount", parts["cash_amount"]), ("bank_amount", parts["bank_amount"]),
            ("vodafone_amount", parts["vodafone_amount"]), ("waffarha_amount", parts["waffarha_amount"]),
            ("revenue_account_code", revenue_account), ("reservation_id", data.get("reservation_id")),
            ("created_by", user_id), ("gross_amount", gross), ("discount_amount", discount),
            ("operation_date", data.get("operation_date") or revenue_date)
        ]
        available_columns = {r[1] for r in c.execute("PRAGMA table_info(revenues)")}
        # Store quantity and unit price when the active database schema supports them.
        for column, value in (("calculation_type", calc_type),
                              ("quantity", quantity), ("unit_price", unit_price)):
            if column in available_columns:
                revenue_values.append((column, value))
        insert_columns = [name for name, _ in revenue_values if name in available_columns]
        insert_values = [value for name, value in revenue_values if name in available_columns]
        placeholders = ",".join("?" for _ in insert_columns)
        cur=c.execute(f"INSERT INTO revenues({','.join(insert_columns)}) VALUES({placeholders})", insert_values)
        rid=cur.lastrowid
        received=round(parts["cash_amount"]+parts["bank_amount"]+parts["vodafone_amount"],2)
        if received or discount:
            lines=[]
            for key,code in (("cash_amount","101"),("bank_amount","102"),("vodafone_amount","104")):
                if parts[key]: lines.append((code,parts[key],0))
            if discount: lines.append(("412",discount,0))
            lines.append((revenue_account,0,round(received+discount,2)))
            post_journal(c,revenue_date,"REVENUE",rid,str(data.get("description") or "إيراد"),lines,user_id)
        if parts["waffarha_amount"]:
            gross_waffarha=parts["waffarha_amount"]
            commission=round(gross_waffarha*0.10,2); receivable=round(gross_waffarha-commission,2)
            c.execute("UPDATE revenues SET waffarha_commission_amount=?,waffarha_receivable_amount=? WHERE revenue_id=?",(commission,receivable,rid))
            post_journal(c,revenue_date,"WAFFARHA_RECEIVABLE",rid,"إثبات مستحق وفرها بعد خصم عمولة 10%",
                         [("203",receivable,0),("6201",commission,0),("209",0,gross_waffarha)],user_id)
        audit(c,user_id,"CREATE","revenues",rid,f"gross={gross};discount={discount};net={net};waffarha={parts['waffarha_amount']}")
        return rid


def add_boat_rental_revenue_details(revenue_id, data, user_id=None, path=DB_PATH):
    """Save operational particulars for third-party boat rental revenue."""
    boat_type=str(data.get("boat_type") or "").strip()
    # Revenue means the academy rents its own boats TO customers.
    # Lessor identity belongs only to the separate rental-expense workflow.
    lessor=str(data.get("lessor_name") or "").strip()
    phone=str(data.get("lessor_phone") or "").strip()
    if not boat_type:
        raise ValueError("نوع المركب مطلوب في إيراد تأجير المراكب للغير.")
    count=int(data.get("boat_count",0)); hours=float(data.get("rental_hours",0) or 0)
    rate=float(data.get("hourly_rate",0) or 0); cost=float(data.get("rental_cost",0) or 0)
    paddles=int(data.get("paddles_count",0) or 0); jackets=int(data.get("life_jackets_count",0) or 0)
    if count<=0 or hours<=0 or rate<0 or cost<0 or paddles<0 or jackets<0:
        raise ValueError("راجع عدد المراكب والساعات والأسعار وأعداد الملحقات.")
    start=str(data.get("rental_start") or "").strip(); end=str(data.get("rental_end") or "").strip()
    if not start or not end: raise ValueError("وقت بداية ونهاية التأجير مطلوبان.")
    try:
        start_time=datetime.strptime(start,"%H:%M"); end_time=datetime.strptime(end,"%H:%M")
    except ValueError:
        raise ValueError("اكتب وقت البداية والنهاية بصيغة 24 ساعة مثل 09:30.")
    if end_time <= start_time:
        raise ValueError("وقت نهاية التأجير يجب أن يكون بعد وقت البداية.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM revenues WHERE revenue_id=?",(int(revenue_id),)).fetchone():
            raise ValueError("حركة الإيراد المرتبطة غير موجودة.")
        cur=c.execute("""INSERT INTO boat_rental_revenue_details
            (revenue_id,boat_type,boat_count,hourly_rate,rental_hours,rental_start,rental_end,
             lessor_name,lessor_phone,paddles_count,life_jackets_count,rental_cost,notes,created_by)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (int(revenue_id),boat_type,count,rate,hours,start,end,lessor,phone,paddles,jackets,cost,
             str(data.get("notes") or "").strip(),user_id))
        audit(c,user_id,"CREATE","boat_rental_revenue_details",cur.lastrowid,
              f"revenue_id={revenue_id}; boats={count}; customer_rental_revenue; cost={cost:.2f}")
        return int(cur.lastrowid)


def create_treasury_voucher(data, user_id, path=DB_PATH):
    """Post a numbered general receipt/payment; source revenue/expense screens remain authoritative."""
    kind=str(data.get("voucher_type") or "").upper()
    if kind not in {"RECEIPT","PAYMENT"}: raise ValueError("نوع السند غير صحيح.")
    try: vdate=date.fromisoformat(str(data.get("voucher_date") or ""))
    except ValueError: raise ValueError("تاريخ السند غير صحيح.")
    if vdate.isoformat()!=str(data.get("voucher_date")): raise ValueError("استخدم التاريخ بصيغة YYYY-MM-DD.")
    party=str(data.get("party_name") or "").strip(); desc=str(data.get("description") or "").strip()
    amount=round(float(data.get("amount") or 0),2)
    cash=str(data.get("cash_account_code") or "101"); offset=str(data.get("offset_account_code") or "")
    if not party or not desc: raise ValueError("اسم الطرف والبيان مطلوبان.")
    if amount<=0: raise ValueError("المبلغ يجب أن يكون أكبر من صفر.")
    if not offset or offset==cash: raise ValueError("اختر حساب الطرف المقابل، ويجب ألا يساوي حساب الخزينة/البنك.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        cashrow=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code=?",(cash,)).fetchone()
        offrow=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code=?",(offset,)).fetchone()
        if not cashrow or cashrow["account_type"]!="ASSET" or not cashrow["is_active"]:
            raise ValueError("حساب التحصيل/الصرف يجب أن يكون حساب أصل نشطاً.")
        if not offrow or not offrow["is_active"]: raise ValueError("الحساب المقابل غير موجود أو غير نشط.")
        if offset in {"101","102","103","104"}: raise ValueError("استخدم حساباً مقابلاً غير حسابات وسائل التحصيل لتجنب تحويلات الخزينة غير المخصصة.")
        prefix="REC" if kind=="RECEIPT" else "PAY"
        year=vdate.year
        n=c.execute("SELECT COUNT(*) FROM treasury_vouchers WHERE voucher_type=? AND substr(voucher_no,5,4)=?",(kind,str(year))).fetchone()[0]+1
        vno=f"{prefix}-{year}-{n:06d}"
        if kind=="RECEIPT": lines=[(cash,amount,0),(offset,0,amount)]; ttype="GENERAL_RECEIPT"
        else: lines=[(offset,amount,0),(cash,0,amount)]; ttype="GENERAL_PAYMENT"
        jid=post_journal(c,vdate.isoformat(),ttype,None,f"{vno} - {desc} - {party}",lines,user_id)
        cur=c.execute("INSERT INTO treasury_vouchers(voucher_no,voucher_type,voucher_date,party_name,description,amount,cash_account_code,offset_account_code,journal_id,notes,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
          (vno,kind,vdate.isoformat(),party,desc,amount,cash,offset,jid,str(data.get("notes") or ""),user_id))
        vid=cur.lastrowid; c.execute("UPDATE journal_entries SET reference_id=? WHERE journal_id=?",(vid,jid))
        audit(c,user_id,"CREATE", "treasury_vouchers",vid,f"{vno};{kind};{amount:.2f};cash={cash};offset={offset}")
        return {"voucher_id":vid,"voucher_no":vno,"journal_id":jid,"amount":amount}

def cancel_treasury_voucher(voucher_id, cancellation_date, reason, user_id, path=DB_PATH):
    """Cancel a posted general treasury voucher only by an audited reversing journal."""
    try:
        day=date.fromisoformat(str(cancellation_date))
    except (TypeError,ValueError):
        raise ValueError("تاريخ الإلغاء غير صحيح؛ استخدم YYYY-MM-DD.")
    if day.isoformat()!=str(cancellation_date):
        raise ValueError("استخدم تاريخ الإلغاء بصيغة YYYY-MM-DD.")
    reason=str(reason or "").strip()
    if not reason:
        raise ValueError("سبب إلغاء السند مطلوب.")
    with get_connection(path) as c:
        row=c.execute("SELECT * FROM treasury_vouchers WHERE voucher_id=?",(int(voucher_id),)).fetchone()
        if not row: raise ValueError("السند المطلوب غير موجود.")
        if row["status"]!="POSTED": raise ValueError("هذا السند ملغى بالفعل أو غير قابل للإلغاء.")
        original_date=row["voucher_date"]; journal_id=int(row["journal_id"])
    if str(cancellation_date)<original_date:
        raise ValueError("تاريخ الإلغاء لا يجوز أن يسبق تاريخ السند الأصلي.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        original=c.execute("SELECT journal_date,is_posted FROM journal_entries WHERE journal_id=?",(journal_id,)).fetchone()
        if not original or not int(original['is_posted']): raise ValueError("القيد الأصلي غير موجود أو غير نشط.")
        if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(str(original['journal_date']),str(original['journal_date']))).fetchone():
            raise ValueError("لا يمكن إلغاء سند يقع قيده الأصلي داخل فترة محاسبية مغلقة.")
        c.execute("UPDATE journal_entries SET is_posted=0 WHERE journal_id=?",(journal_id,))
        cur=c.execute("UPDATE treasury_vouchers SET status='VOID' WHERE voucher_id=? AND status='POSTED'",(int(voucher_id),))
        if cur.rowcount!=1: raise ValueError("تعذر اعتماد الإلغاء؛ راجع حالة السند قبل أي إجراء آخر.")
        audit(c,user_id,"CANCEL_IN_PLACE","treasury_vouchers",int(voucher_id),f"{row['voucher_no']}; reason={reason}; original_journal={journal_id}; no_reversal=true")
    return {"voucher_id":int(voucher_id),"voucher_no":row["voucher_no"],
            "original_journal_id":journal_id,"reversal_journal_id":None,
            "cancellation_date":str(cancellation_date),"reason":reason}


def list_treasury_vouchers(date_from=None,date_to=None,voucher_type=None,path=DB_PATH):
    sql="""SELECT v.*,c.account_name AS cash_account_name,o.account_name AS offset_account_name
      FROM treasury_vouchers v JOIN accounts c ON c.account_code=v.cash_account_code
      JOIN accounts o ON o.account_code=v.offset_account_code WHERE 1=1"""
    args=[]
    if date_from: sql+=" AND v.voucher_date>=?"; args.append(date_from)
    if date_to: sql+=" AND v.voucher_date<=?"; args.append(date_to)
    if voucher_type in {"RECEIPT","PAYMENT"}: sql+=" AND v.voucher_type=?"; args.append(voucher_type)
    sql+=" ORDER BY v.voucher_date DESC,v.voucher_id DESC"
    with get_connection(path) as c: return [dict(r) for r in c.execute(sql,args).fetchall()]


def add_expense(data,user_id,path=DB_PATH):
    """Register supplier invoice at gross value, separately recognize earned discount, and pay net."""
    net_amount=round(float(data.get("amount",0) or 0),2)
    invoice_amount=round(float(data.get("invoice_amount",net_amount) or 0),2)
    discount_amount=round(float(data.get("discount_amount",0) or 0),2)
    discount_kind=str(data.get("discount_kind","EARNED") or "EARNED").upper()
    if discount_kind not in {"NONE","INVOICE","EARNED"}:
        raise ValueError("نوع الخصم غير صحيح.")
    if discount_amount==0: discount_kind="NONE"
    elif discount_kind=="NONE": raise ValueError("حدد ما إذا كان الخصم مثبتًا بالفاتورة أم مكتسبًا عند السداد.")
    if invoice_amount<=0: raise ValueError("قيمة الفاتورة يجب أن تكون أكبر من صفر.")
    if discount_amount<0 or discount_amount>=invoice_amount:
        raise ValueError("قيمة الخصم يجب أن تكون أكبر من أو تساوي صفرًا وأقل من قيمة الفاتورة.")
    expected_net=round(invoice_amount-discount_amount,2)
    if abs(net_amount-expected_net)>0.009:
        raise ValueError("صافي الفاتورة يجب أن يساوي قيمة الفاتورة ناقص الخصم.")
    parts={k:round(float(data.get(k,0) or 0),2) for k in
           ("cash_amount","bank_amount","vodafone_amount","other_bank_amount")}
    if any(v<0 for v in parts.values()) or abs(net_amount-sum(parts.values()))>0.009:
        raise ValueError("يجب أن يساوي إجمالي وسائل السداد صافي الفاتورة بعد الخصم.")
    expense_date=str(data["expense_date"])
    account=str(data.get("expense_account_code") or "")
    if not account: raise ValueError("يجب تحديد حساب المصروف.")
    if account in {"5101", "5102"}:
        raise ValueError("أجور الكباتن لا تُسجل من المصروفات العادية؛ استخدم شاشة مدفوعات الكباتن حتى تُربط بالاستحقاق وتُصرف نقدًا من الصندوق مرة واحدة.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND account_type='EXPENSE'",(account,)).fetchone():
            raise ValueError("حساب المصروف غير موجود أو ليس حساب مصروفات.")
        if discount_amount and discount_kind=="EARNED" and not c.execute("SELECT 1 FROM accounts WHERE account_code='411'").fetchone():
            c.execute("INSERT INTO accounts(account_code,account_name,account_type,system_managed) VALUES('411','خصومات مكتسبة من الموردين','REVENUE',1)")
        columns={r[1] for r in c.execute("PRAGMA table_info(expenses)")}
        fields=["expense_date","activity_id","category_id","description","amount","cash_amount","bank_amount",
                "vodafone_amount","other_bank_amount","expense_account_code","main_category_id","sub_category_id","created_by"]
        values=[expense_date,data.get("activity_id"),data.get("category_id"),str(data.get("description") or "مصروف"),net_amount,
                parts["cash_amount"],parts["bank_amount"],parts["vodafone_amount"],parts["other_bank_amount"],account,
                data.get("main_category_id"),data.get("sub_category_id"),user_id]
        if "supplier_id" in columns:
            fields.append("supplier_id"); values.append(data.get("supplier_id"))
        if "invoice_amount" in columns:
            fields.extend(["invoice_amount","discount_amount","discount_kind"]); values.extend([invoice_amount,discount_amount,discount_kind])
        cur=c.execute(f"INSERT INTO expenses({','.join(fields)}) VALUES({','.join('?' for _ in fields)})",values)
        eid=cur.lastrowid
        # Invoice discount reduces the recorded expense/cost; earned settlement discount
        # is recognized separately as other income (411).
        expense_debit=round(invoice_amount-discount_amount,2) if discount_kind=="INVOICE" else invoice_amount
        lines=[(account,expense_debit,0)]
        if discount_amount and discount_kind=="EARNED": lines.append(("411",0,discount_amount))
        for key,code in (("cash_amount","101"),("bank_amount","102"),("other_bank_amount","103"),("vodafone_amount","104")):
            if parts[key]: lines.append((code,0,parts[key]))
        post_journal(c,expense_date,"EXPENSE",eid,str(data.get("description") or "مصروف"),lines,user_id)
        audit(c,user_id,"CREATE","expenses",eid,f"invoice={invoice_amount};discount={discount_amount};discount_kind={discount_kind};net={net_amount};account={account}")
        return eid


def add_transport_allowance(data, user_id, path=DB_PATH):
    """Record a named transport allowance as an expense, detail record and balanced journal."""
    allowance_type=str(data.get("allowance_type") or "").strip()
    beneficiary=str(data.get("beneficiary_name") or "").strip()
    reason=str(data.get("reason") or "").strip()
    if not allowance_type or not beneficiary or not reason:
        raise ValueError("نوع البدل واسم المستفيد وسبب الصرف بيانات إلزامية.")
    day=str(data.get("allowance_date") or "").strip()
    try:
        day=date.fromisoformat(day).isoformat()
    except Exception:
        raise ValueError("تاريخ الصرف غير صحيح.")
    amount=round(float(data.get("amount") or 0),2)
    if amount<=0: raise ValueError("أدخل مبلغاً أكبر من صفر.")
    payment_code=str(data.get("payment_account_code") or "101")
    account_by_type={
        "بدل مواصلات":"5107","بدل انتقال":"5107","بدلات انتقال الموظفين":"5107",
        "بدلات انتقال الكباتن":"5107","بدلات انتقال عمال الصيانة":"5107",
        "بدلات انتقال العاملين المؤقتين":"5107","انتقالات عمل":"5107",
        "انتقالات إدارية":"5107","رسوم طرق":"5300","أخرى":"5300"
    }
    expense_code=("5300" if allowance_type=="رسوم طرق" else "5107")
    activity_id=data.get("activity_id")
    if activity_id in ("",None): activity_id=None
    else: activity_id=int(activity_id)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND account_type='EXPENSE'",(expense_code,)).fetchone():
            raise ValueError("حساب المصروف المحدد غير موجود أو ليس حساب مصروفات.")
        if not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND account_type='ASSET'",(payment_code,)).fetchone():
            raise ValueError("وسيلة الصرف غير صحيحة.")
        if activity_id is not None and not c.execute("SELECT 1 FROM activities WHERE activity_id=? AND is_active=1",(activity_id,)).fetchone():
            raise ValueError("النشاط المرتبط بالمصروف غير موجود أو غير نشط.")
        cash=amount if payment_code=="101" else 0
        bank=amount if payment_code=="102" else 0
        other=amount if payment_code=="103" else 0
        vodafone=amount if payment_code=="104" else 0
        description=f"{allowance_type} - {beneficiary} - {reason}"
        cur=c.execute("""INSERT INTO expenses(expense_date,activity_id,category_id,description,amount,
            cash_amount,bank_amount,vodafone_amount,other_bank_amount,expense_account_code,created_by)
            VALUES(?,?,NULL,?,?,?,?,?,?,?,?)""",
            (day,activity_id,description,amount,cash,bank,vodafone,other,expense_code,user_id))
        expense_id=int(cur.lastrowid)
        cur=c.execute("""INSERT INTO transport_allowance_details(expense_id,allowance_type,beneficiary_name,
            allowance_date,reason,origin,destination,amount,payment_account_code,notes,created_by)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (expense_id,allowance_type,beneficiary,day,reason,str(data.get("origin") or "").strip(),
             str(data.get("destination") or "").strip(),amount,payment_code,str(data.get("notes") or "").strip(),user_id))
        transport_id=int(cur.lastrowid)
        journal_id=post_journal(c,day,"EXPENSE",expense_id,description,
                                [(expense_code,amount,0),(payment_code,0,amount)],user_id)
        audit(c,user_id,"CREATE","transport_allowance_details",transport_id,
              f"expense={expense_id};type={allowance_type};beneficiary={beneficiary};amount={amount:.2f};payment={payment_code}")
        return {"transport_id":transport_id,"expense_id":expense_id,"journal_id":journal_id,"amount":amount}


def transport_allowances_list(date_from=None, date_to=None, beneficiary_name=None, path=DB_PATH):
    with get_connection(path) as c:
        rows=c.execute("""SELECT t.*,t.expense_id,e.expense_account_code,
            COALESCE(a.activity_name,'مصروف مشترك / غير موزع') activity_name,j.journal_id
            FROM transport_allowance_details t JOIN expenses e USING(expense_id)
            LEFT JOIN activities a ON a.activity_id=e.activity_id
            LEFT JOIN journal_entries j ON j.transaction_type='EXPENSE' AND j.reference_id=t.expense_id
            WHERE (? IS NULL OR date(t.allowance_date)>=date(?))
              AND (? IS NULL OR date(t.allowance_date)<=date(?))
              AND (? IS NULL OR t.beneficiary_name=?)
            ORDER BY t.allowance_date DESC,t.transport_id DESC""",
            (date_from,date_from,date_to,date_to,beneficiary_name,beneficiary_name)).fetchall()
        return [dict(r) for r in rows]


def correct_transport_allowance_date(transport_id, new_date, user_id, path=DB_PATH):
    """Correct the operation date across the transport source, expense and linked journal."""
    try:
        day=date.fromisoformat(str(new_date)).isoformat()
    except (TypeError,ValueError):
        raise ValueError("التاريخ الصحيح غير صالح؛ استخدم يوم-شهر-سنة أو YYYY-MM-DD.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        actor=c.execute("SELECT role,is_active FROM users WHERE user_id=?",(int(user_id),)).fetchone() if user_id is not None else None
        if not actor or actor["role"]!="admin" or not actor["is_active"]:
            raise PermissionError("تصحيح تاريخ بدل الانتقال متاح لمدير النظام فقط.")
        _stage47_check_date(c,day,"تاريخ العملية الصحيح")
        row=c.execute("""SELECT t.transport_id,t.allowance_date,t.expense_id,t.status,e.expense_date
            FROM transport_allowance_details t JOIN expenses e USING(expense_id)
            WHERE t.transport_id=?""",(int(transport_id),)).fetchone()
        if not row: raise ValueError("حركة بدل الانتقال المحددة غير موجودة.")
        if row["status"]!="ACTIVE": raise ValueError("لا يمكن تصحيح حركة ملغاة.")
        old=str(row["allowance_date"])
        journals=c.execute("SELECT journal_id,journal_date,is_posted FROM journal_entries WHERE transaction_type='EXPENSE' AND reference_id=?",(int(row["expense_id"]),)).fetchall()
        for j in journals:
            if not int(j["is_posted"] or 0):
                raise ValueError("القيد المرتبط غير مرحّل؛ يلزم مراجعته قبل تصحيح التاريخ.")
        c.execute("UPDATE transport_allowance_details SET allowance_date=? WHERE transport_id=?",(day,int(transport_id)))
        c.execute("UPDATE expenses SET expense_date=? WHERE expense_id=?",(day,int(row["expense_id"])))
        c.execute("UPDATE journal_entries SET journal_date=? WHERE transaction_type='EXPENSE' AND reference_id=?",(day,int(row["expense_id"])))
        audit(c,user_id,"CORRECT_DATE","transport_allowance_details",int(transport_id),
              f"old={old};new={day};expense_id={row['expense_id']};journals={len(journals)}")
        return {"transport_id":int(transport_id),"old_date":old,"new_date":day,
                "expense_id":int(row["expense_id"]),"journals_updated":len(journals)}


def transport_allowance_summary(date_from=None, date_to=None, path=DB_PATH):
    """Summarize the unified transport account by beneficiary and period, posted rows only."""
    for value in (date_from, date_to):
        if value:
            try: date.fromisoformat(str(value))
            except ValueError: raise ValueError("تاريخ تقرير الانتقالات غير صحيح.")
    if date_from and date_to and str(date_from)>str(date_to):
        raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    with get_connection(path) as c:
        rows=c.execute("""SELECT t.beneficiary_name,COUNT(*) transaction_count,
            ROUND(SUM(t.amount),2) total_amount,MIN(t.allowance_date) first_date,MAX(t.allowance_date) last_date
            FROM transport_allowance_details t JOIN expenses e USING(expense_id)
            WHERE t.status='ACTIVE' AND (? IS NULL OR date(t.allowance_date)>=date(?))
              AND (? IS NULL OR date(t.allowance_date)<=date(?))
            GROUP BY t.beneficiary_name ORDER BY SUM(t.amount) DESC,t.beneficiary_name""",
            (date_from,date_from,date_to,date_to)).fetchall()
        total=float(c.execute("""SELECT COALESCE(SUM(t.amount),0) FROM transport_allowance_details t
            WHERE t.status='ACTIVE' AND (? IS NULL OR date(t.allowance_date)>=date(?)) AND (? IS NULL OR date(t.allowance_date)<=date(?))""",
            (date_from,date_from,date_to,date_to)).fetchone()[0] or 0)
        return {"beneficiaries":[dict(r) for r in rows],"total_amount":round(total,2),
                "transaction_count":sum(int(r["transaction_count"]) for r in rows),
                "date_from":date_from,"date_to":date_to,"account_code":"5107"}



def cancel_transport_allowance(transport_id, cancellation_date, reason, user_id, path=DB_PATH):
    """Cancel an allowance by deactivating its original journal; keep source and audit history."""
    tid=int(transport_id); day=_kayak_owner_validate_date(cancellation_date,"تاريخ الإلغاء")
    reason=str(reason or '').strip()
    if not reason: raise ValueError("سبب إلغاء بدل الانتقالات مطلوب.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT t.*,e.expense_id,j.journal_id,j.journal_date,j.is_posted FROM transport_allowance_details t JOIN expenses e USING(expense_id) LEFT JOIN journal_entries j ON j.transaction_type='EXPENSE' AND j.reference_id=e.expense_id WHERE t.transport_id=?",(tid,)).fetchone()
        if not row: raise ValueError("عملية بدل الانتقالات غير موجودة.")
        if row['status']!='ACTIVE': raise ValueError("عملية البدل سبق إلغاؤها أو تصحيحها.")
        if not row['journal_id'] or not row['is_posted']: raise ValueError("لا يوجد قيد أصلي نشط يمكن إلغاؤه.")
        original_id=int(row['journal_id'])
        for check_day in (day,str(row['journal_date'])):
            period=c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(check_day,check_day)).fetchone()
            if period: raise ValueError("لا يمكن إلغاء بدل يقع داخل فترة محاسبية مغلقة.")
        lines=c.execute("SELECT debit,credit FROM journal_lines WHERE journal_id=?",(original_id,)).fetchall()
        debit=round(sum(float(x['debit'] or 0) for x in lines),2); credit=round(sum(float(x['credit'] or 0) for x in lines),2)
        if len(lines)<2 or debit<=0 or abs(debit-credit)>0.009: raise ValueError("القيد الأصلي غير متوازن؛ لا يمكن إلغاؤه آليًا.")
        c.execute("UPDATE journal_entries SET is_posted=0 WHERE journal_id=?",(original_id,))
        c.execute("UPDATE transport_allowance_details SET status='CANCELLED',cancellation_journal_id=NULL,cancellation_date=?,cancellation_reason=?,cancelled_by=?,cancelled_at=CURRENT_TIMESTAMP WHERE transport_id=? AND status='ACTIVE'",(day,reason,user_id,tid))
        audit(c,user_id,"CANCEL_IN_PLACE","transport_allowance_details",tid,f"original_journal={original_id}; no_reversal=true; date={day}; reason={reason}")
        return {"transport_id":tid,"original_journal_id":original_id,"reversal_journal_id":None,"amount":debit,"cancellation_date":day}


def transport_legacy_candidates(beneficiary_name, amount=None, date_from=None, date_to=None, path=DB_PATH):
    """Read-only candidates in ordinary expenses; never auto-converts or duplicates a historic row."""
    name=str(beneficiary_name or "").strip()
    if not name: raise ValueError("أدخل اسم المستفيد للبحث.")
    with get_connection(path) as c:
        rows=c.execute("""SELECT e.expense_id,e.expense_date,e.description,e.amount,e.expense_account_code,
            j.journal_id,j.transaction_type FROM expenses e
            LEFT JOIN journal_entries j ON j.transaction_type='EXPENSE' AND j.reference_id=e.expense_id
            WHERE e.description LIKE ? AND (? IS NULL OR ABS(e.amount-?)<0.01)
              AND (? IS NULL OR date(e.expense_date)>=date(?))
              AND (? IS NULL OR date(e.expense_date)<=date(?))
            ORDER BY e.expense_date DESC,e.expense_id DESC""",
            (f"%{name}%",amount,amount,date_from,date_from,date_to,date_to)).fetchall()
        return [dict(r) for r in rows]


def transfers_report(date_from, date_to, path=DB_PATH):
    """Detailed account-transfer register with journal reference and totals."""
    for value in (date_from,date_to): date.fromisoformat(str(value))
    if str(date_from)>str(date_to): raise ValueError("تاريخ بداية التقرير أكبر من نهايته.")
    with get_connection(path) as c:
        rows=c.execute("""SELECT t.transfer_id,t.transfer_date,t.from_account_code,
            COALESCE(a1.account_name,t.from_account_code) from_account_name,
            t.to_account_code,COALESCE(a2.account_name,t.to_account_code) to_account_name,
            t.amount,COALESCE(t.fee_amount,0) fee_amount,t.description,t.created_at,
            j.journal_id,COALESCE(u.full_name,'') created_by_name
            FROM account_transfers t
            LEFT JOIN accounts a1 ON a1.account_code=t.from_account_code
            LEFT JOIN accounts a2 ON a2.account_code=t.to_account_code
            LEFT JOIN journal_entries j ON j.transaction_type='TRANSFER' AND j.reference_id=t.transfer_id
            LEFT JOIN users u ON u.user_id=t.created_by
            WHERE date(t.transfer_date) BETWEEN date(?) AND date(?)
            ORDER BY date(t.transfer_date),t.transfer_id""",(str(date_from),str(date_to))).fetchall()
    result=[dict(r) for r in rows]
    return {"rows":result,"count":len(result),"amount_total":round(sum(float(r["amount"] or 0) for r in result),2),
            "fees_total":round(sum(float(r["fee_amount"] or 0) for r in result),2)}


def external_boat_rental_report(date_from, date_to, path=DB_PATH):
    """Dedicated report for boats hired by the academy from third-party lessors."""
    for value in (date_from,date_to): date.fromisoformat(str(value))
    if str(date_from)>str(date_to): raise ValueError("تاريخ بداية التقرير أكبر من نهايته.")
    with get_connection(path) as c:
        rows=c.execute("""SELECT e.expense_id,e.expense_date,d.lessor_name,d.lessor_phone,
            d.boat_type,d.boat_count,d.hourly_rate,d.rental_hours,d.rental_start,d.rental_end,
            d.paddles_count,d.life_jackets_count,d.rental_cost,d.notes,
            e.cash_amount,e.bank_amount,e.vodafone_amount,e.other_bank_amount,
            e.description,e.expense_account_code,j.journal_id,s.supplier_id
            FROM boat_rental_expense_details d JOIN expenses e USING(expense_id)
            LEFT JOIN suppliers s ON s.supplier_name=d.lessor_name
            LEFT JOIN journal_entries j ON j.transaction_type='EXPENSE' AND j.reference_id=e.expense_id
            WHERE date(e.expense_date) BETWEEN date(?) AND date(?)
            ORDER BY date(e.expense_date),e.expense_id""",(str(date_from),str(date_to))).fetchall()
    result=[dict(r) for r in rows]
    return {"rows":result,"count":len(result),"rental_total":round(sum(float(r["rental_cost"] or 0) for r in result),2),
            "cash_total":round(sum(float(r["cash_amount"] or 0) for r in result),2),
            "bank_total":round(sum(float(r["bank_amount"] or 0) for r in result),2),
            "vodafone_total":round(sum(float(r["vodafone_amount"] or 0) for r in result),2),
            "other_bank_total":round(sum(float(r["other_bank_amount"] or 0) for r in result),2)}


def add_asset_exit_permit(data, user_id=None, path=DB_PATH):
    """Create a physical exit permission for academy boats/equipment; no financial posting."""
    required=("exit_date","exit_time","receiving_entity","receiver_name","purpose")
    missing=[k for k in required if not str(data.get(k) or "").strip()]
    if missing: raise ValueError("استكمل تاريخ ووقت الخروج والجهة المستلمة واسم المستلم والغرض من الخروج.")
    try: exit_day=date.fromisoformat(str(data["exit_date"])).isoformat()
    except (TypeError,ValueError): raise ValueError("تاريخ الخروج غير صحيح.")
    try: datetime.strptime(str(data["exit_time"]),"%H:%M")
    except ValueError: raise ValueError("وقت الخروج يجب أن يكون بصيغة 24 ساعة HH:MM.")
    items=data.get("items") or []
    clean=[]
    for item in items:
        desc=str(item.get("item_description") or "").strip()
        if not desc: continue
        qty=float(item.get("quantity",1) or 0)
        if qty<=0: raise ValueError("عدد كل مركب أو معدة يجب أن يكون أكبر من صفر.")
        condition=str(item.get("condition_at_exit") or "").strip()
        if not condition: raise ValueError(f"حدد الحالة عند الخروج للبند: {desc}.")
        typ=str(item.get("item_type") or "OTHER").upper()
        if typ not in {"BOAT","EQUIPMENT","OTHER"}: typ="OTHER"
        clean.append((typ,item.get("asset_ref_id"),desc,qty,str(item.get("specifications") or "").strip(),condition,str(item.get("notes") or "").strip()))
    if not clean: raise ValueError("أدخل بند مركب أو معدة واحدًا على الأقل.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        _stage47_check_date(c,exit_day,"تاريخ الخروج")
        cur=c.execute("""INSERT INTO asset_exit_permits(permit_no,exit_date,exit_time,receiving_entity,receiver_name,
            national_id,contact_phone,job_title,purpose,destination,usage_duration,notes,created_by)
            VALUES('PENDING',?,?,?,?,?,?,?,?,?,?,?,?)""",
            (exit_day,str(data["exit_time"]),str(data["receiving_entity"]).strip(),str(data["receiver_name"]).strip(),
             str(data.get("national_id") or "").strip(),str(data.get("contact_phone") or "").strip(),
             str(data.get("job_title") or "").strip(),str(data["purpose"]).strip(),str(data.get("destination") or "").strip(),
             str(data.get("usage_duration") or "").strip(),str(data.get("notes") or "").strip(),user_id))
        permit_id=int(cur.lastrowid); permit_no=f"EX-{date.fromisoformat(exit_day).year}-{permit_id:06d}"
        c.execute("UPDATE asset_exit_permits SET permit_no=? WHERE permit_id=?",(permit_no,permit_id))
        for item in clean:
            c.execute("""INSERT INTO asset_exit_items(permit_id,item_type,asset_ref_id,item_description,quantity,
                specifications,condition_at_exit,notes) VALUES(?,?,?,?,?,?,?,?)""",(permit_id,*item))
        audit(c,user_id,"CREATE","asset_exit_permits",permit_id,f"permit_no={permit_no};items={len(clean)};exit_date={exit_day}")
    return {"permit_id":permit_id,"permit_no":permit_no,"items_count":len(clean)}


def asset_exit_permits_list(date_from=None,date_to=None,status=None,path=DB_PATH):
    with get_connection(path) as c:
        rows=c.execute("""SELECT p.*,COUNT(i.item_id) item_count,COALESCE(SUM(i.quantity),0) total_quantity
            FROM asset_exit_permits p LEFT JOIN asset_exit_items i USING(permit_id)
            WHERE (? IS NULL OR date(p.exit_date)>=date(?)) AND (? IS NULL OR date(p.exit_date)<=date(?))
              AND (? IS NULL OR p.status=?)
            GROUP BY p.permit_id ORDER BY date(p.exit_date) DESC,p.permit_id DESC""",
            (date_from,date_from,date_to,date_to,status,status)).fetchall()
        return [dict(r) for r in rows]


def asset_exit_permit_details(permit_id,path=DB_PATH):
    with get_connection(path) as c:
        permit=c.execute("SELECT * FROM asset_exit_permits WHERE permit_id=?",(int(permit_id),)).fetchone()
        if not permit: raise ValueError("إذن الخروج غير موجود.")
        items=c.execute("SELECT * FROM asset_exit_items WHERE permit_id=? ORDER BY item_id",(int(permit_id),)).fetchall()
        return {"permit":dict(permit),"items":[dict(x) for x in items]}


def record_asset_exit_return(permit_id, data, user_id=None, path=DB_PATH):
    """Record the return/receiving minutes for an issued permit, item by item."""
    try: return_day=date.fromisoformat(str(data.get("return_date") or "")).isoformat()
    except (TypeError,ValueError): raise ValueError("تاريخ العودة غير صحيح.")
    try: datetime.strptime(str(data.get("return_time") or ""),"%H:%M")
    except ValueError: raise ValueError("وقت العودة يجب أن يكون بصيغة HH:MM.")
    receiver=str(data.get("return_received_by") or "").strip()
    if not receiver: raise ValueError("اسم مسؤول استلام العهدة عند العودة إلزامي.")
    conditions=data.get("conditions") or {}
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        _stage47_check_date(c,return_day,"تاريخ العودة")
        row=c.execute("SELECT * FROM asset_exit_permits WHERE permit_id=?",(int(permit_id),)).fetchone()
        if not row: raise ValueError("إذن الخروج غير موجود.")
        if row["status"]!="OUT": raise ValueError("لا يمكن تسجيل العودة؛ الإذن ليس في حالة خارج الأكاديمية.")
        if return_day<str(row["exit_date"]): raise ValueError("تاريخ العودة لا يجوز أن يسبق تاريخ الخروج.")
        items=c.execute("SELECT item_id,item_description FROM asset_exit_items WHERE permit_id=?",(int(permit_id),)).fetchall()
        for item in items:
            condition=str(conditions.get(str(item["item_id"])) or conditions.get(int(item["item_id"])) or "").strip()
            if not condition: raise ValueError(f"أدخل حالة العودة للبند {item['item_description']}.")
            c.execute("UPDATE asset_exit_items SET condition_at_return=? WHERE item_id=?",(condition,int(item["item_id"])))
        summary=str(data.get("return_condition_summary") or "").strip()
        c.execute("""UPDATE asset_exit_permits SET status='RETURNED',return_date=?,return_time=?,
            return_received_by=?,return_receiver_name=?,return_condition_summary=? WHERE permit_id=?""",
            (return_day,str(data["return_time"]),receiver,str(data.get("return_receiver_name") or row["receiver_name"]),summary,int(permit_id)))
        audit(c,user_id,"RETURN","asset_exit_permits",int(permit_id),f"return_date={return_day};received_by={receiver};items={len(items)}")
    return {"permit_id":int(permit_id),"return_date":return_day,"items_count":len(items),"status":"RETURNED"}


def add_boat_rental_expense(data,user_id=None,path=DB_PATH):
    """Register boats hired by the academy as an expense, distinct from rental revenue.

    This entry uses the dedicated 5116 expense account and records the lessor as a supplier.
    Payment is recorded through the normal expense payment split; partial supplier balances are
    intentionally not fabricated by this paid-expense workflow.
    """
    boat_type=str(data.get("boat_type") or "").strip()
    lessor=str(data.get("lessor_name") or "").strip()
    phone=str(data.get("lessor_phone") or "").strip()
    national_id=str(data.get("lessor_national_id") or "").strip() or None
    # Optional particulars use explicit neutral labels; the transaction still
    # retains its date, value, payment evidence and rental-detail audit record.
    boat_type=boat_type or "أخرى"
    lessor=lessor or "مؤجر غير محدد"
    phone=phone or ""
    count=int(data.get("boat_count",0) or 0)
    hours=float(data.get("rental_hours",0) or 0)
    rate=float(data.get("hourly_rate",0) or 0)
    cost=round(float(data.get("rental_cost",0) or 0),2)
    paddles=int(data.get("paddles_count",0) or 0)
    jackets=int(data.get("life_jackets_count",0) or 0)
    if count<=0 or hours<=0:
        raise ValueError("عدد المراكب وساعات التأجير يجب أن يكونا أكبر من صفر.")
    if rate<0 or cost<=0 or paddles<0 or jackets<0:
        raise ValueError("راجع التكلفة والسعر وأعداد الملحقات.")
    if rate<=0: rate=round(cost/(count*hours),2)
    start=str(data.get("rental_start") or "").strip(); end=str(data.get("rental_end") or "").strip()
    if start or end:
        if start:
            try: datetime.strptime(start,"%H:%M")
            except ValueError: raise ValueError("وقت الاستلام يجب أن يكون بصيغة 24 ساعة مثل 09:30.")
        if end:
            try: datetime.strptime(end,"%H:%M")
            except ValueError: raise ValueError("وقت الإرجاع يجب أن يكون بصيغة 24 ساعة مثل 10:30.")
    parts={k:round(float(data.get(k,0) or 0),2) for k in ("cash_amount","bank_amount","vodafone_amount","other_bank_amount")}
    if any(v<0 for v in parts.values()) or abs(sum(parts.values())-cost)>0.009:
        raise ValueError("يجب أن يساوي مجموع وسائل السداد إجمالي تكلفة التأجير.")
    # Idempotency guard: the UI may report an error after the expense transaction
    # committed. A rapid retry with identical business facts must return the
    # already-created source instead of posting a second expense.
    with get_connection(path) as c:
        duplicate=c.execute("""SELECT e.expense_id FROM boat_rental_expense_details d
            JOIN expenses e USING(expense_id)
            WHERE e.expense_date=? AND d.boat_type=? AND d.boat_count=?
              AND ABS(d.hourly_rate-?)<0.005 AND ABS(d.rental_hours-?)<0.005
              AND d.lessor_name=? AND d.lessor_phone=? AND ABS(d.rental_cost-?)<0.005
              AND COALESCE(d.notes,'')=? AND ABS(e.cash_amount-?)<0.005
              AND ABS(e.bank_amount-?)<0.005 AND ABS(e.vodafone_amount-?)<0.005
              AND ABS(e.other_bank_amount-?)<0.005
              AND d.created_at>=datetime('now','-2 minutes')
            ORDER BY e.expense_id DESC LIMIT 1""",
            (str(data["expense_date"]),boat_type,count,rate,hours,lessor,phone,cost,
             str(data.get("notes") or "").strip(),parts["cash_amount"],parts["bank_amount"],
             parts["vodafone_amount"],parts["other_bank_amount"])).fetchone()
        if duplicate: return int(duplicate["expense_id"])
    if lessor != "مؤجر غير محدد":
        with get_connection(path) as c:
            existing=c.execute("SELECT supplier_id FROM suppliers WHERE LOWER(TRIM(supplier_name))=LOWER(TRIM(?))",(lessor,)).fetchone()
        if existing:
            supplier_id=int(existing["supplier_id"])
            with get_connection(path) as c:
                c.execute("""UPDATE suppliers SET
                    phone=CASE WHEN phone IS NULL OR TRIM(phone)='' THEN ? ELSE phone END,
                    national_id=CASE WHEN ? IS NOT NULL THEN ? ELSE national_id END
                    WHERE supplier_id=?""", (phone,national_id,national_id,supplier_id))
        else:
            supplier_id=add_supplier({"supplier_name":lessor,"phone":phone,"national_id":national_id,"notes":"مؤجر مراكب"},user_id,path)
    else:
        supplier_id=None
    with get_connection(path) as c:
        category=c.execute("SELECT category_id FROM expense_categories WHERE expense_account_code='5116' ORDER BY category_id LIMIT 1").fetchone()
        sub=c.execute("SELECT sub_category_id,main_category_id FROM expense_subcategories WHERE account_code='5116' AND is_active=1 ORDER BY sub_category_id LIMIT 1").fetchone()
    expense_id=add_expense({
        "expense_date":str(data["expense_date"]),"description":str(data.get("description") or f"تأجير مراكب من الغير - {boat_type}"),
        "amount":cost,"invoice_amount":cost,"discount_amount":0,
        "cash_amount":parts["cash_amount"],"bank_amount":parts["bank_amount"],
        "vodafone_amount":parts["vodafone_amount"],"other_bank_amount":parts["other_bank_amount"],
        "expense_account_code":"5116","supplier_id":supplier_id,
        "category_id":int(category["category_id"]) if category else None,
        "main_category_id":int(sub["main_category_id"]) if sub else None,
        "sub_category_id":int(sub["sub_category_id"]) if sub else None
    },user_id,path)
    with get_connection(path) as c:
        cur=c.execute("""INSERT INTO boat_rental_expense_details
            (expense_id,boat_type,boat_count,hourly_rate,rental_hours,rental_start,rental_end,
             lessor_name,lessor_phone,paddles_count,life_jackets_count,rental_cost,notes,created_by)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (expense_id,boat_type,count,rate,hours,start,end,lessor,phone,paddles,jackets,cost,
             str(data.get("notes") or "").strip(),user_id))
        audit(c,user_id,"CREATE","boat_rental_expense_details",cur.lastrowid,
              f"expense_id={expense_id}; lessor={lessor}; boats={count}; cost={cost:.2f}")
    return expense_id



def list_boat_rental_expenses(date_from=None,date_to=None,path=DB_PATH):
    sql="""SELECT e.expense_id,e.expense_date,e.description,e.amount,e.cash_amount,e.bank_amount,
        e.vodafone_amount,e.other_bank_amount,d.boat_type,d.boat_count,d.hourly_rate,d.rental_hours,
        d.rental_start,d.rental_end,d.lessor_name,d.lessor_phone,d.paddles_count,d.life_jackets_count,
        d.rental_cost,d.notes,d.created_at
        FROM boat_rental_expense_details d JOIN expenses e USING(expense_id) WHERE 1=1"""
    args=[]
    if date_from: sql+=" AND e.expense_date>=?"; args.append(date_from)
    if date_to: sql+=" AND e.expense_date<=?"; args.append(date_to)
    sql+=" ORDER BY e.expense_date DESC,e.expense_id DESC"
    with get_connection(path) as c: return [dict(r) for r in c.execute(sql,args).fetchall()]



def update_boat_rental_expense_details(expense_id,data,user_id=None,path=DB_PATH):
    allowed={"boat_type","boat_count","hourly_rate","rental_hours","rental_start","rental_end",
             "lessor_name","lessor_phone","paddles_count","life_jackets_count","rental_cost","notes"}
    changes={k:v for k,v in data.items() if k in allowed}
    if not changes: return False
    with get_connection(path) as c:
        row=c.execute("SELECT rental_expense_detail_id FROM boat_rental_expense_details WHERE expense_id=?",(int(expense_id),)).fetchone()
        if not row: raise ValueError("تفاصيل إيجار المركب غير موجودة.")
        sets=",".join(f"{k}=?" for k in changes)
        c.execute(f"UPDATE boat_rental_expense_details SET {sets} WHERE expense_id=?",[*changes.values(),int(expense_id)])
        audit(c,user_id,"UPDATE","boat_rental_expense_details",int(row["rental_expense_detail_id"]),str(sorted(changes)))
    return True

def list_staff_advances(date_from=None,date_to=None,search=None,path=DB_PATH,include_cancelled=False):
    sql="""SELECT a.*,COALESCE((SELECT SUM(r.amount) FROM staff_advance_repayments r WHERE r.advance_id=a.advance_id),0) repaid,
        COALESCE((SELECT SUM(o.amount) FROM staff_advance_offsets o WHERE o.advance_id=a.advance_id),0) offset_amount,
        (SELECT MAX(journal_id) FROM journal_entries j WHERE j.transaction_type='STAFF_ADVANCE' AND j.reference_id=a.advance_id) journal_id
        FROM staff_advances a WHERE 1=1"""
    if not include_cancelled: sql += " AND COALESCE(a.notes,'') NOT LIKE '%ملغي بطلب مدير النظام%'"
    args=[]
    if date_from: sql+=" AND a.advance_date>=?"; args.append(date_from)
    if date_to: sql+=" AND a.advance_date<=?"; args.append(date_to)
    if search:
        sql+=" AND (a.beneficiary_name LIKE ? OR a.beneficiary_type LIKE ? OR COALESCE(a.notes,'') LIKE ?)"
        args.extend([f"%{search}%"]*3)
    sql+=" ORDER BY a.advance_date DESC,a.advance_id DESC"
    with get_connection(path) as c: return [dict(r) for r in c.execute(sql,args).fetchall()]


def update_staff_advance(advance_id,data,user_id,path=DB_PATH):
    aid=int(advance_id); amount=round(float(data.get('amount') or 0),2)
    if amount<=0: raise ValueError("قيمة السلفة يجب أن تكون أكبر من صفر.")
    with get_connection(path) as c:
        row=c.execute("SELECT * FROM staff_advances WHERE advance_id=?",(aid,)).fetchone()
        if not row: raise ValueError("السلفة غير موجودة.")
        if c.execute("SELECT 1 FROM staff_advance_repayments WHERE advance_id=? LIMIT 1",(aid,)).fetchone() or c.execute("SELECT 1 FROM staff_advance_offsets WHERE advance_id=? LIMIT 1",(aid,)).fetchone():
            raise ValueError("لا يمكن تعديل سلفة لها استردادات أو تسويات مرتبطة؛ راجع سجل التسويات أولاً.")
        journal=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='STAFF_ADVANCE' AND reference_id=? ORDER BY journal_id DESC LIMIT 1",(aid,)).fetchone()
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("UPDATE staff_advances SET advance_date=?,beneficiary_type=?,beneficiary_name=?,amount=?,payment_account_code=?,notes=?,staff_id=? WHERE advance_id=?",
            (data['advance_date'],data.get('beneficiary_type') or 'أخرى',data['beneficiary_name'],amount,data['payment_account_code'],data.get('notes'),data.get('staff_id'),aid))
        lines=[('220',amount,0),(data['payment_account_code'],0,amount)]
        if journal:
            jid=update_original_journal_in_transaction(c,int(journal['journal_id']),data['advance_date'],'سلفة - '+data['beneficiary_name'],lines,user_id)
        else:
            jid=post_journal(c,data['advance_date'],'STAFF_ADVANCE',aid,'سلفة - '+data['beneficiary_name'],lines,user_id)
        audit(c,user_id,'UPDATE','staff_advances',aid,f"amount={amount}; original_journal={jid}")
    return aid


def delete_staff_advance(advance_id,user_id,path=DB_PATH):
    aid=int(advance_id)
    with get_connection(path) as c:
        row=c.execute("SELECT * FROM staff_advances WHERE advance_id=?",(aid,)).fetchone()
        if not row: raise ValueError("السلفة غير موجودة.")
        if c.execute("SELECT 1 FROM staff_advance_repayments WHERE advance_id=? LIMIT 1",(aid,)).fetchone() or c.execute("SELECT 1 FROM staff_advance_offsets WHERE advance_id=? LIMIT 1",(aid,)).fetchone():
            raise ValueError("لا يمكن حذف سلفة لها استردادات أو تسويات مرتبطة.")
        journals=[int(x[0]) for x in c.execute("""SELECT j.journal_id FROM journal_entries j
            WHERE j.transaction_type='STAFF_ADVANCE' AND j.reference_id=? AND j.is_posted=1
              AND NOT EXISTS(SELECT 1 FROM journal_corrections x WHERE x.original_journal_id=j.journal_id)
              AND j.transaction_type<>'REVERSAL' ORDER BY j.journal_id DESC LIMIT 1""",(aid,)).fetchall()]
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        for jid in journals:
            c.execute("UPDATE journal_entries SET is_posted=0 WHERE journal_id=?",(jid,))
        c.execute("UPDATE staff_advances SET notes=CASE WHEN COALESCE(notes,'')='' THEN ? ELSE notes || ' | ' || ? END WHERE advance_id=?",
                  ("ملغي بطلب مدير النظام","ملغي بطلب مدير النظام",aid))
        audit(c,user_id,'CANCEL_IN_PLACE','staff_advances',aid,f"original_journals={journals}; no_reversal=true")
    return aid

def add_subscription(data,user_id,path=DB_PATH):
    """Sell a subscription and post its cash/bank receipt and subscription revenue."""
    amount=round(float(data.get("amount",0) or 0),2)
    if amount<=0: raise ValueError("قيمة الاشتراك يجب أن تكون أكبر من صفر.")
    method=str(data.get("payment_method") or "Cash").strip().lower()
    payment_account={"cash":"101","نقدي":"101","bank":"102","بنك":"102"}.get(method)
    if not payment_account: raise ValueError("طريقة دفع الاشتراك يجب أن تكون نقدية أو بنكية.")
    sale_date=str(data["sale_date"])
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        plan=c.execute("SELECT * FROM subscription_plans WHERE plan_id=? AND is_active=1",(int(data["plan_id"]),)).fetchone()
        if not plan: raise ValueError("خطة الاشتراك غير موجودة أو غير نشطة.")
        one_session_price, monthly_price=_rowing_session_price_limits(c)
        if int(plan["sessions_count"] or 0)==1 and monthly_price is not None and amount>=monthly_price:
            raise ValueError(f"قيمة السيشن الواحد يجب أن تكون أقل من أقل اشتراك متعدد الجلسات ({monthly_price:,.2f} ج.م).")
        if int(plan["sessions_count"] or 0)>1 and one_session_price is not None and amount<=one_session_price:
            raise ValueError(f"قيمة الاشتراك متعدد الجلسات يجب أن تكون أكبر من سعر السيشن الواحد ({one_session_price:,.2f} ج.م).")
        revenue_kind,revenue_account,revenue_label=_subscription_revenue_classification(plan)
        customer_id=data.get("customer_id")
        if customer_id is not None:
            if not c.execute(
                    "SELECT 1 FROM customers WHERE customer_id=? AND COALESCE(is_active,1)=1",
                    (int(customer_id),)).fetchone():
                raise ValueError("ملف العميل المرتبط بالاشتراك غير موجود أو غير نشط.")
            if not c.execute(
                    "SELECT 1 FROM customer_segments WHERE customer_id=? AND segment_code='ROWING'",
                    (int(customer_id),)).fetchone():
                raise ValueError("لا يمكن بيع اشتراك إلا لعميل مسجل ضمن عملاء التجديف.")
        cur=c.execute("""INSERT INTO subscription_sales(sale_date,plan_id,customer_name,amount,payment_method,
                     payment_account_code,expiry_date,created_by,customer_id)
                     VALUES(?,?,?,?,?,?,?,?,?)""",
                     (sale_date,int(data["plan_id"]),data.get("customer_name"),amount,
                      "Cash" if payment_account=="101" else "Bank",payment_account,data.get("expiry_date"),user_id,customer_id))
        sid=cur.lastrowid
        post_journal(c,sale_date,"SUBSCRIPTION",sid,revenue_label+": "+str(plan["plan_name"]),
                     [(payment_account,amount,0),(revenue_account,0,amount)],user_id)
        audit(c,user_id,"CREATE","subscription_sales",sid,
              f"amount={amount};plan={plan['plan_id']};classification={revenue_kind};revenue_account={revenue_account}")
        return sid


def add_reception_revenue(data,user_id,path=DB_PATH):
    """Atomically register a reception operation, its reservation, revenue and journal.

    This is the common intake path for Kayak, Rowing one-off sessions, Ergometer,
    Lanch, SUP and Yoga. Existing accounting sources remain authoritative.
    """
    amount=round(float(data["total_amount"]),2)
    participants=int(data.get("participants",1))
    if participants<1:
        raise ValueError("عدد الأفراد يجب أن يكون واحدًا على الأقل.")
    if amount<=0:
        raise ValueError("إجمالي المبلغ يجب أن يكون أكبر من صفر.")
    parts={k:round(float(data.get(k,0) or 0),2) for k in
           ("cash_amount","bank_amount","vodafone_amount","waffarha_amount")}
    if any(v<0 for v in parts.values()) or abs(amount-sum(parts.values()))>0.009:
        raise ValueError("يجب أن يساوي إجمالي الإيراد مجموع وسائل التحصيل.")
    operation_date=str(data["operation_date"])
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        customer_id=data.get("customer_id")
        customer=None
        if customer_id not in (None, ""):
            customer=c.execute("SELECT customer_id,customer_name FROM customers WHERE customer_id=? AND COALESCE(is_active,1)=1",
                               (int(customer_id),)).fetchone()
            if not customer:
                raise ValueError("ملف العميل المرتبط غير موجود أو غير نشط.")
        customer_name=(customer["customer_name"] if customer else str(data.get("customer_name") or "").strip())
        if not customer_name:
            raise ValueError("اكتب اسم العميل أو المتدرب.")
        activity=c.execute("SELECT activity_id,activity_name,revenue_account_code FROM activities WHERE activity_id=? AND is_active=1",
                           (int(data["activity_id"]),)).fetchone()
        if not activity or not activity["revenue_account_code"]:
            raise ValueError("النشاط غير موجود أو لا يرتبط بحساب إيراد.")
        activity_code=str(activity["activity_name"]).upper()
        unit_price=round(amount/participants,2)
        calculation_type="ROWING_SESSION" if activity_code=="ROWING" else "DIRECT"
        if activity_code=="ROWING":
            unit_price=_validate_rowing_session_unit_price(c,amount,participants)
        segment={"KAYAKING":"KAYAK","ROWING":"ROWING"}.get(activity_code)
        if segment and customer:
            c.execute("INSERT OR IGNORE INTO customer_segments(customer_id,segment_code,assigned_by,source) VALUES(?,?,?,'RECEPTION')",
                      (int(customer["customer_id"]),segment,user_id))
        description=str(data.get("description") or activity["activity_name"]).strip()
        notes=str(data.get("notes") or "").strip()
        existing_reservation_id=data.get("reservation_id")
        if existing_reservation_id is not None:
            booking=c.execute("SELECT * FROM reservations WHERE reservation_id=?",(int(existing_reservation_id),)).fetchone()
            if not booking: raise ValueError("الحجز المسبق المرتبط غير موجود.")
            if booking["status"] in {"CANCELLED","NO_SHOW","OPERATING","ARRIVED"}: raise ValueError("حالة الحجز لا تسمح بتسجيل الوصول مرة أخرى.")
            if customer and booking["customer_id"] is not None and int(booking["customer_id"])!=int(customer["customer_id"]): raise ValueError("العميل المختار لا يطابق العميل المسجل في الحجز.")
            if int(booking["activity_id"] or 0)!=int(activity["activity_id"]): raise ValueError("النشاط المختار لا يطابق نشاط الحجز.")
            if int(booking["participants"])!=participants: raise ValueError("عدد الحضور لا يطابق عدد أفراد الحجز.")
            if booking["discount_status"]=="PROPOSED": raise ValueError("يجب اعتماد الخصم المقترح قبل تنفيذ الحجز.")
            if c.execute("SELECT 1 FROM revenues WHERE reservation_id=?",(int(existing_reservation_id),)).fetchone(): raise ValueError("تم تسجيل إيراد لهذا الحجز من قبل؛ منعًا للتكرار.")
            reservation_id=int(existing_reservation_id)
            unapplied=float(c.execute("SELECT COALESCE(SUM(amount-applied_amount),0) FROM reservation_deposits WHERE reservation_id=?",(reservation_id,)).fetchone()[0])
            net=float(booking["net_amount"] or booking["total_amount"])
            outstanding=round(max(0,net-float(booking["paid_amount"] or 0)),2)
            if abs(amount-outstanding)>0.009: raise ValueError(f"المبلغ المطلوب عند الاستقبال هو المتبقي بعد العربون: {outstanding:.2f} جنيه.")
            if abs(unapplied-float(booking["paid_amount"] or 0))>0.009 and unapplied>0.009:
                raise ValueError("تعذر مطابقة العربون غير المستخدم مع رصيد الحجز؛ يلزم مراجعة حساب العربون.")
            c.execute("UPDATE reservations SET status='OPERATING',customer_id=? WHERE reservation_id=?",(customer["customer_id"] if customer else None,reservation_id))
        else:
            cur=c.execute("""INSERT INTO reservations(reservation_date,reservation_time,customer_id,activity_id,
                         participants,total_amount,status,notes,created_by)
                         VALUES(?,?,?,?,?,?,'OPERATING',?,?)""",
                      (operation_date,data.get("operation_time") or "",customer["customer_id"] if customer else None,activity["activity_id"],participants,amount,
                       "نوع العملية: "+str(data.get("operation_type") or activity["activity_name"])+(("\n"+notes) if notes else ""),user_id))
            reservation_id=cur.lastrowid
        cur=c.execute("""INSERT INTO revenues(revenue_date,activity_id,description,customer_name,total_amount,
                         cash_amount,bank_amount,vodafone_amount,waffarha_amount,revenue_account_code,
                         reservation_id,created_by,operation_date,calculation_type,quantity,unit_price)
                         VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (operation_date,activity["activity_id"],description,customer_name,amount,
                       parts["cash_amount"],parts["bank_amount"],parts["vodafone_amount"],parts["waffarha_amount"],
                       activity["revenue_account_code"],reservation_id,user_id,operation_date,calculation_type,participants,unit_price))
        revenue_id=cur.lastrowid
        collected=parts["cash_amount"]+parts["bank_amount"]+parts["vodafone_amount"]
        if collected:
            lines=[]
            if parts["cash_amount"]: lines.append(("101",parts["cash_amount"],0))
            if parts["bank_amount"]: lines.append(("102",parts["bank_amount"],0))
            if parts["vodafone_amount"]: lines.append(("104",parts["vodafone_amount"],0))
            lines.append((activity["revenue_account_code"],0,collected))
            post_journal(c,operation_date,"REVENUE",revenue_id,description,lines,user_id)
        if parts["waffarha_amount"]:
            gross=parts["waffarha_amount"]
            commission=round(gross*0.10,2)
            receivable=round(gross-commission,2)
            c.execute("UPDATE revenues SET waffarha_commission_amount=?,waffarha_receivable_amount=? WHERE revenue_id=?",(commission,receivable,revenue_id))
            post_journal(c,operation_date,"WAFFARHA_RECEIVABLE",revenue_id,
                         "إثبات مستحق وفرها بعد خصم عمولة 10%",
                         [("203",receivable,0),("6201",commission,0),("209",0,gross)],user_id)
        if existing_reservation_id is not None:
            deposits=c.execute("SELECT deposit_id,amount,applied_amount FROM reservation_deposits WHERE reservation_id=? AND amount>applied_amount ORDER BY deposit_id",(reservation_id,)).fetchall()
            for deposit in deposits:
                remaining_deposit=round(float(deposit["amount"])-float(deposit["applied_amount"]),2)
                if remaining_deposit>0:
                    post_journal(c,operation_date,"RESERVATION_DEPOSIT_APPLY",int(deposit["deposit_id"]),
                        "تسوية عربون الحجز عند تنفيذ النشاط رقم "+str(reservation_id),
                        [("210",remaining_deposit,0),(activity["revenue_account_code"],0,remaining_deposit)],user_id)
                    c.execute("UPDATE reservation_deposits SET applied_amount=amount WHERE deposit_id=?",(int(deposit["deposit_id"]),))
            paid_total=round(float(booking["paid_amount"] or 0)+amount,2)
            c.execute("UPDATE reservations SET paid_amount=?,remaining_amount=MAX(0,COALESCE(net_amount,total_amount)-?),status='ARRIVED' WHERE reservation_id=?",
                      (paid_total,paid_total,reservation_id))
        audit(c,user_id,"CREATE","reservations",reservation_id,
              f"Reception operation; activity={activity['activity_name']}; participants={participants}")
        audit(c,user_id,"CREATE","revenues",revenue_id,
              f"Reception revenue linked to reservation {reservation_id}")
        return {"reservation_id":reservation_id,"revenue_id":revenue_id}

def record_kayak_captain_rates(revenue_id, operation_type, participants, captain_ids, user_id, path=DB_PATH, captain_groups=None, rate_mode="FIXED", rate_value=None, captain_rates=None, launch_captain_id=None, launch_rate=None, pay_immediately=True):
    """Record kayak captains and immediately pay every operation rate from cash 101.

    Kayak captain wages are never accrued for later settlement. The operation
    assignment, cash payment receipt, and balanced wage/cash journal are created
    atomically for each captain on the operation date. ``pay_immediately`` is
    retained only for compatibility with older callers; it cannot disable policy.
    """
    pay_immediately = True
    operation_type=str(operation_type); participants=int(participants); rate_mode=str(rate_mode or "FIXED").upper()
    # Accept either a registered captain ID or a manually typed full name.
    # Names are resolved/created inside the same transaction as the wage accrual.
    def captain_token(value):
        if value in (None, ""):
            return None
        raw=str(value).strip()
        if not raw:
            return None
        return int(raw) if raw.isdigit() else raw
    tokens=[captain_token(x) for x in captain_ids]
    tokens=[x for x in tokens if x is not None]
    if operation_type not in {"Yacht Drive","Kayaking Ride"}: raise ValueError("نوع تشغيل الكاياك غير صحيح.")
    if participants<1: raise ValueError("عدد الأفراد يجب أن يكون أكبر من صفر.")
    if len(tokens)>5: raise ValueError("الحد الأقصى خمسة كباتن كاياك للعملية الواحدة، بالإضافة إلى كابتن اللنش.")
    token_keys=[str(x).strip().casefold() for x in tokens]
    if len(token_keys)!=len(set(token_keys)): raise ValueError("لا يمكن تكرار اسم الكابتن.")
    manual_rates_raw={str(k).strip():float(v) for k,v in (captain_rates or {}).items()}
    manual_rates={}
    launch_token=captain_token(launch_captain_id)
    if captain_rates is not None:
        if set(manual_rates_raw)!={str(x) for x in tokens}: raise ValueError("يجب إدخال ريت يدوي لكل كابتن مختار.")
        if any(not math.isfinite(v) or v<=0 for v in manual_rates_raw.values()): raise ValueError("قيمة الريت يجب أن تكون رقمًا صحيحًا أكبر من صفر.")
        if launch_token is not None and str(launch_token).strip().casefold() in token_keys: raise ValueError("كابتن اللنش يجب أن يكون مختلفًا عن كباتن الكاياك.")
        if launch_token is not None and (launch_rate is None or not math.isfinite(float(launch_rate)) or float(launch_rate)<=0): raise ValueError("أدخل ريت كابتن اللنش بصورة صحيحة.")
        if not tokens and launch_token is None: raise ValueError("اختر كابتنًا واحدًا على الأقل.")
    else:
        if not tokens: raise ValueError("اختر كابتنًا واحدًا على الأقل دون تكرار.")
        if rate_mode not in {"FIXED","PERCENT"}: raise ValueError("طريقة حساب الريت غير صحيحة.")
        legacy_ids=[int(x) for x in tokens if isinstance(x,int)]
        if len(legacy_ids)!=len(tokens): raise ValueError("أدخل اسم الكابتن كاملًا مع قيمة ريت محددة.")
        groups={int(k):int(v) for k,v in (captain_groups or {}).items()}
        if operation_type=="Kayaking Ride":
            if groups and set(groups)!=set(legacy_ids): raise ValueError("حدد رقم المجموعة لكل كابتن مشارك.")
            if any(v<1 for v in groups.values()): raise ValueError("رقم المجموعة يجب أن يكون أكبر من صفر.")
        else: groups={cid:1 for cid in legacy_ids}
        fixed_default=(30 if participants<=3 else 60 if participants<=7 else 90) if operation_type=="Yacht Drive" else 90
        value=float(rate_value if rate_value not in (None, "") else fixed_default)
        if value<=0: raise ValueError("قيمة الريت يجب أن تكون أكبر من صفر.")
        if rate_mode=="PERCENT" and value>100: raise ValueError("النسبة يجب ألا تتجاوز 100%.")
    groups={int(k):int(v) for k,v in (captain_groups or {}).items()}
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        revenue=c.execute("SELECT revenue_id,revenue_date,total_amount,activity_id FROM revenues WHERE revenue_id=?",(int(revenue_id),)).fetchone()
        if not revenue: raise ValueError("الإيراد المرتبط بالتشغيل غير موجود.")
        activity=c.execute("SELECT activity_name FROM activities WHERE activity_id=?",(revenue["activity_id"],)).fetchone()
        if not activity or str(activity["activity_name"]).upper()!="KAYAKING": raise ValueError("يمكن تسجيل ريت الكباتن على إيراد نشاط الكاياك فقط.")
        existing=c.execute("SELECT COUNT(*) FROM kayak_operation_captains WHERE revenue_id=?",(int(revenue_id),)).fetchone()[0]
        if existing: raise ValueError("تم تسجيل ريتات الكباتن لهذه العملية من قبل.")
        def resolve_captain(token):
            if isinstance(token,int):
                row=c.execute("SELECT captain_id,captain_name FROM captains WHERE captain_id=? AND is_active=1",(token,)).fetchone()
                if not row: raise ValueError("أحد الكباتن المختارين غير موجود أو غير نشط.")
                return int(row["captain_id"]),row
            name=" ".join(str(token).split())
            if len(name)<2: raise ValueError("اكتب اسم الكابتن كاملًا.")
            row=c.execute("SELECT captain_id,captain_name FROM captains WHERE lower(trim(captain_name))=lower(?) ORDER BY is_active DESC,captain_id LIMIT 1",(name,)).fetchone()
            if row:
                if not int(row["captain_id"]): raise ValueError("اسم الكابتن غير صالح.")
                active=c.execute("SELECT is_active FROM captains WHERE captain_id=?",(row["captain_id"],)).fetchone()
                if not active or not active["is_active"]: raise ValueError("الكابتن مسجل لكنه غير نشط.")
                return int(row["captain_id"]),row
            cur=c.execute("INSERT INTO captains(captain_name,is_active) VALUES(?,1)",(name,))
            return int(cur.lastrowid),{"captain_id":int(cur.lastrowid),"captain_name":name}
        resolved=[]; captain_rows={}; resolved_rates={}
        for token in tokens:
            cid,row=resolve_captain(token)
            if cid in captain_rows: raise ValueError("لا يمكن تكرار اسم الكابتن.")
            resolved.append(cid); captain_rows[cid]=row
            if captain_rates is not None: resolved_rates[cid]=manual_rates_raw[str(token)]
        ids=resolved
        launch_id=None
        if launch_token is not None:
            launch_id,launch_row=resolve_captain(launch_token)
            if launch_id in captain_rows: raise ValueError("كابتن اللنش يجب أن يكون مختلفًا عن كباتن الكاياك.")
            captain_rows[launch_id]=launch_row
        if captain_rates is not None:
            manual_rates=resolved_rates
        selected_ids=ids+([launch_id] if launch_id is not None else [])
        created=[]
        assignments=[]
        for cid in ids:
            if captain_rates is not None:
                amount=round(manual_rates[cid],2); mode="FIXED"; entered=amount; base=0.0
            else:
                amount=round(float(revenue["total_amount"])*value/100,2) if rate_mode=="PERCENT" else round(value,2)
                mode=rate_mode; entered=value; base=float(revenue["total_amount"]) if rate_mode=="PERCENT" else 0.0
            assignments.append((cid,amount,"KAYAK",groups.get(cid,1),mode,entered,base))
        if launch_id is not None:
            amount=round(float(launch_rate),2) if captain_rates is not None else round(float(launch_rate),2)
            assignments.append((launch_id,amount,"LANCH",1,"FIXED",amount,0.0))
        if pay_immediately:
            _stage47_check_date(c, str(revenue["revenue_date"]), "تاريخ صرف ريت كابتن الكاياك")
            cash=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code='101'").fetchone()
            if not cash or cash["account_type"]!="ASSET" or not cash["is_active"]:
                raise ValueError("حساب الصندوق 101 غير نشط؛ لم يتم تسجيل الريت أو صرفه.")
        for cid,accrued,role,group_no,mode,entered,base in assignments:
            captain=captain_rows[cid]
            cur=c.execute("""INSERT INTO kayak_operation_captains(revenue_id,captain_id,operation_type,participants,rate,group_number,wage_journal_id,created_by,rate_mode,rate_value,rate_base_amount,assignment_role,rate_date)
                VALUES(?,?,?,?,?,?,NULL,?,?,?,?,?,?)""",
                (int(revenue_id),cid,operation_type,participants,accrued,group_no,user_id,mode,entered,base,role,revenue["revenue_date"]))
            assignment_id=int(cur.lastrowid)
            payment_id=None; payment_journal_id=None
            if pay_immediately:
                duplicate=c.execute("""SELECT 1 FROM captain_payments p
                    WHERE p.revenue_id=? AND p.captain_id=? AND p.wage_type='KAYAK_DAILY'
                      AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
                    LIMIT 1""",(int(revenue_id),int(cid))).fetchone()
                if duplicate:
                    raise ValueError(f"سبق تسجيل صرف ريت {captain['captain_name']} على عملية الإيراد نفسها.")
                role_label="كابتن لنش" if role=="LANCH" else "كابتن كاياك"
                pay_note=f"سداد فوري لريت {role_label} من الإيراد رقم {int(revenue_id)}"
                payment_cur=c.execute("""INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,revenue_id,notes,created_by,payment_account_code)
                    VALUES(?,?,'KAYAK_DAILY',?,?,?,?, '101')""",
                    (str(revenue["revenue_date"]),int(cid),float(accrued),int(revenue_id),pay_note,user_id))
                payment_id=int(payment_cur.lastrowid)
                payment_journal_id=post_journal(c,str(revenue["revenue_date"]),"KAYAK_WAGE_SETTLEMENT",payment_id,
                    f"صرف فوري لريت {role_label} - {captain['captain_name']} - إيراد {int(revenue_id)}",
                    [("5101",float(accrued),0),("101",0,float(accrued))],user_id)
            created.append({"assignment_id":assignment_id,"captain_id":cid,"captain_name":captain["captain_name"],"rate":accrued,
                "group_number":group_no,"rate_mode":mode,"rate_value":entered,"assignment_role":role,
                "payment_id":payment_id,"payment_journal_id":payment_journal_id,"paid_immediately":bool(pay_immediately)})
        audit(c,user_id,"CREATE","kayak_operation_captains",int(revenue_id),
            f"captains={len(ids)};launch_captain={launch_id};manual_rates={manual_rates};launch_rate={launch_rate};operation={operation_type};paid_immediately={bool(pay_immediately)};payment_account=101")
        return created



def correct_revenue_date(revenue_id, new_date, correction_date=None, reason="", user_id=None, correct_journal=True, path=DB_PATH):
    """Correct an operation date and its same-day, immediately-paid kayak wage entries.

    Revenue, operational rate, cash payment and linked journal header dates move
    together when they represent the same original operation day. Journal IDs,
    amounts and journal lines remain unchanged. Independent historical payments
    whose actual cash date differs from the operation date are not moved.
    """
    try:
        new_day=date.fromisoformat(str(new_date))
    except (TypeError,ValueError):
        raise ValueError("التاريخ غير صحيح؛ استخدم YYYY-MM-DD.")
    if new_day.isoformat()!=str(new_date):
        raise ValueError("صيغة التاريخ غير صحيحة؛ استخدم YYYY-MM-DD.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        _ensure_stage47_schema(c)
        revenue=c.execute("SELECT * FROM revenues WHERE revenue_id=?",(int(revenue_id),)).fetchone()
        if not revenue:
            raise ValueError("عملية الإيراد غير موجودة.")
        old_date=str(revenue['revenue_date'])
        if old_date==str(new_date):
            raise ValueError("التاريخ الجديد مطابق للتاريخ الحالي.")
        linked=c.execute("""SELECT journal_id FROM journal_entries WHERE reference_id=?
            AND transaction_type IN ('REVENUE','WAFFARHA_RECEIVABLE')
            AND is_posted=1 ORDER BY journal_id""",(int(revenue_id),)).fetchall()
        if correct_journal and not linked:
            raise ValueError("لم يتم العثور على قيود مرحلة مرتبطة بالإيراد؛ لم يتم تغيير أي بيانات.")
        journal_ids={int(r['journal_id']) for r in linked}
        if correct_journal and journal_ids:
            marks=','.join('?' for _ in journal_ids)
            c.execute(f"UPDATE journal_entries SET journal_date=? WHERE journal_id IN ({marks})",(str(new_date),*sorted(journal_ids)))

        # The direct kayak workflow pays each captain immediately. When the
        # operation date is corrected, move only those linked cash vouchers that
        # were paid on the original operation date, plus their posted journals.
        payment_ids=[]
        payment_journal_ids=[]
        if correct_journal:
            payment_rows=c.execute("""SELECT payment_id,payment_date FROM captain_payments
                WHERE revenue_id=? AND wage_type='KAYAK_DAILY'
                  AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=captain_payments.payment_id)
                ORDER BY payment_id""",(int(revenue_id),)).fetchall()
            for payment in payment_rows:
                payment_id=int(payment['payment_id'])
                if str(payment['payment_date'])==old_date:
                    c.execute("UPDATE captain_payments SET payment_date=? WHERE payment_id=?",(str(new_date),payment_id))
                    payment_ids.append(payment_id)
                    payment_journals=c.execute("""SELECT journal_id FROM journal_entries
                        WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=? AND is_posted=1""",(payment_id,)).fetchall()
                    for item in payment_journals:
                        journal_id=int(item['journal_id'])
                        c.execute("UPDATE journal_entries SET journal_date=? WHERE journal_id=?",(str(new_date),journal_id))
                        payment_journal_ids.append(journal_id)
                        journal_ids.add(journal_id)

        # A rate date is the operational date on this assignment. It follows
        # the revenue operation date regardless of whether the user elected
        # to move the accounting journal headers.
        c.execute("""UPDATE kayak_operation_captains SET rate_date=?
            WHERE revenue_id=? AND (rate_date IS NULL OR rate_date='' OR rate_date=?)""",
            (str(new_date),int(revenue_id),old_date))

        revenue_columns={x[1] for x in c.execute("PRAGMA table_info(revenues)")}
        if "operation_date" in revenue_columns and str(revenue["operation_date"] or old_date)==old_date:
            c.execute("UPDATE revenues SET revenue_date=?,operation_date=? WHERE revenue_id=?",(str(new_date),str(new_date),int(revenue_id)))
        else:
            c.execute("UPDATE revenues SET revenue_date=? WHERE revenue_id=?",(str(new_date),int(revenue_id)))
        audit(c,user_id,"EDIT_REVENUE_DATE","revenues",int(revenue_id),
              f"revenue_date: {old_date} -> {new_date}; journal_headers_updated_in_place={bool(correct_journal)}; journal_ids={sorted(journal_ids)}; linked_kayak_payments_moved={payment_ids}")
        return {"revenue_id":int(revenue_id),"old_date":old_date,"new_date":str(new_date),
                "reversal_journal_ids":[],"replacement_journal_ids":[],"updated_journal_ids":sorted(journal_ids),
                "updated_payment_ids":payment_ids,"journal_corrected":bool(correct_journal)}


def shift_kayak_captain_rate_day(from_date, to_date, user_id=None, path=DB_PATH):
    """Move kayak rate, linked immediate cash payment, and journal dates together."""
    try:
        old_day=date.fromisoformat(str(from_date)); new_day=date.fromisoformat(str(to_date))
    except (TypeError,ValueError):
        raise ValueError("التاريخ غير صحيح؛ استخدم YYYY-MM-DD.")
    if old_day.isoformat()!=str(from_date) or new_day.isoformat()!=str(to_date):
        raise ValueError("صيغة التاريخ غير صحيحة؛ استخدم YYYY-MM-DD.")
    if old_day==new_day:
        raise ValueError("التاريخان متطابقان.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        _ensure_stage47_schema(c)
        cols={r[1] for r in c.execute("PRAGMA table_info(kayak_operation_captains)")}
        if "rate_date" not in cols:
            c.execute("ALTER TABLE kayak_operation_captains ADD COLUMN rate_date TEXT")
            c.execute("UPDATE kayak_operation_captains SET rate_date=(SELECT revenue_date FROM revenues WHERE revenues.revenue_id=kayak_operation_captains.revenue_id) WHERE rate_date IS NULL OR TRIM(rate_date)=''")
        rows=c.execute("""SELECT k.assignment_id,k.revenue_id,k.captain_id,k.wage_journal_id,k.rate_date
            FROM kayak_operation_captains k WHERE COALESCE(k.rate_date,(SELECT r.revenue_date FROM revenues r WHERE r.revenue_id=k.revenue_id))=?
            ORDER BY k.assignment_id""",(old_day.isoformat(),)).fetchall()
        if not rows:
            raise ValueError("لا توجد سجلات ريت كباتن بهذا التاريخ.")
        journal_ids=set()
        for r in rows:
            c.execute("UPDATE kayak_operation_captains SET rate_date=? WHERE assignment_id=?",(new_day.isoformat(),int(r["assignment_id"])))
            if r["wage_journal_id"] is not None:
                c.execute("UPDATE journal_entries SET journal_date=? WHERE journal_id=? AND is_posted=1 AND transaction_type='KAYAK_WAGE_ACCRUAL'",(new_day.isoformat(),int(r["wage_journal_id"])))
                journal_ids.add(int(r["wage_journal_id"]))
            linked_payments=c.execute("""SELECT payment_id FROM captain_payments
                WHERE revenue_id=? AND captain_id=? AND wage_type='KAYAK_DAILY'
                  AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=captain_payments.payment_id)""",
                (int(r["revenue_id"]),int(r["captain_id"]))).fetchall()
            for payment in linked_payments:
                payment_id=int(payment["payment_id"])
                c.execute("UPDATE captain_payments SET payment_date=? WHERE payment_id=?",(new_day.isoformat(),payment_id))
                linked_journals=c.execute("""SELECT journal_id FROM journal_entries
                    WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=? AND is_posted=1""",(payment_id,)).fetchall()
                for journal in linked_journals:
                    jid=int(journal["journal_id"])
                    c.execute("UPDATE journal_entries SET journal_date=? WHERE journal_id=?",(new_day.isoformat(),jid))
                    journal_ids.add(jid)
            audit(c,user_id,"SHIFT_KAYAK_CAPTAIN_RATE_DATE","kayak_operation_captains",int(r["assignment_id"]),
                  f"rate_date {old_day.isoformat()}->{new_day.isoformat()}; linked instant payment and journal dates updated; revenue_date unchanged")
        return {"from_date":old_day.isoformat(),"to_date":new_day.isoformat(),"operations":len({int(r["revenue_id"]) for r in rows}),
                "assignments":len(rows),"journals_updated":len(journal_ids)}


def correct_kayak_captain_rate(assignment_id, new_captain_id, new_rate, correction_date, reason="", user_id=None,
                               correct_journal=True, path=DB_PATH):
    """Correct kayak rate and, when immediately paid, update that payout/journal in place."""
    import json
    try:
        amount=round(float(new_rate),2)
    except (TypeError,ValueError,OverflowError):
        raise ValueError("قيمة الريت غير صحيحة.")
    if not math.isfinite(amount) or amount<=0:
        raise ValueError("قيمة الريت يجب أن تكون أكبر من صفر.")
    try:
        correction_day=date.fromisoformat(str(correction_date))
    except (TypeError,ValueError):
        raise ValueError("تاريخ الريت غير صحيح؛ استخدم YYYY-MM-DD.")
    correction_iso=correction_day.isoformat()
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        _ensure_stage47_schema(c)
        _ensure_stage49_schema(c)
        row=c.execute("""SELECT k.*,COALESCE(k.rate_date,r.revenue_date) AS rate_date,r.revenue_date,r.revenue_id,ca.captain_name old_captain_name
            FROM kayak_operation_captains k JOIN revenues r USING(revenue_id)
            JOIN captains ca ON ca.captain_id=k.captain_id WHERE k.assignment_id=?""",(int(assignment_id),)).fetchone()
        if not row: raise ValueError("سجل ريت الكابتن غير موجود.")
        captain=c.execute("SELECT captain_id,captain_name FROM captains WHERE captain_id=? AND is_active=1",(int(new_captain_id),)).fetchone()
        if not captain: raise ValueError("اسم الكابتن المختار غير موجود أو غير نشط.")
        duplicate=c.execute("SELECT 1 FROM kayak_operation_captains WHERE revenue_id=? AND captain_id=? AND assignment_id<>?",(row['revenue_id'],int(new_captain_id),int(assignment_id))).fetchone()
        if duplicate: raise ValueError("هذا الكابتن مسجل بالفعل في العملية نفسها.")
        _stage47_check_date(c, correction_iso, "تاريخ الريت بعد التعديل")
        payment=c.execute("""SELECT * FROM captain_payments WHERE revenue_id=? AND captain_id=? AND wage_type='KAYAK_DAILY'
            AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=captain_payments.payment_id)
            ORDER BY payment_id DESC LIMIT 1""",(int(row['revenue_id']),int(row['captain_id']))).fetchone()
        updated_payment_id=None; updated_journal_id=None
        if payment:
            if c.execute("SELECT 1 FROM captain_payment_corrections WHERE payment_id=?",(int(payment['payment_id']),)).fetchone():
                raise ValueError("سبق تصحيح صرف هذا الريت؛ يلزم مراجعته قبل تعديل إضافي.")
            if payment['expense_id'] is not None:
                raise ValueError("هذا الريت مرتبط بمصروف تاريخي مباشر؛ يلزم مراجعته محاسبيًا قبل التعديل.")
            journals=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=? AND is_posted=1",(int(payment['payment_id']),)).fetchall()
            if len(journals)!=1:
                raise ValueError("تعذر التحقق من قيد الصرف الفوري المرتبط بالريت؛ لم يتم التعديل.")
            journal_id=int(journals[0]['journal_id'])
            lines=c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(journal_id,)).fetchall()
            old_amount=round(float(payment['amount']),2)
            if len(lines)!=2 or abs(sum(float(x['debit']) for x in lines)-old_amount)>.009 or abs(sum(float(x['credit']) for x in lines)-old_amount)>.009:
                raise ValueError("قيد الصرف المرتبط بالريت غير متوازن أو لا يطابق المبلغ الأصلي؛ لم يتم التعديل.")
            old_values={"captain_id":int(payment['captain_id']),"amount":old_amount,"payment_date":str(payment['payment_date']),"payment_account_code":str(payment['payment_account_code']),"notes":str(payment['notes'] or "")}
            new_values={"captain_id":int(new_captain_id),"amount":amount,"payment_date":correction_iso,"payment_account_code":"101","notes":str(payment['notes'] or "") + " | تعديل مرتبط بريت العملية"}
            c.execute("UPDATE captain_payments SET captain_id=?,amount=?,payment_date=?,notes=? WHERE payment_id=?",
                      (int(new_captain_id),amount,correction_iso,new_values['notes'],int(payment['payment_id'])))
            c.execute("UPDATE journal_entries SET journal_date=?,description=? WHERE journal_id=?",
                      (correction_iso,f"صرف فوري لريت كابتن كاياك - {captain['captain_name']} - إيراد {int(row['revenue_id'])}",journal_id))
            c.execute("DELETE FROM journal_lines WHERE journal_id=?",(journal_id,))
            c.executemany("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",
                          [(journal_id,"5101",amount,0),(journal_id,"101",0,amount)])
            c.execute("INSERT INTO captain_payment_corrections(payment_id,correction_date,reason,old_values,new_values,reversal_journal_ids,replacement_journal_ids,created_by) VALUES(?,?,?,?,?,?,?,?)",
                      (int(payment['payment_id']),correction_iso,str(reason or "تعديل ريت كاياك مدفوع"),json.dumps(old_values,ensure_ascii=False),json.dumps(new_values,ensure_ascii=False),json.dumps([]),json.dumps([journal_id]),user_id))
            updated_payment_id=int(payment['payment_id']); updated_journal_id=journal_id
        c.execute("UPDATE kayak_operation_captains SET captain_id=?,rate=?,rate_date=? WHERE assignment_id=?",
                  (int(new_captain_id),amount,correction_iso,int(assignment_id)))
        audit(c,user_id,"EDIT_KAYAK_CAPTAIN_RATE_AND_PAYMENT" if payment else "EDIT_KAYAK_CAPTAIN_RATE",
              "kayak_operation_captains",int(assignment_id),
              f"captain {row['captain_id']}->{new_captain_id}; rate {row['rate']}->{amount}; rate_date {row['rate_date']}->{correction_iso}; paid_payment={updated_payment_id}; journal={updated_journal_id}")
        return {"assignment_id":int(assignment_id),"old_rate":float(row['rate']),"new_rate":amount,
                "old_captain_id":int(row['captain_id']),"new_captain_id":int(new_captain_id),
                "journal_id":updated_journal_id,"journal_updated":bool(payment),"payment_id":updated_payment_id,"date":correction_iso}

def _kayak_legacy_paid_wage_expenses(date_from, date_to, path=DB_PATH):
    """Safely classify old 5101 expense rows without adding a duplicate to operation rates.

    New kayak rates are paid with the operation and are the primary source. A legacy
    5101 expense is included only on a date with no kayak operation-rate assignment and
    no KAYAK_DAILY cash payment record. Overlapping legacy rows remain visible as
    review-only evidence and are not added a second time.
    """
    if str(date_from) > str(date_to):
        raise ValueError("تاريخ بداية الأجور يجب ألا يتجاوز تاريخ نهايتها.")
    included_by_day={}
    included_total=0.0
    excluded_total=0.0
    with get_connection(path) as c:
        rows=c.execute("""SELECT e.expense_id,e.expense_date,e.amount
            FROM expenses e
            WHERE e.expense_account_code='5101'
              AND date(e.expense_date) BETWEEN date(?) AND date(?)
              AND NOT EXISTS(SELECT 1 FROM captain_payments p WHERE p.expense_id=e.expense_id)
            ORDER BY date(e.expense_date),e.expense_id""",(date_from,date_to)).fetchall()
        for row in rows:
            day=str(row["expense_date"] or "")[:10]
            amount=round(float(row["amount"] or 0),2)
            has_operation=c.execute("""SELECT 1 FROM kayak_operation_captains k
                JOIN revenues r ON r.revenue_id=k.revenue_id
                WHERE date(COALESCE(k.rate_date,r.operation_date,r.revenue_date))=date(?) LIMIT 1""",(day,)).fetchone()
            has_daily_payment=c.execute("""SELECT 1 FROM captain_payments p
                WHERE p.wage_type='KAYAK_DAILY' AND date(p.payment_date)=date(?)
                  AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
                LIMIT 1""",(day,)).fetchone()
            if has_operation or has_daily_payment:
                excluded_total+=amount
                continue
            included_total+=amount
            included_by_day[day]=round(included_by_day.get(day,0.0)+amount,2)
    return {"included_total":round(included_total,2),"excluded_total":round(excluded_total,2),
            "by_day":included_by_day}


def _kayak_paid_wages_by_day(date_from, date_to, path=DB_PATH):
    """Return paid kayak wages by accounting day without counting duplicate vouchers.

    Every operation assignment is paid on its operation date. An explicitly-linked
    voucher is only evidence of that payment when captain/revenue/amount match.
    Unlinked legacy vouchers are matched one-to-one by captain/date/amount; any
    unmatched amount (including another payout on the same day) remains included.
    Legacy 5101 expenses are added only on days not already covered by an operation
    or KAYAK_DAILY cash payment.
    """
    if str(date_from) > str(date_to):
        raise ValueError("تاريخ بداية الأجور يجب ألا يتجاوز تاريخ نهايتها.")
    by_day={}
    with get_connection(path) as c:
        operations=c.execute("""SELECT k.captain_id,k.revenue_id,
                ROUND(COALESCE(k.rate,0),2) amount,
                date(COALESCE(k.rate_date,r.operation_date,r.revenue_date)) operation_day
            FROM kayak_operation_captains k JOIN revenues r ON r.revenue_id=k.revenue_id
            WHERE date(COALESCE(k.rate_date,r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)
            ORDER BY operation_day,k.assignment_id""",(date_from,date_to)).fetchall()
        payments=c.execute("""SELECT p.payment_id,p.captain_id,p.revenue_id,
                ROUND(COALESCE(p.amount,0),2) amount,date(p.payment_date) payment_day
            FROM captain_payments p WHERE p.wage_type='KAYAK_DAILY'
              AND date(p.payment_date) BETWEEN date(?) AND date(?)
              AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
            ORDER BY date(p.payment_date),p.payment_id""",(date_from,date_to)).fetchall()
    operation_counts={}
    for operation in operations:
        day=str(operation['operation_day'] or '')
        amount=round(float(operation['amount'] or 0),2)
        if day:
            by_day[day]=round(by_day.get(day,0.0)+amount,2)
        key=(int(operation['captain_id']),day,amount)
        operation_counts[key]=operation_counts.get(key,0)+1

    unlinked_groups={}
    for payment in payments:
        amount=round(float(payment['amount'] or 0),2)
        day=str(payment['payment_day'] or '')
        if payment['revenue_id'] is not None:
            linked=any(int(op['captain_id'])==int(payment['captain_id'])
                and int(op['revenue_id'])==int(payment['revenue_id'])
                and abs(round(float(op['amount'] or 0),2)-amount)<0.005 for op in operations)
            if not linked and day:
                by_day[day]=round(by_day.get(day,0.0)+amount,2)
        else:
            key=(int(payment['captain_id']),day,amount)
            unlinked_groups.setdefault(key,[]).append(payment)
    for key,group in unlinked_groups.items():
        duplicate_count=min(len(group),operation_counts.get(key,0))
        for payment in group[duplicate_count:]:
            day=str(payment['payment_day'] or '')
            if day:
                amount=round(float(payment['amount'] or 0),2)
                by_day[day]=round(by_day.get(day,0.0)+amount,2)

    legacy=_kayak_legacy_paid_wage_expenses(date_from,date_to,path)
    for day,amount in legacy['by_day'].items():
        by_day[day]=round(by_day.get(day,0.0)+float(amount or 0),2)
    return {day:round(amount,2) for day,amount in by_day.items()}


def kayak_net_revenue_report(date_from, date_to, owner_share_percent=None, path=DB_PATH, operated_boats=None, operating_days=None):
    """Read-only kayak P&L using total revenue across all collection methods and reconciled paid wages."""
    if date_from > date_to: raise ValueError("تاريخ بداية الفترة يجب ألا يتجاوز تاريخ نهايتها.")
    if owner_share_percent is None:
        with get_connection(path) as settings_conn:
            saved=settings_conn.execute("SELECT setting_value FROM app_settings WHERE setting_key='kayak_owner_share_percent'").fetchone()
        if not saved or saved["setting_value"] in (None, ""):
            raise ValueError("لم يتم تحديد نسبة أصحاب المراكب. أدخل النسبة المعتمدة أولاً.")
        owner_share_percent=saved["setting_value"]
    pct=float(owner_share_percent)
    if pct<0 or pct>100: raise ValueError("نسبة أصحاب المراكب يجب أن تكون بين صفر و100.")
    with get_connection(path) as c:
        gross=float(c.execute("""SELECT COALESCE(SUM(r.total_amount),0) FROM revenues r
            JOIN activities a ON a.activity_id=r.activity_id
            WHERE UPPER(a.activity_name)='KAYAKING' AND COALESCE(r.is_cancelled,0)=0
              AND date(COALESCE(r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)""",(date_from,date_to)).fetchone()[0] or 0)
        refunds=float(c.execute("""SELECT COALESCE(SUM(f.amount),0) FROM refunds f
            JOIN revenues r ON r.revenue_id=f.source_id
            WHERE f.source_type='REVENUE' AND r.activity_id IN (
                SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING')
              AND date(f.refund_date) BETWEEN date(?) AND date(?)""",(date_from,date_to)).fetchone()[0] or 0)
        # Direct activity expenses are separate from wages. Wage-account records with no
        # activity_id are still picked up below as legacy kayak wage expenses.
        expense=float(c.execute("""SELECT COALESCE(SUM(e.amount),0) FROM expenses e
            JOIN activities a ON a.activity_id=e.activity_id
            WHERE COALESCE(e.is_cancelled,0)=0 AND date(e.expense_date) BETWEEN date(?) AND date(?) AND UPPER(a.activity_name)='KAYAKING'
              AND COALESCE(e.expense_account_code,'')<>'5101'""",(date_from,date_to)).fetchone()[0] or 0)
        unallocated_expenses=float(c.execute("""SELECT COALESCE(SUM(e.amount),0) FROM expenses e
            WHERE COALESCE(e.is_cancelled,0)=0 AND e.expense_date BETWEEN ? AND ? AND e.activity_id IS NULL
              AND COALESCE(e.expense_account_code,'') NOT IN ('5101','5102')""",(date_from,date_to)).fetchone()[0] or 0)
        # Use the same canonical paid-wage reconciliation as the captain payroll
        # report: operation rates are paid immediately, matching vouchers are only
        # evidence (never a second wage), unmatched historical KAYAK_DAILY cash
        # vouchers are included, and legacy 5101 expenses are included only when
        # no operation/payment already covers that date.
        wage_summary=captain_wage_period_summary(date_from,date_to,path)
        paid_kayak_wages=float(wage_summary["totals"]["kayak_paid"])
        legacy_wage_breakdown=_kayak_legacy_paid_wage_expenses(date_from,date_to,path)
        legacy_paid_wages=float(legacy_wage_breakdown["included_total"])
        operations=int(c.execute("""SELECT COUNT(*) FROM revenues r JOIN activities a ON a.activity_id=r.activity_id
            WHERE UPPER(a.activity_name)='KAYAKING' AND COALESCE(r.is_cancelled,0)=0 AND date(COALESCE(r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)""",(date_from,date_to)).fetchone()[0])
        boat_units=int(c.execute("""SELECT COALESCE(SUM(
                CASE WHEN COALESCE(p.kayak_count,0)>0 THEN p.kayak_count ELSE 0 END
                + COALESCE(p.external_boats_count,0)),0)
            FROM revenues r JOIN activities a ON a.activity_id=r.activity_id
            LEFT JOIN operation_permits p ON p.reservation_id=r.reservation_id
            WHERE UPPER(a.activity_name)='KAYAKING' AND COALESCE(r.is_cancelled,0)=0 AND date(COALESCE(r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)""",(date_from,date_to)).fetchone()[0] or 0)
        unallocated=int(c.execute("""SELECT COUNT(*) FROM revenues r JOIN activities a ON a.activity_id=r.activity_id
            LEFT JOIN operation_permits p ON p.reservation_id=r.reservation_id
            WHERE UPPER(a.activity_name)='KAYAKING' AND COALESCE(r.is_cancelled,0)=0 AND date(COALESCE(r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)
              AND COALESCE(p.kayak_count,0)<=0""",(date_from,date_to)).fetchone()[0] or 0)
    wage=round(paid_kayak_wages,2)
    net=round(gross-refunds-expense-wage,2)
    if operated_boats is not None:
        operated_boats=int(operated_boats)
        if operated_boats < 0 or operated_boats > 17:
            raise ValueError("عدد مراكب الشركة المشغلة يجب أن يكون من صفر إلى 17.")
    if operating_days is not None:
        operating_days=int(operating_days)
        if operating_days < 0:
            raise ValueError("عدد أيام التشغيل لا يمكن أن يكون سالبًا.")
    manual_allocation = operated_boats is not None and operating_days is not None
    allocation_boats = operated_boats if operated_boats is not None else boat_units
    allocation_days = operating_days if operating_days is not None else (1 if allocation_boats else 0)
    divisor = allocation_boats * allocation_days
    gross_per_boat=round(gross/divisor,2) if divisor else None
    net_per_boat=round(net/divisor,2) if divisor else None
    owner_share_per_boat=round(max(0,net_per_boat or 0)*pct/100,2) if divisor else None
    owners_total_due=round((owner_share_per_boat or 0)*divisor,2) if manual_allocation else round(max(0,net)*pct/100,2)
    allocation_note=(f"تم اعتماد {allocation_boats} مركبًا مشغلًا من أصل 17 و{allocation_days} يوم تشغيل وفق الإدخال؛ نصيب المركب عن يوم التشغيل = صافي الإيراد بعد الأجور والتكاليف ÷ (المراكب المشغلة × أيام التشغيل).")
    if not divisor:
        allocation_note="أدخل عدد المراكب المشغلة من أصل 17 وعدد أيام التشغيل لإتمام توزيع الحصة."
    return {"date_from":date_from,"date_to":date_to,"gross_revenue":round(gross,2),"refunds_amount":round(refunds,2),"operating_expenses":round(expense,2),
        "unallocated_expenses":round(unallocated_expenses,2),
        "captain_wages_separate":wage,"captain_wages_accrued":0.0,
        "captain_wages_paid":wage,"captain_wages_legacy_review_only":round(legacy_wage_breakdown["excluded_total"],2),
        "captain_wages_legacy_paid":round(legacy_paid_wages,2),"net_revenue":net,"owner_share_percent":pct,
        "owners_total_due":owners_total_due,"operations_count":operations,
        "kayak_units":boat_units,"boat_units_operated":allocation_boats,"operating_days":allocation_days,
        "unallocated_operations":unallocated,
        "gross_per_boat":gross_per_boat,"average_revenue_per_boat_operation":gross_per_boat,
        "net_per_boat":net_per_boat,"owner_share_per_boat":owner_share_per_boat,
        "captain_wages_excluded":False,"owner_allocation_note":allocation_note}


def rowing_net_revenue_report(date_from, date_to, path=DB_PATH):
    """Rowing P&L: direct/one-session income plus multi-session subscriptions less monthly paid wages.

    One-session plan sales are classified as session income (401); packages with
    more than one session are classified as subscriptions (404). Captain monthly
    wages are deducted once, on the actual cash payment date.
    """
    if date_from > date_to:
        raise ValueError("تاريخ بداية الفترة يجب ألا يتجاوز تاريخ نهايتها.")
    with get_connection(path) as c:
        activity = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='ROWING' LIMIT 1").fetchone()
        activity_id = int(activity["activity_id"]) if activity else -1
        direct_session_revenue = float(c.execute("""SELECT COALESCE(SUM(total_amount),0) FROM revenues
            WHERE activity_id=? AND COALESCE(is_cancelled,0)=0 AND date(COALESCE(operation_date,revenue_date)) BETWEEN date(?) AND date(?)""",
            (activity_id,date_from,date_to)).fetchone()[0] or 0)
        one_session_sales = float(c.execute("""SELECT COALESCE(SUM(ss.amount),0) FROM subscription_sales ss
            JOIN subscription_plans sp USING(plan_id) WHERE sp.sessions_count=1 AND COALESCE(ss.status,'ACTIVE')<>'CANCELLED'
              AND date(ss.sale_date) BETWEEN date(?) AND date(?)""",(date_from,date_to)).fetchone()[0] or 0)
        subscriptions = float(c.execute("""SELECT COALESCE(SUM(ss.amount),0) FROM subscription_sales ss
            JOIN subscription_plans sp USING(plan_id) WHERE sp.sessions_count>1 AND COALESCE(ss.status,'ACTIVE')<>'CANCELLED'
              AND date(ss.sale_date) BETWEEN date(?) AND date(?)""",(date_from,date_to)).fetchone()[0] or 0)
        direct_expenses = float(c.execute("""SELECT COALESCE(SUM(amount),0) FROM expenses
            WHERE activity_id=? AND COALESCE(is_cancelled,0)=0 AND date(expense_date) BETWEEN date(?) AND date(?)
              AND COALESCE(expense_account_code,'')<>'5102'""",
            (activity_id,date_from,date_to)).fetchone()[0] or 0)
        paid_wages = 0.0
        legacy_wages = 0.0
        sessions = int(c.execute("SELECT COUNT(*) FROM rowing_sessions WHERE status='COMPLETED' AND date(session_date) BETWEEN date(?) AND date(?)",
                                 (date_from,date_to)).fetchone()[0] or 0)
        direct_session_count = int(c.execute("""SELECT COUNT(*) FROM revenues WHERE activity_id=?
            AND date(COALESCE(operation_date,revenue_date)) BETWEEN date(?) AND date(?)""",
            (activity_id,date_from,date_to)).fetchone()[0] or 0)
        single_session_sales_count = int(c.execute("""SELECT COUNT(*) FROM subscription_sales ss
            JOIN subscription_plans sp USING(plan_id) WHERE sp.sessions_count=1 AND COALESCE(ss.status,'ACTIVE')<>'CANCELLED'
              AND date(ss.sale_date) BETWEEN date(?) AND date(?)""",(date_from,date_to)).fetchone()[0] or 0)
        subscriptions_count = int(c.execute("""SELECT COUNT(*) FROM subscription_sales ss
            JOIN subscription_plans sp USING(plan_id) WHERE sp.sessions_count>1 AND COALESCE(ss.status,'ACTIVE')<>'CANCELLED'
              AND date(ss.sale_date) BETWEEN date(?) AND date(?)""",(date_from,date_to)).fetchone()[0] or 0)
        unallocated_expenses = float(c.execute("""SELECT COALESCE(SUM(amount),0) FROM expenses
            WHERE activity_id IS NULL AND COALESCE(is_cancelled,0)=0 AND date(expense_date) BETWEEN date(?) AND date(?)
              AND COALESCE(expense_account_code,'') NOT IN ('5101','5102')""",(date_from,date_to)).fetchone()[0] or 0)
    # This report is date-based: recognize rowing wages only on the actual
    # cash payment date. captain_wage_period_summary is payroll-period based
    # (payroll_period may point to an earlier month), so it must not be used
    # here or a November payroll paid on Nov 7 would appear on Nov 3.
    with get_connection(path) as c:
        paid_wages=float(c.execute("""SELECT COALESCE(SUM(p.amount),0) FROM captain_payments p
            WHERE p.wage_type='ROWING_MONTHLY' AND date(p.payment_date) BETWEEN date(?) AND date(?)
              AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)""",
            (date_from,date_to)).fetchone()[0] or 0)
        legacy_wages=float(c.execute("""SELECT COALESCE(SUM(e.amount),0) FROM expenses e
            WHERE e.expense_account_code='5102' AND date(e.expense_date) BETWEEN date(?) AND date(?)
              AND NOT EXISTS(SELECT 1 FROM captain_payments p WHERE p.expense_id=e.expense_id)""",
            (date_from,date_to)).fetchone()[0] or 0)
    session_revenue=round(direct_session_revenue+one_session_sales,2)
    gross=round(session_revenue+subscriptions,2)
    wages=round(paid_wages+legacy_wages,2)
    total_expenses=round(direct_expenses+wages,2)
    return {"date_from":date_from,"date_to":date_to,"session_revenue":session_revenue,
            "direct_session_revenue":round(direct_session_revenue,2),"single_session_sales_revenue":round(one_session_sales,2),
            "activity_revenue":session_revenue,"subscription_revenue":round(subscriptions,2),
            "gross_revenue":gross,"net_after_monthly_wages":round(gross-wages,2),"operating_expenses":round(direct_expenses,2),
            "unallocated_expenses":round(unallocated_expenses,2),
            "captain_wages_accrued":0.0,"captain_wages_operational_rate":0.0,
            "captain_wages_paid":round(paid_wages,2),"captain_wages_legacy_paid":round(legacy_wages,2),
            "captain_wages_monthly_paid":wages,"captain_wages_manual_adjustment":0.0,
            "captain_wages_separate":wages,"total_expenses":total_expenses,
            "net_revenue":round(gross-total_expenses,2),"sessions_count":sessions,
            "direct_session_count":direct_session_count,"single_session_sales_count":single_session_sales_count,
            "subscriptions_count":subscriptions_count}


def daily_activity_net_report(activity_code, date_from, date_to, path=DB_PATH):
    """Daily activity P&L: gross revenue less direct costs and activity captain wages."""
    code=str(activity_code or "").strip().upper()
    supported={"KAYAKING","ROWING","ERGOMETER","LANCH","SUP","YOGA","BOAT_RENTAL","GYM_RENT","OTHER"}
    if code not in supported:
        raise ValueError("اختيار النشاط غير صحيح.")
    if date_from > date_to:
        raise ValueError("تاريخ بداية الفترة يجب ألا يتجاوز تاريخ نهايتها.")
    daily={}
    kayak_paid_by_day=(_kayak_paid_wages_by_day(date_from,date_to,path)
                       if code=="KAYAKING" else {})
    def bucket(day):
        return daily.setdefault(str(day), {"date":str(day),"revenue":0.0,"session_revenue":0.0,"subscription_revenue":0.0,
            "operating_expenses":0.0,"captain_wages":0.0,"net_revenue":0.0,"operations_count":0})
    with get_connection(path) as c:
        aliases={
            "KAYAKING":("KAYAKING",), "ROWING":("ROWING",),
            "ERGOMETER":("ERGOMETER",), "LANCH":("LANCH",),
            "SUP":("SUP",), "YOGA":("YOGA","ايرادات يوجا","إيرادات يوجا"),
            "BOAT_RENTAL":("إيجار مراكب للغير","BOAT_RENTAL"),
            "GYM_RENT":("إيجار الجيم","GYM_RENT"),
            "OTHER":("إيرادات أخرى","OTHER"),
        }
        names=aliases[code]
        placeholders=",".join("?" for _ in names)
        activity=c.execute(
            f"SELECT activity_id FROM activities WHERE UPPER(activity_name) IN ({placeholders}) OR activity_name IN ({placeholders}) ORDER BY activity_id LIMIT 1",
            tuple(x.upper() for x in names)+tuple(names)
        ).fetchone()
        aid=int(activity["activity_id"]) if activity else -1
        queries=[
            ("SELECT date(COALESCE(operation_date,revenue_date)) d, SUM(total_amount) v, COUNT(*) n FROM revenues WHERE activity_id=? AND COALESCE(is_cancelled,0)=0 AND date(COALESCE(operation_date,revenue_date)) BETWEEN date(?) AND date(?) GROUP BY date(COALESCE(operation_date,revenue_date))",(aid,date_from,date_to),"session_revenue" if code=="ROWING" else "revenue"),
            ("SELECT expense_date d, SUM(amount) v FROM expenses WHERE activity_id=? AND COALESCE(is_cancelled,0)=0 AND date(expense_date) BETWEEN date(?) AND date(?) AND COALESCE(expense_account_code,'') NOT IN ('5101','5102') GROUP BY expense_date",(aid,date_from,date_to),"operating_expenses"),
        ]
        if code=="ROWING":
            queries.extend([
                ("SELECT ss.sale_date d, SUM(ss.amount) v, COUNT(*) n FROM subscription_sales ss JOIN subscription_plans sp USING(plan_id) WHERE sp.sessions_count=1 AND date(ss.sale_date) BETWEEN date(?) AND date(?) GROUP BY ss.sale_date",(date_from,date_to),"session_revenue"),
                ("SELECT ss.sale_date d, SUM(ss.amount) v, COUNT(*) n FROM subscription_sales ss JOIN subscription_plans sp USING(plan_id) WHERE sp.sessions_count>1 AND date(ss.sale_date) BETWEEN date(?) AND date(?) GROUP BY ss.sale_date",(date_from,date_to),"subscription_revenue"),
                ("SELECT payment_date d, SUM(amount) v, COUNT(*) n FROM captain_payments p WHERE wage_type='ROWING_MONTHLY' AND date(payment_date) BETWEEN date(?) AND date(?) AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id) GROUP BY payment_date",(date_from,date_to),"captain_wages"),
                ("SELECT e.expense_date d, SUM(e.amount) v FROM expenses e WHERE e.expense_account_code='5102' AND date(e.expense_date) BETWEEN date(?) AND date(?) AND NOT EXISTS(SELECT 1 FROM captain_payments p WHERE p.expense_id=e.expense_id) GROUP BY e.expense_date",(date_from,date_to),"captain_wages"),
            ])
        for sql,args,kind in queries:
            for row in c.execute(sql,args).fetchall():
                item=bucket(row["d"])
                if kind=="revenue":
                    item["revenue"] += float(row["v"] or 0)
                elif kind=="session_revenue":
                    value=float(row["v"] or 0); item["session_revenue"]+=value; item["revenue"]+=value
                elif kind=="subscription_revenue":
                    value=float(row["v"] or 0); item["subscription_revenue"]+=value; item["revenue"]+=value
                elif kind=="operating_expenses":
                    item[kind] += float(row["v"] or 0)
                elif kind=="captain_wages":
                    item[kind] += float(row["v"] or 0)
                elif kind=="rowing_sessions":
                    item["captain_wages"] += float(row["v"] or 0)
                if "n" in row.keys():
                    item["operations_count"] += int(row["n"] or 0)
    # Use the same reconciled, paid-wage-by-day source as captain payroll and
    # the kayak owner settlement. This includes unmatched historical payouts,
    # but never adds an operation-matched cash voucher for a second time.
    for day,paid_wage in kayak_paid_by_day.items():
        bucket(day)["captain_wages"]+=float(paid_wage or 0)
    result=[]
    for day in sorted(daily):
        item=daily[day]
        item["net_revenue"]=round(item["revenue"]-item["operating_expenses"]-item["captain_wages"],2)
        for key in ("revenue","operating_expenses","captain_wages"):
            item[key]=round(item[key],2)
        result.append(item)
    return {"activity_code":code,"date_from":date_from,"date_to":date_to,"days":result,
            "totals":{key:round(sum(x[key] for x in result),2) for key in
                      ("revenue","session_revenue","subscription_revenue","operating_expenses","captain_wages","net_revenue")}}

def activity_registration_report(activity_code, date_from, date_to, path=DB_PATH, date_basis="operation"):
    """Chronological register of transactions actually entered in a month, with operation and entry dates."""
    code=str(activity_code or "").strip().upper()
    if code not in {"KAYAKING","ROWING"}:
        raise ValueError("اختيار النشاط غير صحيح.")
    if date_from > date_to:
        raise ValueError("تاريخ بداية الفترة يجب ألا يتجاوز تاريخ نهايتها.")
    basis=str(date_basis or "operation").strip().lower()
    if basis not in {"operation","registered"}:
        raise ValueError("أساس الفترة يجب أن يكون تاريخ العملية أو تاريخ التسجيل.")
    rows=[]
    def add(record_type, operation_date, registered_at, reference, description, person, amount):
        rows.append({"record_type":record_type,"operation_date":operation_date or "",
                     "registered_at":registered_at or "","reference":reference or "",
                     "description":description or "","person":person or "",
                     "amount":round(float(amount or 0),2)})
    with get_connection(path) as c:
        activity=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)=? LIMIT 1",(code,)).fetchone()
        activity_id=int(activity["activity_id"]) if activity else -1
        def entry_filter(alias, date_col):
            if basis == "registered":
                return f"date({alias}.created_at) BETWEEN date(?) AND date(?)"
            return f"date({alias}.{date_col}) BETWEEN date(?) AND date(?)"
        if code=="KAYAKING":
            for r in c.execute(f"""SELECT r.revenue_id,r.revenue_date,r.created_at,r.description,r.customer_name,r.total_amount
                FROM revenues r WHERE r.activity_id=? AND {entry_filter('r','revenue_date')}
                ORDER BY datetime(r.created_at) DESC,r.revenue_id DESC""",(activity_id,date_from,date_to)):
                add("إيراد كاياك",r["revenue_date"],r["created_at"],f"REV-{r['revenue_id']}",r["description"],r["customer_name"],r["total_amount"])
            for r in c.execute(f"""SELECT k.assignment_id,k.rate,k.operation_type,k.participants,k.group_number,k.assignment_role,
                    COALESCE(k.rate_date,r.operation_date,r.revenue_date) operation_date,
                    k.created_at AS assignment_created_at,r.created_at AS revenue_created_at,c.captain_name,
                    (SELECT MAX(p.payment_id) FROM captain_payments p
                      WHERE p.revenue_id=k.revenue_id AND p.captain_id=k.captain_id
                        AND p.wage_type='KAYAK_DAILY'
                        AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)) payment_id
                FROM kayak_operation_captains k JOIN revenues r ON r.revenue_id=k.revenue_id
                JOIN captains c ON c.captain_id=k.captain_id
                WHERE r.activity_id=? AND date(COALESCE(k.rate_date,r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)
                ORDER BY datetime(COALESCE(k.created_at,r.created_at)) DESC,k.assignment_id DESC""",(activity_id,date_from,date_to)):
                detail=f"{r['operation_type']} | أفراد {r['participants']} | مجموعة {r['group_number']}"
                payment_ref=f" | سند PAY-{r['payment_id']}" if r['payment_id'] else " | مدفوع فور التشغيل"
                add("صرف أجر كابتن كاياك فور التشغيل",r["operation_date"],r["assignment_created_at"] or r["revenue_created_at"],
                    f"KAYAK-WAGE-{r['assignment_id']}{payment_ref}",detail,r["captain_name"],r["rate"])
        else:
            for r in c.execute(f"""SELECT r.revenue_id,r.revenue_date,r.created_at,r.description,r.customer_name,r.total_amount
                FROM revenues r WHERE r.activity_id=? AND {entry_filter('r','revenue_date')}
                ORDER BY datetime(r.created_at) DESC,r.revenue_id DESC""",(activity_id,date_from,date_to)):
                add("إيراد تجديف",r["revenue_date"],r["created_at"],f"REV-{r['revenue_id']}",r["description"],r["customer_name"],r["total_amount"])
            for r in c.execute(f"""SELECT s.sale_id,s.sale_date,s.created_at,s.amount,s.customer_name,sp.plan_name
                FROM subscription_sales s LEFT JOIN subscription_plans sp ON sp.plan_id=s.plan_id
                WHERE {entry_filter('s','sale_date')}
                ORDER BY datetime(s.created_at) DESC,s.sale_id DESC""",(date_from,date_to)):
                add("بيع اشتراك تجديف",r["sale_date"],r["created_at"],f"SUB-{r['sale_id']}",r["plan_name"],r["customer_name"],r["amount"])
            for r in c.execute(f"""SELECT s.rowing_session_id,s.session_date,s.created_at,s.start_time,s.end_time,
                    s.participant_count,s.captain_rate,b.boat_name,c.captain_name
                FROM rowing_sessions s JOIN boats b ON b.boat_id=s.boat_id JOIN captains c ON c.captain_id=s.captain_id
                WHERE {entry_filter('s','session_date')}
                ORDER BY datetime(s.created_at) DESC,s.rowing_session_id DESC""",(date_from,date_to)):
                add("سيشن تجديف / استحقاق أجر",r["session_date"],r["created_at"],f"ROW-{r['rowing_session_id']}",
                    f"من {r['start_time']} إلى {r['end_time']} | عدد المتدربين {r['participant_count']} | المركب {r['boat_name']}",
                    r["captain_name"],r["captain_rate"])
            for r in c.execute(f"""SELECT p.payment_id,p.payment_date,p.created_at,p.amount,p.notes,c.captain_name
                FROM captain_payments p JOIN captains c ON c.captain_id=p.captain_id
                WHERE p.wage_type='ROWING_MONTHLY' AND {entry_filter('p','payment_date')} AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
                ORDER BY datetime(p.created_at) DESC,p.payment_id DESC""",(date_from,date_to)):
                add("صرف أجر كابتن تجديف",r["payment_date"],r["created_at"],f"PAY-{r['payment_id']}",r["notes"],r["captain_name"],r["amount"])
    rows.sort(key=lambda r:(str(r["registered_at"] or ""),str(r["reference"])),reverse=True)
    revenue_types={"إيراد كاياك","إيراد تجديف","بيع اشتراك تجديف"}
    wage_types={"سيشن تجديف / استحقاق أجر"}
    revenues=[r for r in rows if r["record_type"] in revenue_types]
    wages=[r for r in rows if r["record_type"] in wage_types]
    payouts=[r for r in rows if str(r["record_type"]).startswith("صرف أجر")]
    return {"activity_code":code,"date_from":date_from,"date_to":date_to,"date_basis":basis,"rows":rows,
            "record_count":len(rows),"revenue_total":round(sum(r["amount"] for r in revenues),2),
            "wage_accrual_total":0.0 if code=="KAYAKING" else round(sum(r["amount"] for r in wages),2),
            "wage_paid_total":round(sum(r["amount"] for r in payouts),2),
            "last_revenue":revenues[0] if revenues else None,
            "last_wage_accrual":None if code=="KAYAKING" else (wages[0] if wages else None),
            "last_wage_payment":payouts[0] if payouts else None}


def monthly_activity_registry(activity_code, date_from, date_to, path=DB_PATH, date_basis="recorded"):
    """Return separate operations, wage accruals and actual payments for kayak/rowing.

    The default month filter follows the timestamp when the record was entered.
    Set date_basis="operation" to filter by the business/operation date instead.
    """
    code=str(activity_code or "").strip().upper()
    if code not in {"KAYAKING", "ROWING"}:
        raise ValueError("النشاط يجب أن يكون KAYAKING أو ROWING.")
    if date_from > date_to:
        raise ValueError("تاريخ بداية الفترة يجب ألا يتجاوز تاريخ نهايتها.")
    if not date_basis: date_basis="recorded"
    basis=str(date_basis).strip().lower()
    if basis not in {"recorded", "operation"}:
        raise ValueError("أساس الفترة يجب أن يكون recorded أو operation.")
    def period(alias, operation_col):
        col=f"{alias}.created_at" if basis=="recorded" else f"{alias}.{operation_col}"
        return f"date({col}) BETWEEN date(?) AND date(?)"
    def stamped(row, operation_col):
        data=dict(row)
        data["operation_date"]=data.get(operation_col) or ""
        data["recorded_at"]=data.get("recorded_at") or data.get("created_at") or ""
        return data
    with get_connection(path) as c:
        activity=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)=? LIMIT 1",(code,)).fetchone()
        activity_id=int(activity["activity_id"]) if activity else -1
        operations=[]; sessions=[]; subscriptions=[]; accruals=[]; payments=[]
        if code=="KAYAKING":
            rows=c.execute(f"""SELECT r.revenue_id,r.revenue_date,r.created_at,r.created_at AS recorded_at,r.description,r.customer_name,
                    r.total_amount amount,COALESCE((SELECT SUM(k.rate) FROM kayak_operation_captains k
                        WHERE k.revenue_id=r.revenue_id),0) captain_wages_accrued
                FROM revenues r WHERE r.activity_id=? AND {period('r','revenue_date')}
                ORDER BY datetime(r.created_at) DESC,r.revenue_id DESC""",(activity_id,date_from,date_to)).fetchall()
            operations=[stamped(r,"revenue_date") for r in rows]
            accrual_period=("date(k.created_at) BETWEEN date(?) AND date(?)" if basis=="recorded"
                            else "date(r.revenue_date) BETWEEN date(?) AND date(?)")
            rows=c.execute(f"""SELECT k.assignment_id,k.revenue_id,k.captain_id,c.captain_name,k.rate,k.operation_type,
                    k.participants,k.group_number,k.assignment_role,k.created_at,k.created_at AS recorded_at,r.revenue_date
                FROM kayak_operation_captains k JOIN revenues r ON r.revenue_id=k.revenue_id
                JOIN captains c ON c.captain_id=k.captain_id
                WHERE r.activity_id=? AND {accrual_period}
                ORDER BY datetime(k.created_at) DESC,k.assignment_id DESC""",(activity_id,date_from,date_to)).fetchall()
            for r in rows:
                item=dict(r); item["operation_date"]=item.get("revenue_date") or ""; item["recorded_at"]=item.get("recorded_at") or item.get("created_at") or ""
                accruals.append(item)
            pay_filter=period("p","payment_date")
            rows=c.execute(f"""SELECT p.payment_id,p.payment_date,p.created_at,p.created_at AS recorded_at,p.captain_id,c.captain_name,
                    p.wage_type,p.amount,p.notes,p.revenue_id
                FROM captain_payments p JOIN captains c ON c.captain_id=p.captain_id
                WHERE p.wage_type='KAYAK_DAILY' AND {pay_filter}
                  AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
                  AND NOT EXISTS(
                    SELECT 1 FROM kayak_operation_captains k JOIN revenues r ON r.revenue_id=k.revenue_id
                    WHERE k.captain_id=p.captain_id
                      AND abs(round(COALESCE(k.rate,0),2)-round(COALESCE(p.amount,0),2)) < 0.005
                      AND ( (p.revenue_id IS NOT NULL AND k.revenue_id=p.revenue_id)
                         OR (p.revenue_id IS NULL AND date(COALESCE(k.rate_date,r.operation_date,r.revenue_date))=date(p.payment_date)) )
                  )
                ORDER BY datetime(p.created_at) DESC,p.payment_id DESC""",(date_from,date_to)).fetchall()
            payments=[stamped(r,"payment_date") for r in rows]
        else:
            rows=c.execute(f"""SELECT r.revenue_id,r.revenue_date,r.created_at,r.created_at AS recorded_at,r.description,r.customer_name,
                    r.total_amount amount,0 captain_wages_accrued
                FROM revenues r WHERE r.activity_id=? AND {period('r','revenue_date')}
                ORDER BY datetime(r.created_at) DESC,r.revenue_id DESC""",(activity_id,date_from,date_to)).fetchall()
            operations=[stamped(r,"revenue_date") for r in rows]
            rows=c.execute(f"""SELECT s.sale_id,s.sale_date,s.created_at,s.created_at AS recorded_at,s.plan_id,s.customer_name,s.amount,
                    sp.plan_name,sp.sessions_count
                FROM subscription_sales s LEFT JOIN subscription_plans sp ON sp.plan_id=s.plan_id
                WHERE {period('s','sale_date')}
                ORDER BY datetime(s.created_at) DESC,s.sale_id DESC""",(date_from,date_to)).fetchall()
            subscriptions=[stamped(r,"sale_date") for r in rows]
            rows=c.execute(f"""SELECT rs.rowing_session_id,rs.session_date,rs.created_at,rs.created_at AS recorded_at,rs.start_time,rs.end_time,
                    rs.duration_minutes,rs.participant_count,rs.captain_rate,rs.captain_id,c.captain_name,b.boat_name
                FROM rowing_sessions rs JOIN captains c ON c.captain_id=rs.captain_id
                JOIN boats b ON b.boat_id=rs.boat_id
                WHERE rs.status='COMPLETED' AND {period('rs','session_date')}
                ORDER BY datetime(rs.created_at) DESC,rs.rowing_session_id DESC""",(date_from,date_to)).fetchall()
            sessions=[stamped(r,"session_date") for r in rows]
            accruals=[{**r,"rate":float(r.get("captain_rate") or 0)} for r in sessions]
            rows=c.execute(f"""SELECT p.payment_id,p.payment_date,p.created_at,p.created_at AS recorded_at,p.captain_id,c.captain_name,
                    p.wage_type,p.amount,p.notes
                FROM captain_payments p JOIN captains c ON c.captain_id=p.captain_id
                WHERE p.wage_type='ROWING_MONTHLY' AND {period('p','payment_date')} AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
                ORDER BY datetime(p.created_at) DESC,p.payment_id DESC""",(date_from,date_to)).fetchall()
            payments=[stamped(r,"payment_date") for r in rows]
    all_operations=[]
    for r in operations: all_operations.append((str(r.get("recorded_at") or ""),1,r))
    for r in subscriptions: all_operations.append((str(r.get("recorded_at") or ""),2,r))
    for r in sessions: all_operations.append((str(r.get("recorded_at") or ""),3,r))
    all_operations.sort(key=lambda x:(x[0],x[1]),reverse=True)
    latest=all_operations[0][2] if all_operations else None
    revenue_operations=[(str(r.get("recorded_at") or ""),r) for r in operations+subscriptions]
    revenue_operations.sort(key=lambda x:x[0],reverse=True)
    latest_revenue=revenue_operations[0][1] if revenue_operations else None
    gross=sum(float(r.get("amount") or 0) for r in operations)+sum(float(r.get("amount") or 0) for r in subscriptions)
    accrued=sum(float(r.get("rate") or 0) for r in accruals)
    paid=sum(float(r.get("amount") or 0) for r in payments)
    return {"activity_code":code,"date_from":date_from,"date_to":date_to,"date_basis":basis,
        "operations":operations,"sessions":sessions,"subscriptions":subscriptions,"accruals": accruals,
        "payments": payments,"latest_operation":latest,"latest_revenue":latest_revenue,"revenue_total":round(gross,2),
        "accrual_total":round(accrued,2),"paid_total":round(paid,2)}

def add_captain_payment(data, user_id, path=DB_PATH):
    """Record cash-only daily kayak payout or one full month-end rowing settlement."""
    amount = round(float(data["amount"]), 2)
    if amount <= 0:
        raise ValueError("المبلغ يجب أن يكون أكبر من صفر.")
    wage_type = str(data["wage_type"] or "").strip()
    payment_account = str(data.get("payment_account_code", "101"))
    if payment_account != "101":
        raise ValueError("أجور الكباتن تُصرف نقدًا من الصندوق فقط؛ اختر حساب النقدية 101.")
    try:
        pay_date = date.fromisoformat(str(data["payment_date"]))
    except (TypeError, ValueError):
        raise ValueError("تاريخ الصرف غير صحيح؛ استخدم YYYY-MM-DD.")
    payment_date = pay_date.isoformat()

    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        _stage47_check_date(c, payment_date, "تاريخ صرف أجر الكابتن")
        captain = c.execute("SELECT captain_id,captain_name FROM captains WHERE captain_id=? AND is_active=1",
                            (int(data["captain_id"]),)).fetchone()
        if not captain:
            raise ValueError("الكابتن غير موجود أو غير نشط.")

        if wage_type == "ROWING_MONTHLY":
            next_month = date(pay_date.year + 1, 1, 1) if pay_date.month == 12 else date(pay_date.year, pay_date.month + 1, 1)
            month_end = date.fromordinal(next_month.toordinal() - 1)
            month_start = pay_date.replace(day=1).isoformat()
            month_end_text = month_end.isoformat()
            payroll_period = str(data.get("payroll_period") or pay_date.strftime("%Y-%m")).strip()
            try:
                period_start = date.fromisoformat(payroll_period + "-01")
            except ValueError:
                raise ValueError("شهر الأجر غير صحيح؛ أدخل الشهر بصيغة YYYY-MM مثل 2026-05.")
            if len(payroll_period) != 7 or period_start.strftime("%Y-%m") != payroll_period:
                raise ValueError("شهر الأجر غير صحيح؛ أدخل الشهر بصيغة YYYY-MM مثل 2026-05.")
            period_next = date(period_start.year + (1 if period_start.month == 12 else 0), 1 if period_start.month == 12 else period_start.month + 1, 1)
            payroll_start = period_start.isoformat()
            payroll_end = date.fromordinal(period_next.toordinal() - 1).isoformat()
            # Duplicate protection is keyed to the wage month, not the cash date.
            # Thus May wages paid in June do not block June wages paid later.
            related_ids=[int(captain["captain_id"])] + [int(r[0]) for r in c.execute("SELECT alias_captain_id FROM captain_aliases WHERE canonical_captain_id=?",(int(captain["captain_id"]),)).fetchall()]
            marks=','.join('?' for _ in related_ids)
            existing = int(c.execute(f"""SELECT COUNT(*) FROM captain_payments
                WHERE captain_id IN ({marks}) AND wage_type='ROWING_MONTHLY'
                  AND COALESCE(payroll_period,substr(payment_date,1,7))=?
                  AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=captain_payments.payment_id)""",
                (*related_ids, payroll_period)).fetchone()[0] or 0)
            if existing:
                raise ValueError("تم تسجيل تسوية أجر التجديف لهذا الكابتن في الشهر بالفعل؛ لا يسمح النظام بدفعة شهرية ثانية.")
            accrued = round(float(c.execute("""SELECT COALESCE(SUM(captain_rate),0) FROM rowing_sessions
                WHERE captain_id=? AND status='COMPLETED' AND session_date BETWEEN ? AND ?""",
                (captain["captain_id"], payroll_start, payroll_end)).fetchone()[0] or 0), 2)
            # The approved monthly amount may be entered manually when historical session rates are missing.
            accrued = round(float(c.execute(f"""SELECT COALESCE(SUM(captain_rate),0) FROM rowing_sessions
                WHERE captain_id IN ({marks}) AND status='COMPLETED' AND session_date BETWEEN ? AND ?""",
                (*related_ids, payroll_start, payroll_end)).fetchone()[0] or 0),2)
            # The monthly operational rate is the amount to be paid at month end.
            # It is a payroll tracking total, NOT a posted liability. When session
            # rates exist, require the cash payout to match that total exactly.
            # Manual entry remains available only for historical months whose
            # session-rate records are missing entirely.
            if accrued > 0 and abs(amount - accrued) > 0.009:
                raise ValueError(
                    f"مبلغ الصرف يجب أن يساوي إجمالي ريت جلسات الشهر المسجل ({accrued:.2f} جنيه). "
                    "راجع عدد الجلسات وقيم الريت قبل اعتماد الصرف."
                )
            # Record one actual cash expense and one journal entry at payment time.
            # No 205 payable/accrual journal is created for the operational rate.
            activity = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='ROWING' LIMIT 1").fetchone()
            expense_cur = c.execute("""INSERT INTO expenses
                (expense_date,activity_id,description,amount,cash_amount,bank_amount,vodafone_amount,other_bank_amount,expense_account_code,main_category_id,sub_category_id,created_by)
                VALUES(?,?,?,?,?,0,0,0,'5102',1,1,?)""",
                (payment_date, int(activity['activity_id']) if activity else None,
                 'صرف أجور كباتن التجديف الشهرية نقدًا - ' + captain['captain_name'],
                 amount, amount, user_id))
            expense_id = expense_cur.lastrowid
            cur = c.execute("""INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,expense_id,notes,created_by,payment_account_code,payroll_period)
                VALUES(?,?,?,?,?,?,?,?,?)""", (payment_date, captain["captain_id"], wage_type, amount,
                expense_id, data.get("notes", ""), user_id, "101", payroll_period))
            pid = cur.lastrowid
            # User-approved policy: every entered rowing wage is already paid in full.
            # Record one cash expense entry only; never accrue to account 205 and settle later.
            post_journal(c, payment_date, "ROWING_WAGE_SETTLEMENT", pid,
                "صرف أجر التجديف الشهري بالكامل نقدًا - " + captain["captain_name"],
                [("5102", amount, 0), ("101", 0, amount)], user_id)

        elif wage_type == "KAYAK_DAILY":
            # Ordinary kayak wages are created automatically with each operation.
            # This entry point is reserved for replacing a payout that was formally
            # cancelled; it must point to a same-day operation whose wage is currently
            # unpaid. It can never create a free-standing or late kayak wage.
            requested_revenue_id=data.get("revenue_id")
            outstanding=c.execute("""SELECT k.revenue_id,ROUND(k.rate,2) AS rate,
                    date(COALESCE(k.rate_date,r.operation_date,r.revenue_date)) AS operation_day
                FROM kayak_operation_captains k JOIN revenues r ON r.revenue_id=k.revenue_id
                WHERE k.captain_id=?
                  AND date(COALESCE(k.rate_date,r.operation_date,r.revenue_date))=date(?)
                  AND NOT EXISTS(SELECT 1 FROM captain_payments p
                      WHERE p.revenue_id=k.revenue_id AND p.captain_id=k.captain_id
                        AND p.wage_type='KAYAK_DAILY'
                        AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id))
                ORDER BY k.assignment_id""", (int(captain["captain_id"]), payment_date)).fetchall()
            if requested_revenue_id not in (None, ""):
                outstanding=[row for row in outstanding if int(row["revenue_id"])==int(requested_revenue_id)]
            if not outstanding:
                raise ValueError("لا يوجد ريت كاياك غير مدفوع لهذا الكابتن في تاريخ العملية المحدد؛ أجر الكاياك يُصرف تلقائيًا فور التشغيل ولا يجوز تسجيل صرف مستقل أو متأخر.")
            if len(outstanding)>1:
                raise ValueError("لدى الكابتن أكثر من عملية غير مدفوعة في هذا اليوم؛ حدد رقم عملية الإيراد لإعادة صرف ريت العملية الملغاة.")
            operation=outstanding[0]
            expected=round(float(operation["rate"] or 0),2)
            if abs(amount-expected)>0.009:
                raise ValueError(f"مبلغ إعادة الصرف يجب أن يساوي ريت العملية غير المدفوع ({expected:.2f} جنيه).")
            linked_revenue_id=int(operation["revenue_id"])
            cur=c.execute("""INSERT INTO captain_payments
                (payment_date,captain_id,wage_type,amount,notes,created_by,payment_account_code,revenue_id)
                VALUES(?,?,?,?,?,?,?,?)""", (payment_date,int(captain["captain_id"]),wage_type,
                amount,data.get("notes", "") or "إعادة صرف بعد إلغاء سند مرتبط بعملية كاياك",
                user_id,"101",linked_revenue_id))
            pid=cur.lastrowid
            post_journal(c,payment_date,"KAYAK_WAGE_SETTLEMENT",pid,
                "إعادة صرف ريت كابتن كاياك فور التشغيل بعد إلغاء السند السابق - "+captain["captain_name"],
                [("5101",amount,0),("101",0,amount)],user_id)
        else:
            raise ValueError("نوع الأجر غير معروف. اختر أجر كاياك يومي أو أجر تجديف شهري.")

        audit(c, user_id, "CREATE", "captain_payments", pid,
              f"wage_type={wage_type};amount={amount};payment_account=101;policy=cash_only")
        return pid


def active_customer_rowing_subscriptions(customer_id, session_date=None, path=DB_PATH):
    """Return valid, unexhausted subscriptions explicitly linked to one customer."""
    session_date = session_date or date.today().isoformat()
    with get_connection(path) as c:
        rows=c.execute("""SELECT ss.sale_id,ss.customer_id,ss.customer_name,ss.sale_date,ss.expiry_date,
                 ss.sessions_used,sp.plan_name,sp.sessions_count,
                 (sp.sessions_count-ss.sessions_used) AS sessions_remaining
          FROM subscription_sales ss JOIN subscription_plans sp USING(plan_id)
          WHERE ss.customer_id=? AND ss.status='ACTIVE'
            AND date(ss.sale_date)<=date(?)
            AND (ss.expiry_date IS NULL OR ss.expiry_date='' OR date(ss.expiry_date)>=date(?))
            AND ss.sessions_used<sp.sessions_count
          ORDER BY ss.sale_date DESC,ss.sale_id DESC""",(int(customer_id),session_date,session_date)).fetchall()
        return [dict(r) for r in rows]


def add_rowing_session(data,user_id,path=DB_PATH):
    """Record one coach/one boat session, separate attendance per customer, and consume selected subscriptions."""
    from datetime import datetime
    session_date=data["session_date"]
    start=data["start_time"]; end=data["end_time"]
    try:
        t1=datetime.strptime(start,"%H:%M"); t2=datetime.strptime(end,"%H:%M")
    except ValueError:
        raise ValueError("وقت البداية والنهاية يجب أن يكونا بصيغة ساعة:دقيقة مثل 16:00.")
    minutes=int((t2-t1).total_seconds()/60)
    if minutes<=0: raise ValueError("وقت النهاية يجب أن يكون بعد وقت البداية وفي اليوم نفسه.")
    raw_participants=data.get("participants",[])
    if isinstance(raw_participants,str): raw_participants=[x.strip() for x in raw_participants.splitlines() if x.strip()]
    participants=[]
    for item in raw_participants:
        if isinstance(item,dict):
            name=str(item.get("participant_name") or item.get("customer_name") or "").strip()
            customer_id=item.get("customer_id")
            sale_id=item.get("subscription_sale_id") or item.get("sale_id")
            if not name and customer_id: name=None
            status=str(item.get("attendance_status") or item.get("status") or "PRESENT").upper()
            if status not in {"PRESENT","ABSENT"}: raise ValueError("حالة الحضور غير صحيحة.")
            participants.append({"participant_name":name,"customer_id":int(customer_id) if customer_id else None,
                                 "subscription_sale_id":int(sale_id) if sale_id else None,
                                 "attendance_status":status,"notes":str(item.get("notes") or "").strip()})
        else:
            name=str(item).strip()
            if name: participants.append({"participant_name":name,"customer_id":None,"subscription_sale_id":None,"attendance_status":"PRESENT"})
    participants=[x for x in participants if x["participant_name"] or x["customer_id"]]
    count=len(participants)
    if count<1 or count>4: raise ValueError("عدد المتدربين يجب أن يكون من 1 إلى 4، بالإضافة إلى المدرب.")
    # Preserve the legacy reception hand-off: when a single reception customer is supplied separately,
    # link that profile to the first participant. New multi-customer UI supplies every customer_id explicitly.
    primary_customer_id=data.get("customer_id")
    if primary_customer_id and not any(x["customer_id"] for x in participants):
        participants[0]["customer_id"]=int(primary_customer_id)
    present_count=sum(1 for x in participants if x.get("attendance_status","PRESENT")=="PRESENT")
    if present_count<1: raise ValueError("يجب تسجيل متدرب حاضر واحد على الأقل لاحتساب ريت الحصة.")
    ids=[x["customer_id"] for x in participants if x["customer_id"]]
    if len(ids)!=len(set(ids)): raise ValueError("لا يمكن تسجيل العميل نفسه مرتين في السيشن الواحد.")
    try: datetime.strptime(session_date,"%Y-%m-%d")
    except (TypeError, ValueError): raise ValueError("تاريخ السيشن يجب أن يكون بصيغة YYYY-MM-DD.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        boat=c.execute("SELECT * FROM boats WHERE boat_id=? AND COALESCE(is_active,1)=1",(data["boat_id"],)).fetchone()
        if not boat: raise ValueError("المركب غير موجود أو غير نشط.")
        if present_count>int(boat["participant_capacity"]): raise ValueError(f"سعة المركب {boat['participant_capacity']} متدرب فقط.")
        captain=c.execute("SELECT * FROM captains WHERE captain_id=? AND is_active=1",(data["captain_id"],)).fetchone()
        if not captain: raise ValueError("يجب اختيار الكابتن المسؤول.")
        assistant_id=data.get("assistant_captain_id")
        assistant_id=int(assistant_id) if assistant_id not in (None, "") else None
        if assistant_id is not None:
            if assistant_id==int(data["captain_id"]): raise ValueError("الكابتن المرافق يجب أن يكون مختلفًا عن الكابتن المسؤول.")
            assistant=c.execute("SELECT captain_id FROM captains WHERE captain_id=? AND is_active=1",(assistant_id,)).fetchone()
            if not assistant: raise ValueError("الكابتن المرافق غير موجود أو غير نشط.")
        conflicts=c.execute("""SELECT rs.rowing_session_id,rs.start_time,rs.end_time,rs.boat_id,rs.captain_id,b.boat_name,cp.captain_name
            FROM rowing_sessions rs JOIN boats b USING(boat_id) JOIN captains cp USING(captain_id)
            WHERE rs.session_date=? AND rs.status='COMPLETED'
              AND (rs.boat_id=? OR rs.captain_id IN (?,COALESCE(?, -1)) OR rs.assistant_captain_id IN (?,COALESCE(?, -1)))
              AND rs.start_time < ? AND rs.end_time > ? LIMIT 1""",
            (session_date,data["boat_id"],data["captain_id"],assistant_id,data["captain_id"],assistant_id,end,start)).fetchone()
        if conflicts:
            resource="المركب" if conflicts["boat_id"]==data["boat_id"] else "الكابتن"
            raise ValueError(f"تعارض في موعد {resource}: يوجد سيشن رقم {conflicts['rowing_session_id']} من {conflicts['start_time']} إلى {conflicts['end_time']}.")
        # Validate each customer and subscription before writing any session records.
        validated=[]
        for item in participants:
            customer_id=item["customer_id"]
            if customer_id:
                customer=c.execute("SELECT customer_id,customer_name FROM customers WHERE customer_id=? AND COALESCE(is_active,1)=1",(customer_id,)).fetchone()
                if not customer: raise ValueError("أحد العملاء المختارين غير موجود أو غير نشط.")
                c.execute("INSERT OR IGNORE INTO customer_segments(customer_id,segment_code,assigned_by,source) VALUES(?, 'ROWING',?,'ROWING_SESSION')",
                          (int(customer_id),user_id))
                name=customer["customer_name"]
            else:
                # Legacy API compatibility only; new UI requires a registered customer profile.
                name=item["participant_name"]
            sale_id=item["subscription_sale_id"]
            if sale_id:
                if not customer_id: raise ValueError("يجب اختيار ملف العميل قبل ربط الاشتراك.")
                sale=c.execute("""SELECT ss.sale_id,ss.customer_id,ss.status,ss.sale_date,ss.expiry_date,ss.sessions_used,sp.sessions_count,sp.plan_name
                    FROM subscription_sales ss JOIN subscription_plans sp USING(plan_id) WHERE ss.sale_id=?""",(sale_id,)).fetchone()
                if not sale or sale["customer_id"]!=customer_id: raise ValueError("الاشتراك المختار لا يخص العميل المحدد.")
                if sale["status"]!="ACTIVE": raise ValueError("الاشتراك غير نشط.")
                if sale["sale_date"] and sale["sale_date"]>session_date: raise ValueError("لا يمكن استخدام اشتراك قبل تاريخ شرائه.")
                if sale["expiry_date"] and sale["expiry_date"]<session_date: raise ValueError("اشتراك العميل منتهي الصلاحية.")
                if int(sale["sessions_used"])>=int(sale["sessions_count"]): raise ValueError("تم استهلاك جميع جلسات الاشتراك المحدد.")
            status=str(item.get("attendance_status") or "PRESENT").upper()
            if status not in {"PRESENT","ABSENT"}: raise ValueError("حالة الحضور غير صحيحة.")
            validated.append((name,customer_id,sale_id,status,str(item.get("notes") or "").strip()))
        rate=90 if present_count<=2 else 100
        cur=c.execute("""INSERT INTO rowing_sessions(session_date,start_time,end_time,duration_minutes,boat_id,captain_id,assistant_captain_id,participant_count,captain_rate,status,notes,created_by)
          VALUES(?,?,?,?,?,?,?,?,?, 'COMPLETED',?,?)""",(session_date,start,end,minutes,data["boat_id"],data["captain_id"],assistant_id,present_count,rate,data.get("notes",""),user_id))
        sid=cur.lastrowid
        for name,customer_id,sale_id,status,participant_notes in validated:
            pcur=c.execute("INSERT INTO rowing_session_participants(rowing_session_id,customer_id,participant_name) VALUES(?,?,?)",(sid,customer_id,name))
            participant_id=pcur.lastrowid
            if customer_id:
                consumed=1 if sale_id and status=="PRESENT" else 0
                c.execute("""INSERT INTO rowing_session_attendance(participant_id,customer_id,subscription_sale_id,attendance_status,sessions_consumed)
                    VALUES(?,?,?,?,?)""",(participant_id,customer_id,sale_id,status,consumed))
                if participant_notes:
                    c.execute("UPDATE rowing_session_attendance SET notes=? WHERE participant_id=?",(participant_notes,participant_id))
            if sale_id and status=="PRESENT":
                c.execute("UPDATE subscription_sales SET sessions_used=sessions_used+1 WHERE sale_id=?",(sale_id,))
                c.execute("INSERT INTO subscription_attendance(sale_id,attendance_date,activity_name,notes,created_by) VALUES(?,?,?,?,?)",
                          (sale_id,session_date,"ROWING",f"حضور سيشن تجديف رقم {sid} للعميل {name}",user_id))
        # Session rate is retained as operational data for monthly calculation.
        # It is not posted as an unpaid liability: wages are recognized only
        # when the actual cash payment is entered in the single-step payment form.
        c.execute("UPDATE rowing_sessions SET wage_journal_id=NULL WHERE rowing_session_id=?",(sid,))
        audit(c,user_id,"CREATE","rowing_sessions",sid,f"participants={count};present={present_count};rate={rate};minutes={minutes};subscriptions_consumed={sum(1 for x in validated if x[2] and x[3]=='PRESENT')}")
        return sid

def rowing_monthly_payroll(month, path=DB_PATH):
    """Return monthly rowing operational rates and actual cash payments.

    Session rates are operational statistics only; they do not create a
    payable or an unpaid balance. Expense recognition occurs only on payment.
    """
    try:
        text=str(month).strip()
        first=date.fromisoformat(text + "-01") if len(text)==7 else date.fromisoformat(text)
    except (TypeError,ValueError):
        raise ValueError("الشهر يجب أن يكون بصيغة YYYY-MM.")
    first=first.replace(day=1)
    next_month=date(first.year+1,1,1) if first.month==12 else date(first.year,first.month+1,1)
    last=date.fromordinal(next_month.toordinal()-1)
    start_text,end_text=first.isoformat(),last.isoformat()
    with get_connection(path) as c:
        rows=c.execute("""SELECT cp.captain_id,cp.captain_name,
                COUNT(s.rowing_session_id) AS sessions_count,
                ROUND(COALESCE(SUM(s.captain_rate),0),2) AS accrued_amount,
                ROUND(COALESCE((SELECT SUM(p.amount) FROM captain_payments p
                    WHERE p.captain_id=cp.captain_id AND p.wage_type='ROWING_MONTHLY'
                      AND p.payment_date BETWEEN ? AND ?
                      AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)),0),2) AS paid_amount,
                (SELECT COUNT(*) FROM captain_payments p
                    WHERE p.captain_id=cp.captain_id AND p.wage_type='ROWING_MONTHLY'
                      AND p.payment_date BETWEEN ? AND ?
                      AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)) AS payment_count
            FROM captains cp LEFT JOIN rowing_sessions s ON s.captain_id=cp.captain_id
                AND s.status='COMPLETED' AND s.session_date BETWEEN ? AND ?
            WHERE cp.is_active=1 GROUP BY cp.captain_id,cp.captain_name
            ORDER BY cp.captain_name""",(start_text,end_text,start_text,end_text,start_text,end_text)).fetchall()
    with get_connection(path) as c:
        aliases={int(r['alias_captain_id']):(int(r['canonical_captain_id']),str(r['captain_name'])) for r in c.execute(
            "SELECT a.alias_captain_id,a.canonical_captain_id,cp.captain_name FROM captain_aliases a JOIN captains cp ON cp.captain_id=a.canonical_captain_id")}
    grouped={}
    for row in rows:
        item=dict(row); old_id=int(item['captain_id']); canonical_id,canonical_name=aliases.get(old_id,(old_id,item['captain_name']))
        target=grouped.setdefault(canonical_id,{'captain_id':canonical_id,'captain_name':canonical_name,'sessions_count':0,'accrued_amount':0.0,'paid_amount':0.0,'payment_count':0})
        target['sessions_count']+=int(item['sessions_count'] or 0)
        target['accrued_amount']+=float(item['accrued_amount'] or 0)
        target['paid_amount']+=float(item['paid_amount'] or 0)
        target['payment_count']+=int(item['payment_count'] or 0)
    result=[]
    for item in grouped.values():
        item['accrued_amount']=round(item['accrued_amount'],2); item['paid_amount']=round(item['paid_amount'],2)
        # This is an operational month-end payout tracker only, not an
        # accounting liability. Once the cash payment is entered it becomes 0.
        item['remaining_amount']=round(max(0.0,item['accrued_amount']-item['paid_amount']),2)
        item['payment_status']=('مدفوع بالكامل' if item['accrued_amount']>0 and item['remaining_amount']<=0.009
                                else ('لا يوجد ريت مسجل' if item['accrued_amount']<=0 else 'متبقي للصرف النقدي'))
        item['eligible']=False
        result.append(item)
    return sorted(result,key=lambda x:x['captain_name'])


def rowing_monthly_report(month_start, month_end, path=DB_PATH):
    """Monthly rowing operational activity and actual cash wage payments."""
    try:
        first=date.fromisoformat(str(month_start)); last=date.fromisoformat(str(month_end))
    except (TypeError,ValueError):
        raise ValueError("فترة تقرير أجور التجديف غير صحيحة؛ استخدم YYYY-MM-DD.")
    if first>last: raise ValueError("تاريخ بداية فترة التجديف أكبر من نهايتها.")
    segments=[]; cursor=first.replace(day=1)
    while cursor<=last:
        nxt=date(cursor.year+1,1,1) if cursor.month==12 else date(cursor.year,cursor.month+1,1)
        month_last=date.fromordinal(nxt.toordinal()-1)
        seg_start=cursor if last>=month_last else max(first,cursor)
        seg_end=month_last if last>=month_last else min(last,month_last)
        if seg_start<=seg_end: segments.append((seg_start.isoformat(),seg_end.isoformat()))
        cursor=nxt
    with get_connection(path) as c:
        captains=c.execute("""SELECT cp.captain_id,cp.captain_name FROM captains cp
            WHERE cp.is_active=1 AND cp.captain_id NOT IN (SELECT alias_captain_id FROM captain_aliases)
            ORDER BY cp.captain_name""").fetchall()
        result=[]
        for captain in captains:
            ids=[int(captain['captain_id'])]+[int(r[0]) for r in c.execute(
                "SELECT alias_captain_id FROM captain_aliases WHERE canonical_captain_id=?",(int(captain['captain_id']),)).fetchall()]
            marks=','.join('?' for _ in ids); sessions=participants=duration=0; accrued=paid=0.0
            for d1,d2 in segments:
                stats=c.execute(f"""SELECT COUNT(*) sessions,COALESCE(SUM(participant_count),0) participants,
                    COALESCE(SUM(duration_minutes),0) duration_minutes,COALESCE(SUM(captain_rate),0) accrued_amount
                    FROM rowing_sessions WHERE captain_id IN ({marks}) AND status='COMPLETED' AND session_date BETWEEN ? AND ?""",
                    (*ids,d1,d2)).fetchone()
                sessions+=int(stats['sessions'] or 0); participants+=int(stats['participants'] or 0)
                duration+=int(stats['duration_minutes'] or 0); accrued+=float(stats['accrued_amount'] or 0)
                paid+=float(c.execute(f"""SELECT COALESCE(SUM(amount),0) FROM captain_payments
                    WHERE captain_id IN ({marks}) AND wage_type='ROWING_MONTHLY'
                    AND COALESCE(payroll_period,substr(payment_date,1,7))=?
                    AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=captain_payments.payment_id)""",
                    (*ids,d1[:7])).fetchone()[0] or 0)
            if sessions or paid:
                result.append({'captain_id':int(captain['captain_id']),'captain_name':captain['captain_name'],
                    'sessions':sessions,'participants':participants,'duration_minutes':duration,
                    'accrued_amount':round(accrued,2),'paid_amount':round(paid,2),
                    # Tracking figure only; never posted to a payable account.
                    'remaining_amount':round(max(0.0, accrued-paid),2),
                    'payment_status':'مدفوع بالكامل' if paid+0.009>=accrued and accrued>0 else ('لا يوجد ريت مسجل' if accrued<=0 else 'متبقي للصرف النقدي')})
        return result

def captain_wage_period_summary(date_from, date_to, path=DB_PATH):
    """Per-canonical-captain paid wage summary with one-to-one exact voucher matching.

    Kayak operation rates are treated as paid immediately. Legacy cash vouchers are
    suppressed only when they can be paired to one operation for the same captain,
    date and amount (or the same revenue/captain/amount when revenue_id is present).
    Independent vouchers, including a different amount on the same day, remain paid.
    """
    if str(date_from)>str(date_to):
        raise ValueError("تاريخ بداية تقرير أجور الكباتن يجب ألا يتجاوز تاريخ نهايته.")
    kayak=[]
    with get_connection(path) as c:
        captains=c.execute("""SELECT cp.captain_id,cp.captain_name FROM captains cp
            WHERE cp.is_active=1 AND cp.captain_id NOT IN (SELECT alias_captain_id FROM captain_aliases)
            ORDER BY cp.captain_name""").fetchall()
        for captain in captains:
            canonical_id=int(captain['captain_id'])
            ids=[canonical_id]+[int(r[0]) for r in c.execute(
                "SELECT alias_captain_id FROM captain_aliases WHERE canonical_captain_id=?",(canonical_id,)).fetchall()]
            marks=','.join('?' for _ in ids)
            operations=c.execute(f"""SELECT k.assignment_id,k.captain_id,k.revenue_id,
                    ROUND(COALESCE(k.rate,0),2) AS amount,
                    date(COALESCE(k.rate_date,r.operation_date,r.revenue_date)) AS operation_day
                FROM kayak_operation_captains k JOIN revenues r ON r.revenue_id=k.revenue_id
                WHERE k.captain_id IN ({marks})
                  AND date(COALESCE(k.rate_date,r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)
                ORDER BY operation_day,k.assignment_id""",(*ids,date_from,date_to)).fetchall()
            payments=c.execute(f"""SELECT p.payment_id,p.captain_id,p.revenue_id,
                    ROUND(COALESCE(p.amount,0),2) AS amount,date(p.payment_date) AS payment_day
                FROM captain_payments p
                WHERE p.captain_id IN ({marks}) AND p.wage_type='KAYAK_DAILY'
                  AND date(p.payment_date) BETWEEN date(?) AND date(?)
                  AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
                ORDER BY date(p.payment_date),p.payment_id""",(*ids,date_from,date_to)).fetchall()

            # Explicitly linked vouchers are evidence for an operation and are never
            # added on top of its rate. Older vouchers without revenue_id are paired
            # one-to-one by exact captain + operation day + amount. A separate payment
            # on the same day with a different amount remains included.
            standalone_amount=0.0
            standalone_dates=[]
            standalone_payment_count=0
            unlinked_groups={}
            for payment in payments:
                amount=round(float(payment['amount'] or 0),2)
                if payment['revenue_id'] is not None:
                    linked=any(
                        int(operation['captain_id'])==int(payment['captain_id'])
                        and int(operation['revenue_id'])==int(payment['revenue_id'])
                        and abs(float(operation['amount'])-amount)<0.005
                        for operation in operations
                    )
                    if not linked:
                        standalone_amount+=amount
                        standalone_payment_count+=1
                        if payment['payment_day']:
                            standalone_dates.append(str(payment['payment_day']))
                else:
                    key=(int(payment['captain_id']),str(payment['payment_day']),amount)
                    unlinked_groups.setdefault(key,[]).append(payment)
            operation_counts={}
            for operation in operations:
                key=(int(operation['captain_id']),str(operation['operation_day']),round(float(operation['amount'] or 0),2))
                operation_counts[key]=operation_counts.get(key,0)+1
            for key,group in unlinked_groups.items():
                duplicate_count=min(len(group),operation_counts.get(key,0))
                for payment in group[duplicate_count:]:
                    standalone_amount+=float(payment['amount'] or 0)
                    standalone_payment_count+=1
                    if payment['payment_day']:
                        standalone_dates.append(str(payment['payment_day']))

            operation_count=len(operations)
            operation_paid=round(sum(float(row['amount'] or 0) for row in operations),2)
            standalone=round(standalone_amount,2)
            paid=round(operation_paid+standalone,2)
            if operation_count or standalone:
                last_pay=max(standalone_dates + ([str(date_to)] if operation_paid>0 else []),default=None)
                kayak.append({'captain_id':canonical_id,'captain_name':captain['captain_name'],
                    'activity':'الكاياك','operations':operation_count,'accrued_amount':operation_paid,
                    'paid_amount':paid,'remaining_amount':0.0,
                    'standalone_payments':standalone_payment_count,
                    'standalone_paid_amount':standalone,
                    'payment_status':'مدفوع فورًا مع التشغيل' if operation_count else 'صرف نقدي تاريخي مسجل',
                    'last_payment_date':last_pay})
    legacy_wage_breakdown=_kayak_legacy_paid_wage_expenses(date_from,date_to,path)
    if float(legacy_wage_breakdown["included_total"])>0:
        latest_legacy_day=max(legacy_wage_breakdown["by_day"],default=None)
        kayak.append({'captain_id':None,'captain_name':'مصروفات أجور كاياك تاريخية غير موزعة',
            'activity':'الكاياك','operations':0,'accrued_amount':0.0,
            'paid_amount':round(float(legacy_wage_breakdown["included_total"]),2),'remaining_amount':0.0,
            'payment_status':'مصروف نقدي تاريخي منفصل دون ريت في اليوم نفسه',
            'last_payment_date':latest_legacy_day})
    rowing=[]
    for row in rowing_monthly_report(date_from,date_to,path):
        item=dict(row); item['activity']='التجديف'; item['operations']=int(item.get('sessions',0) or 0)
        with get_connection(path) as c:
            ids=[int(item['captain_id'])]+[int(r[0]) for r in c.execute(
                "SELECT alias_captain_id FROM captain_aliases WHERE canonical_captain_id=?",(int(item['captain_id']),)).fetchall()]
            marks=','.join('?' for _ in ids)
            item['last_payment_date']=c.execute(f"""SELECT MAX(payment_date) FROM captain_payments
                WHERE captain_id IN ({marks}) AND wage_type='ROWING_MONTHLY' AND payment_date BETWEEN ? AND ?
                AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=captain_payments.payment_id)""",
                (*ids,date_from,date_to)).fetchone()[0]
        rowing.append(item)
    # Include independent historical rowing wage cash expenses (5102) unless linked to a voucher.
    with get_connection(path) as c:
        legacy_rowing=c.execute("""SELECT COALESCE(SUM(e.amount),0) total,COUNT(*) cnt,MAX(e.expense_date) last_day
            FROM expenses e WHERE e.expense_account_code='5102' AND date(e.expense_date) BETWEEN date(?) AND date(?)
              AND NOT EXISTS(SELECT 1 FROM captain_payments p WHERE p.expense_id=e.expense_id)""",
            (date_from,date_to)).fetchone()
    legacy_rowing_amount=round(float(legacy_rowing['total'] or 0),2)
    if legacy_rowing_amount>0:
        rowing.append({'captain_id':None,'captain_name':'مدفوعات أجور تجديف تاريخية غير موزعة',
            'activity':'التجديف','operations':0,'sessions':0,'accrued_amount':0.0,
            'paid_amount':legacy_rowing_amount,'remaining_amount':0.0,
            'payment_count':int(legacy_rowing['cnt'] or 0),'payment_status':'صرف نقدي تاريخي مستقل',
            'last_payment_date':legacy_rowing['last_day']})
    rows=kayak+rowing
    totals={'accrued_amount':round(sum(float(r['accrued_amount']) for r in rows),2),
        'paid_amount':round(sum(float(r['paid_amount']) for r in rows),2),
        'remaining_amount':round(sum(float(r['remaining_amount']) for r in rows),2),
        'kayak_accrued':round(sum(float(r['accrued_amount']) for r in kayak),2),
        'kayak_paid':round(sum(float(r['paid_amount']) for r in kayak),2),
        'kayak_legacy_paid':round(float(legacy_wage_breakdown['included_total']),2),
        'rowing_accrued':round(sum(float(r['accrued_amount']) for r in rowing),2),
        'rowing_paid':round(sum(float(r['paid_amount']) for r in rowing),2),
        'rowing_legacy_paid':legacy_rowing_amount}
    return {'rows':rows,'kayak':kayak,'rowing':rowing,'totals':totals}



def all_wages_period_report(date_from, date_to, path=DB_PATH):
    """Consolidated wage register by source: captains, staff payroll and other labor expenses.

    The source sections remain separate to prevent accidental double counting between
    cash captain payments, staff payroll payments, and manually recorded labor invoices.
    """
    if str(date_from)>str(date_to):
        raise ValueError("تاريخ بداية تقرير الأجور يجب ألا يتجاوز تاريخ نهايته.")
    captain_report=captain_wage_period_summary(date_from,date_to,path)
    # Advances paid to captains during the selected payroll period are pulled
    # automatically into the wage report; repayments reduce the outstanding advance.
    with get_connection(path) as c:
        known_captains={str(x.get("captain_name")) for x in captain_report["rows"]}
        advance_captains=c.execute("""SELECT DISTINCT a.beneficiary_name FROM staff_advances a
            WHERE a.beneficiary_type='كابتن' AND date(a.advance_date) BETWEEN date(?) AND date(?)""",
            (date_from,date_to)).fetchall()
        for advance_captain in advance_captains:
            name=str(advance_captain["beneficiary_name"])
            if name not in known_captains:
                captain_report["rows"].append({"captain_id":None,"captain_name":name,"activity":"كابتن",
                    "operations":0,"sessions":0,"participants":0,"accrued_amount":0.0,"paid_amount":0.0,
                    "remaining_amount":0.0,"payment_status":"سلفة مسجلة — لا يوجد أجر مسجل بالفترة"})
        for captain_row in captain_report["rows"]:
            advance=c.execute("""SELECT COALESCE(SUM(a.amount
                    - COALESCE((SELECT SUM(r.amount) FROM staff_advance_repayments r WHERE r.advance_id=a.advance_id AND date(r.repayment_date)<=date(?)),0)
                    - COALESCE((SELECT SUM(o.amount) FROM staff_advance_offsets o WHERE o.advance_id=a.advance_id),0)),0)
                FROM staff_advances a WHERE a.beneficiary_type='كابتن'
                  AND a.beneficiary_name=? AND date(a.advance_date) BETWEEN date(?) AND date(?)""",
                (date_to,captain_row["captain_name"],date_from,date_to)).fetchone()[0]
            advance_amount=round(max(0.0,float(advance or 0)),2)
            captain_row["advance_amount"]=advance_amount
            captain_row["net_remaining_after_advances"]=round(max(0.0,float(captain_row.get("remaining_amount",0) or 0)-advance_amount),2)
    staff_rows=[]
    with get_connection(path) as c:
        staff=c.execute("""SELECT l.line_id,l.payroll_id,s.full_name,s.staff_type,s.job_title,
            p.period_from,p.period_to,l.net_amount,
            COALESCE((SELECT SUM(x.amount) FROM staff_payroll_payments x
                WHERE x.line_id=l.line_id AND date(x.payment_date) BETWEEN date(?) AND date(?)),0) paid_in_period
            FROM staff_payroll_lines l JOIN staff_payroll_runs p USING(payroll_id)
            JOIN staff_members s USING(staff_id)
            WHERE p.status<>'ملغي' AND date(p.period_from)<=date(?) AND date(p.period_to)>=date(?)
            ORDER BY s.staff_type,s.full_name,p.period_from""",
            (date_from,date_to,date_to,date_from)).fetchall()
        for row in staff:
            item=dict(row); item['net_amount']=round(float(item['net_amount'] or 0),2)
            item['paid_in_period']=round(float(item['paid_in_period'] or 0),2)
            item['remaining_amount']=round(max(0,item['net_amount']-item['paid_in_period']),2)
            staff_rows.append(item)
        other=c.execute("""SELECT e.expense_id,e.expense_date,e.description,e.amount,e.expense_account_code,
            COALESCE(m.main_category_name,'غير مصنف') main_name,
            COALESCE(sc.sub_category_name,ec.category_name,'غير مصنف') sub_name
            FROM expenses e LEFT JOIN expense_categories ec ON ec.category_id=e.category_id
            LEFT JOIN expense_main_categories m ON m.main_category_id=COALESCE(e.main_category_id,ec.main_category_id)
            LEFT JOIN expense_subcategories sc ON sc.sub_category_id=COALESCE(e.sub_category_id,ec.sub_category_id)
            WHERE date(e.expense_date) BETWEEN date(?) AND date(?)
              AND COALESCE(e.expense_account_code,'') NOT IN ('5101','5102')
              AND (COALESCE(e.expense_account_code,'') IN ('5103','5104','5105','5106')
                OR lower(COALESCE(m.main_category_name,'')) LIKE '%أجور%'
                OR lower(COALESCE(m.main_category_name,'')) LIKE '%مرتبات%'
                OR lower(COALESCE(m.main_category_name,'')) LIKE '%عمالة%'
                OR lower(COALESCE(sc.sub_category_name,ec.category_name,'')) LIKE '%أجور%'
                OR lower(COALESCE(sc.sub_category_name,ec.category_name,'')) LIKE '%عمالة%'
                OR lower(COALESCE(sc.sub_category_name,ec.category_name,'')) LIKE '%نظافة%'
                OR lower(COALESCE(sc.sub_category_name,ec.category_name,'')) LIKE '%مصنعية%'
                OR lower(COALESCE(sc.sub_category_name,ec.category_name,'')) LIKE '%ورشة%')
            ORDER BY date(e.expense_date),e.expense_id""",(date_from,date_to)).fetchall()
        other_rows=[dict(r) for r in other]
    for row in other_rows: row['amount']=round(float(row.get('amount') or 0),2)
    captain_total=round(float(captain_report['totals']['paid_amount']),2)
    staff_due=round(sum(r['net_amount'] for r in staff_rows),2)
    staff_paid=round(sum(r['paid_in_period'] for r in staff_rows),2)
    other_total=round(sum(r['amount'] for r in other_rows),2)
    return {'date_from':date_from,'date_to':date_to,'captains':captain_report['rows'],
        'captain_totals':captain_report['totals'],'staff':staff_rows,'other_labor_expenses':other_rows,
        'totals':{'captain_paid':captain_total,'staff_due':staff_due,'staff_paid':staff_paid,
                  'staff_remaining':round(max(0,staff_due-staff_paid),2),'other_labor_expenses':other_total}}


def list_paid_kayak_captain_wages(date_from=None, date_to=None, path=DB_PATH):
    """Return actual, non-cancelled and posted same-day kayak captain cash payments.

    This is a payment register, not a liability-account reconciliation. Each row
    represents a captain_payments voucher backed by a posted settlement journal.
    """
    for value in (date_from, date_to):
        if value:
            date.fromisoformat(str(value))
    if date_from and date_to and str(date_from) > str(date_to):
        raise ValueError("تاريخ بداية سجل الصرف يجب ألا يتجاوز تاريخ نهايته.")
    where = ["p.wage_type='KAYAK_DAILY'", "p.amount>0",
             "NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)",
             "EXISTS(SELECT 1 FROM journal_entries je WHERE je.transaction_type='KAYAK_WAGE_SETTLEMENT' AND je.reference_id=p.payment_id AND je.is_posted=1)"]
    args=[]
    if date_from:
        where.append("date(p.payment_date)>=date(?)"); args.append(str(date_from))
    if date_to:
        where.append("date(p.payment_date)<=date(?)"); args.append(str(date_to))
    with get_connection(path) as c:
        rows=c.execute(f"""SELECT p.payment_id,p.payment_date,cp.captain_id,cp.captain_name,
                    ROUND(p.amount,2) amount,p.revenue_id,p.notes,p.payment_account_code,
                    (SELECT MIN(je.journal_id) FROM journal_entries je
                      WHERE je.transaction_type='KAYAK_WAGE_SETTLEMENT' AND je.reference_id=p.payment_id AND je.is_posted=1) journal_id,
                    COALESCE(r.operation_date,r.revenue_date) operation_date
             FROM captain_payments p JOIN captains cp ON cp.captain_id=p.captain_id
             LEFT JOIN revenues r ON r.revenue_id=p.revenue_id
             WHERE {' AND '.join(where)}
             ORDER BY date(p.payment_date),p.payment_id""",args).fetchall()
        result=[dict(r) for r in rows]
    return {"rows":result,"count":len(result),
            "total":round(sum(float(r.get("amount") or 0) for r in result),2),
            "date_from":date_from,"date_to":date_to}


def captain_wage_legacy_account_reconciliation(date_from=None, date_to=None, path=DB_PATH):
    """Read-only audit of legacy captain wage liability accounts 205/206.

    Reports journal lines and possible links to captain payments. It deliberately
    does not infer settlement from equal amounts and never changes any records.
    """
    if date_from:
        date.fromisoformat(str(date_from))
    if date_to:
        date.fromisoformat(str(date_to))
    if date_from and date_to and str(date_from) > str(date_to):
        raise ValueError("تاريخ بداية المطابقة يجب ألا يتجاوز تاريخ نهايتها.")
    where = ["jl.account_code IN ('205','206')", "je.is_posted=1"]
    args = []
    if date_from:
        where.append("date(je.journal_date)>=date(?)"); args.append(str(date_from))
    if date_to:
        where.append("date(je.journal_date)<=date(?)"); args.append(str(date_to))
    with get_connection(path) as c:
        lines = c.execute(f"""SELECT je.journal_id,je.journal_date,je.transaction_type,
                    je.reference_id,je.description,jl.account_code,a.account_name,
                    ROUND(jl.debit,2) debit,ROUND(jl.credit,2) credit,
                    p.payment_id,p.payment_date,p.amount payment_amount,p.wage_type,
                    p.captain_id,cp.captain_name,p.expense_id,
                    CASE WHEN cx.payment_id IS NOT NULL THEN 1 ELSE 0 END payment_cancelled
             FROM journal_lines jl JOIN journal_entries je USING(journal_id)
             LEFT JOIN accounts a ON a.account_code=jl.account_code
             LEFT JOIN captain_payments p ON p.payment_id=je.reference_id
                  AND je.transaction_type IN ('KAYAK_WAGE_SETTLEMENT','ROWING_WAGE_SETTLEMENT','CAPTAIN_WAGE')
             LEFT JOIN captains cp ON cp.captain_id=p.captain_id
             LEFT JOIN captain_payment_cancellations cx ON cx.payment_id=p.payment_id
             WHERE {' AND '.join(where)}
             ORDER BY je.journal_date,je.journal_id,jl.line_id""",args).fetchall()
        totals = c.execute(f"""SELECT jl.account_code,ROUND(SUM(jl.debit),2) debit,
                    ROUND(SUM(jl.credit),2) credit,
                    ROUND(SUM(jl.debit-jl.credit),2) net_debit
             FROM journal_lines jl JOIN journal_entries je USING(journal_id)
             WHERE {' AND '.join(where)} GROUP BY jl.account_code ORDER BY jl.account_code""",args).fetchall()
        return {
            "date_from": date_from, "date_to": date_to,
            "totals": [dict(r) for r in totals],
            "lines": [dict(r) for r in lines],
            "line_count": len(lines),
            "unmatched_line_count": sum(1 for r in lines if r["payment_id"] is None),
            "cancelled_payment_line_count": sum(1 for r in lines if r["payment_cancelled"]),
            "policy_note": "تقرير مراجعة فقط؛ لا تتم المطابقة بالمبلغ وحده ولا تُعكس أو تُحذف أي قيود تلقائيًا."
        }


def add_supplier(data,user_id,path=DB_PATH):
    """Create a supplier master record without changing existing supplier data."""
    name=str(data.get("supplier_name","")).strip()
    if not name:
        raise ValueError("اسم المورد مطلوب.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        exists=c.execute("SELECT supplier_id FROM suppliers WHERE LOWER(TRIM(supplier_name))=LOWER(TRIM(?))",(name,)).fetchone()
        if exists:
            raise ValueError("اسم المورد مسجل بالفعل.")
        cur=c.execute("INSERT INTO suppliers(supplier_name,phone,email,national_id,tax_number,address,notes,created_by) VALUES(?,?,?,?,?,?,?,?)",
            (name,data.get("phone"),data.get("email"),str(data.get("national_id") or "").strip() or None,data.get("tax_number"),data.get("address"),data.get("notes"),user_id))
        sid=cur.lastrowid
        audit(c,user_id,"CREATE","suppliers",sid,name)
        return sid


def list_suppliers(active_only=True,path=DB_PATH):
    with get_connection(path) as c:
        sql="SELECT * FROM suppliers"
        if active_only:
            sql += " WHERE is_active=1"
        sql += " ORDER BY supplier_name COLLATE NOCASE"
        return [dict(r) for r in c.execute(sql).fetchall()]


def add_institutional_service(data,user_id,path=DB_PATH):
    """Record a platform service and its receivable/commission journal."""
    platform=str(data.get("platform_code","")).upper().strip()
    if platform not in {"WAFFARHA","TALABAT","TRIBS"}:
        raise ValueError("جهة التحصيل غير صحيحة.")
    service_date=str(data.get("service_date","")).strip()
    try:
        if date.fromisoformat(service_date).isoformat()!=service_date: raise ValueError
    except Exception:
        raise ValueError("تاريخ الخدمة غير صحيح.")
    gross=round(float(data.get("gross_amount",0) or 0),2)
    discount=round(float(data.get("discount_amount",0) or 0),2)
    discounted_gross=round(gross-discount,2)
    # Waffarha's 10% commission is calculated after the customer discount.
    commission=round(discounted_gross*0.10,2) if platform=="WAFFARHA" else round(float(data.get("commission_amount",0) or 0),2)
    receivable=round(discounted_gross-commission,2)
    if gross<=0 or discount<0 or discount>=gross or commission<0 or commission>discounted_gross or receivable<=0:
        raise ValueError("قيمة الخدمة أو الخصم أو العمولة غير صحيحة؛ يجب أن يكون صافي المستحق أكبر من صفر.")
    maps={"TALABAT":("211","213","409"),"TRIBS":("212","214","410"),"WAFFARHA":("203","209","405")}
    receivable_code,deferred_code,revenue_code=maps[platform]
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        ref=data.get("external_reference")
        if ref and c.execute("SELECT 1 FROM institutional_services WHERE platform_code=? AND external_reference=?",(platform,ref)).fetchone():
            raise ValueError("الرقم المرجعي مسجل لهذه المنصة بالفعل.")
        cur=c.execute("INSERT INTO institutional_services(platform_code,service_date,external_reference,description,gross_amount,discount_amount,commission_amount,receivable_amount,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
            (platform,service_date,data.get("external_reference"),str(data.get("description","")).strip() or "خدمة منصة",gross,discount,commission,receivable,user_id))
        sid=cur.lastrowid
        lines=[(receivable_code,receivable,0)]
        if commission:
            # Platform commissions are operating expenses, not a reduction of gross revenue.
            lines.append(("6201",commission,0))
        if discount:
            lines.append(("412",discount,0))
        lines.append((deferred_code,0,gross))
        post_journal(c,service_date,"INSTITUTIONAL_SERVICE",sid,f"إثبات خدمة ومستحق منصة {platform}",lines,user_id)
        audit(c,user_id,"CREATE","institutional_services",sid,f"platform={platform};gross={gross};commission={commission}")
        return sid


def add_institutional_collection(data,user_id,path=DB_PATH):
    """Register a partial/full platform collection and recognize revenue proportionally."""
    amount=round(float(data.get("amount",0) or 0),2)
    if amount<=0:
        raise ValueError("مبلغ التحصيل يجب أن يكون أكبر من صفر.")
    collection_date=str(data.get("collection_date","")).strip()
    try:
        if date.fromisoformat(collection_date).isoformat()!=collection_date: raise ValueError
    except Exception:
        raise ValueError("تاريخ التحصيل غير صحيح.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        service=c.execute("SELECT * FROM institutional_services WHERE service_id=?",(data.get("service_id"),)).fetchone()
        if not service:
            raise ValueError("عملية المنصة غير موجودة.")
        collected=float(c.execute("SELECT COALESCE(SUM(amount),0) FROM institutional_collections WHERE service_id=?",(service["service_id"],)).fetchone()[0])
        remaining=round(float(service["receivable_amount"])-collected,2)
        if amount>remaining+0.009:
            raise ValueError(f"مبلغ التحصيل يتجاوز المستحق المتبقي {remaining:.2f}.")
        bank=str(data.get("bank_account_code", "102"))
        if not c.execute("SELECT 1 FROM accounts WHERE account_code=?",(bank,)).fetchone():
            raise ValueError("حساب البنك المحدد غير موجود.")
        cur=c.execute("INSERT INTO institutional_collections(service_id,collection_date,amount,bank_account_code,transfer_reference,notes,created_by) VALUES(?,?,?,?,?,?,?)",
            (service["service_id"],collection_date,amount,bank,data.get("transfer_reference"),data.get("notes"),user_id))
        cid=cur.lastrowid
        platform=service["platform_code"]
        receivable_code,deferred_code,revenue_code={"TALABAT":("211","213","409"),"TRIBS":("212","214","410"),"WAFFARHA":("203","209","405")}[platform]
        # Recognize the gross service revenue in proportion to the receivable collected.
        ratio=amount/float(service["receivable_amount"])
        gross_recognized=round(float(service["gross_amount"])*ratio,2)
        commission_recognized=round(float(service["commission_amount"])*ratio,2)
        lines=[(bank,amount,0),(deferred_code,gross_recognized,0),(receivable_code,0,amount),(revenue_code,0,gross_recognized)]
        post_journal(c,collection_date,"INSTITUTIONAL_COLLECTION",cid,f"تحصيل مستحق منصة {platform}",lines,user_id)
        audit(c,user_id,"CREATE","institutional_collections",cid,f"service={service['service_id']};amount={amount}")
        return cid


def add_waffarha_collection(data,user_id,path=DB_PATH):
    amount=round(float(data["amount"]),2)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        rev=c.execute("SELECT * FROM revenues WHERE revenue_id=?",(data["revenue_id"],)).fetchone()
        if not rev: raise ValueError("الإيراد غير موجود.")
        already=c.execute("SELECT COALESCE(SUM(amount),0) FROM waffarha_collections WHERE revenue_id=?",(data["revenue_id"],)).fetchone()[0]
        remaining=round((rev["waffarha_receivable_amount"] or rev["waffarha_amount"])-already,2)
        if amount<=0 or amount>remaining+0.009: raise ValueError(f"المبلغ يتجاوز مستحق وافرها المتبقي {remaining:.2f}.")
        bank=data.get("bank_account_code","102")
        cur=c.execute("INSERT INTO waffarha_collections(collection_date,revenue_id,amount,bank_account_code,created_by) VALUES(?,?,?,?,?)",
                      (data["collection_date"],data["revenue_id"],amount,bank,user_id))
        cid=cur.lastrowid
        # Clear the net receivable; recognize gross platform revenue proportionally to collections.
        net_total=float(rev["waffarha_receivable_amount"] or rev["waffarha_amount"])
        gross_total=float(rev["waffarha_amount"])
        gross_share=round(amount*gross_total/net_total,2) if net_total else amount
        post_journal(c,data["collection_date"],"WAFFARHA_COLLECTION",cid,"تحصيل صافي مستحق وفرها",
                     [(bank,amount,0),("203",0,amount)],user_id)
        post_journal(c,data["collection_date"],"WAFFARHA_RECOGNITION",cid,"إثبات إيراد وفرها الإجمالي عند التحصيل",
                     [("209",gross_share,0),("405",0,gross_share)],user_id)
        audit(c,user_id,"CREATE","waffarha_collections",cid)
        return cid

def add_staff_member(data,user_id,path=DB_PATH):
    name=str(data.get("full_name") or "").strip()
    job=str(data.get("job_title") or "").strip()
    if not name or not job: raise ValueError("اسم العامل والمسمى الوظيفي مطلوبان.")
    wage=float(data.get("agreed_wage") or 0)
    if wage<0: raise ValueError("الأجر المتفق عليه لا يمكن أن يكون سالباً.")
    with get_connection(path) as c:
        cur=c.execute("""INSERT INTO staff_members(full_name,staff_type,job_title,wage_type,agreed_wage,phone,national_id,start_date,notes,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?)""",(name,data["staff_type"],job,data["wage_type"],wage,
          str(data.get("phone") or "").strip(),str(data.get("national_id") or "").strip() or None,data.get("start_date"),str(data.get("notes") or "").strip(),user_id))
        audit(c,user_id,"CREATE","staff_members",cur.lastrowid)
        return int(cur.lastrowid)

def list_staff_members(path=DB_PATH,active_only=False):
    with get_connection(path) as c:
        sql="SELECT * FROM staff_members"+(" WHERE active=1" if active_only else "")+" ORDER BY full_name COLLATE NOCASE"
        return [dict(r) for r in c.execute(sql).fetchall()]


def update_staff_member(staff_id, data, user_id, path=DB_PATH):
    allowed={"full_name","staff_type","job_title","wage_type","agreed_wage","phone","national_id","start_date","active","notes"}
    changes={k:v for k,v in data.items() if k in allowed}
    if not changes: raise ValueError("لا توجد بيانات قابلة للتعديل.")
    if "full_name" in changes and not str(changes["full_name"]).strip(): raise ValueError("اسم العامل مطلوب.")
    if "agreed_wage" in changes and float(changes["agreed_wage"])<0: raise ValueError("الأجر لا يمكن أن يكون سالباً.")
    if "active" in changes: changes["active"]=int(bool(changes["active"]))
    with get_connection(path) as c:
        if not c.execute("SELECT 1 FROM staff_members WHERE staff_id=?",(staff_id,)).fetchone(): raise ValueError("العامل غير موجود.")
        cols=", ".join(f"{k}=?" for k in changes)
        c.execute(f"UPDATE staff_members SET {cols} WHERE staff_id=?",(*changes.values(),staff_id))
        audit(c,user_id,"UPDATE","staff_members",staff_id,str(sorted(changes)))
    return staff_id

def save_staff_attendance(data,user_id,path=DB_PATH):
    sid=int(data["staff_id"]); day=str(data["attendance_date"]); status=data["status"]
    date.fromisoformat(day)
    if status not in {"حاضر","غائب","إجازة","مأمورية"}: raise ValueError("حالة الحضور غير صحيحة.")
    overtime=float(data.get("overtime_hours") or 0)
    if overtime<0: raise ValueError("الساعات الإضافية لا يمكن أن تكون سالبة.")
    import re
    ci=(data.get("check_in") or "").strip() or None; co=(data.get("check_out") or "").strip() or None
    for label, value in (("الحضور",ci),("الانصراف",co)):
        if value and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError(f"وقت {label} يجب أن يكون بصيغة HH:MM من 00:00 إلى 23:59.")
    if ci and co and co<ci: raise ValueError("وقت الانصراف يسبق وقت الحضور.")
    with get_connection(path) as c:
        if not c.execute("SELECT 1 FROM staff_members WHERE staff_id=?",(sid,)).fetchone(): raise ValueError("العامل غير موجود.")
        c.execute("""INSERT INTO staff_attendance(staff_id,attendance_date,status,check_in,check_out,overtime_hours,notes,created_by)
        VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(staff_id,attendance_date) DO UPDATE SET status=excluded.status,check_in=excluded.check_in,
        check_out=excluded.check_out,overtime_hours=excluded.overtime_hours,notes=excluded.notes""",
        (sid,day,status,ci,co,overtime,data.get("notes"),user_id))
        row=c.execute("SELECT attendance_id FROM staff_attendance WHERE staff_id=? AND attendance_date=?",(sid,day)).fetchone()
        audit(c,user_id,"UPSERT","staff_attendance",row[0],f"{day}:{status}")
        return int(row[0])

def list_staff_attendance(date_from,date_to,staff_id=None,path=DB_PATH):
    with get_connection(path) as c:
        sql="""SELECT a.*,s.full_name,s.staff_type,s.wage_type FROM staff_attendance a JOIN staff_members s USING(staff_id)
        WHERE a.attendance_date BETWEEN ? AND ?"""; args=[date_from,date_to]
        if staff_id is not None: sql+=" AND a.staff_id=?"; args.append(int(staff_id))
        sql+=" ORDER BY a.attendance_date,s.full_name"
        return [dict(r) for r in c.execute(sql,args).fetchall()]

def create_staff_payroll(data,user_id,path=DB_PATH):
    start=str(data["period_from"]); end=str(data["period_to"]); pdate=str(data.get("payroll_date") or end)
    date.fromisoformat(start); date.fromisoformat(end); date.fromisoformat(pdate)
    if end<start: raise ValueError("نهاية الفترة تسبق بدايتها.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM staff_payroll_runs WHERE period_from=? AND period_to=? AND status<>'ملغي'",(start,end)).fetchone():
            raise ValueError("يوجد مسير مسجل لهذه الفترة بالفعل.")
        # An approved final settlement closes service on its settlement date.
        # If the exit date falls inside this payroll period, include service only
        # through the preceding day instead of dropping the whole period.
        staff=c.execute("""SELECT m.*,
            (SELECT MIN(fs.settlement_date) FROM staff_final_settlements fs
             WHERE fs.staff_id=m.staff_id AND fs.approval_status='معتمدة'
               AND fs.status<>'ملغي') AS approved_exit_date
            FROM staff_members m
            WHERE m.active=1
              AND NOT EXISTS (
                SELECT 1 FROM staff_final_settlements fs
                WHERE fs.staff_id=m.staff_id AND fs.approval_status='معتمدة'
                  AND fs.settlement_date<=? AND fs.status<>'ملغي'
              ) ORDER BY m.staff_id""",(start,)).fetchall()
        if not staff: raise ValueError("لا يوجد عاملون نشطون مؤهلون للمسير؛ راجع حالات المخالصات المعتمدة.")
        cur=c.execute("INSERT INTO staff_payroll_runs(period_from,period_to,payroll_date,notes,created_by) VALUES(?,?,?,?,?)",
                      (start,end,pdate,data.get("notes"),user_id)); pid=cur.lastrowid
        total=0.0
        for person in staff:
            period_start=date.fromisoformat(start)
            period_end=date.fromisoformat(end)
            effective_end=period_end
            if person["approved_exit_date"]:
                effective_end=min(effective_end,date.fromisoformat(person["approved_exit_date"])-timedelta(days=1))
            if effective_end<period_start:
                continue
            if person["wage_type"]=="شهري":
                # Prorate monthly salary by actual calendar days covered, respecting
                # both the employee start date and approved service end date.
                effective_start=max(period_start,date.fromisoformat(person["start_date"])) if person["start_date"] else period_start
                base=0.0
                cursor=effective_start
                while cursor<=effective_end:
                    month_last=date(cursor.year,cursor.month,calendar.monthrange(cursor.year,cursor.month)[1])
                    segment_end=min(effective_end,month_last)
                    days=(segment_end-cursor).days+1
                    base+=float(person["agreed_wage"])*days/month_last.day
                    cursor=segment_end+timedelta(days=1)
                base=round(base,2)
            elif person["wage_type"]=="يومي":
                days=c.execute("SELECT COUNT(*) FROM staff_attendance WHERE staff_id=? AND attendance_date BETWEEN ? AND ? AND status IN ('حاضر','مأمورية')",(person["staff_id"],period_start.isoformat(),effective_end.isoformat())).fetchone()[0]
                base=float(person["agreed_wage"])*days
            else:
                # Task-based wages must be entered/approved explicitly; do not invent a quantity.
                base=float((data.get("task_amounts") or {}).get(str(person["staff_id"]),0))
            additions=float((data.get("additions") or {}).get(str(person["staff_id"]),0)); deductions=float((data.get("deductions") or {}).get(str(person["staff_id"]),0))
            if min(base,additions,deductions)<0 or deductions>base+additions: raise ValueError(f"راجع مستحقات أو خصومات {person['full_name']}.")
            net=round(base+additions-deductions,2); total+=net
            c.execute("INSERT INTO staff_payroll_lines(payroll_id,staff_id,wage_type,base_amount,additions,deductions,net_amount) VALUES(?,?,?,?,?,?,?)",
                      (pid,person["staff_id"],person["wage_type"],base,additions,deductions,net))
        if total>0:
            # Employee payroll is accrued separately from actual payment.
            # Dedicated payroll expense accounts avoid collision with legacy 5103 transport coding.
            c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type) VALUES('5105','رواتب الموظفين والإداريين','EXPENSE')")
            c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type) VALUES('5106','أجور العمال والفنيين والعمالة اليومية','EXPENSE')")
            # Keep one balanced accrual journal with split expense accounts.
            lines=[]
            emp=sum(float(x["net_amount"]) for x in c.execute("SELECT l.net_amount FROM staff_payroll_lines l JOIN staff_members s USING(staff_id) WHERE payroll_id=? AND s.staff_type='موظف'",(pid,)))
            other=round(total-emp,2)
            if emp>0: lines.append(("5105",emp,0))
            if other>0: lines.append(("5106",other,0))
            lines.append(("208",0,total))
            jid=post_journal(c,pdate,"STAFF_PAYROLL_ACCRUAL",pid,f"استحقاق أجور العاملين عن {start} إلى {end}",lines,user_id)
            c.execute("UPDATE staff_payroll_runs SET accrual_journal_id=? WHERE payroll_id=?",(jid,pid))
        audit(c,user_id,"CREATE","staff_payroll_runs",pid,f"total={total:.2f}")
        return pid

def list_staff_payroll(date_from=None,date_to=None,path=DB_PATH):
    with get_connection(path) as c:
        sql="""SELECT p.*,COUNT(l.line_id) staff_count,COALESCE(SUM(l.net_amount),0) total_due,
        COALESCE(SUM(l.paid_amount),0) total_paid FROM staff_payroll_runs p LEFT JOIN staff_payroll_lines l USING(payroll_id) WHERE 1=1"""; args=[]
        if date_from: sql+=" AND p.period_from>=?"; args.append(date_from)
        if date_to: sql+=" AND p.period_to<=?"; args.append(date_to)
        sql+=" GROUP BY p.payroll_id ORDER BY p.period_from DESC,p.payroll_id DESC"
        return [dict(r) for r in c.execute(sql,args).fetchall()]

def get_staff_payroll_lines(payroll_id,path=DB_PATH):
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("""SELECT l.*,s.full_name,s.job_title,s.staff_type FROM staff_payroll_lines l
        JOIN staff_members s USING(staff_id) WHERE l.payroll_id=? ORDER BY s.full_name""",(payroll_id,)).fetchall()]

def pay_staff_payroll_line(data,user_id,path=DB_PATH):
    lid=int(data["line_id"]); amount=round(float(data["amount"]),2); day=str(data["payment_date"]); account=str(data.get("payment_account_code") or "101")
    date.fromisoformat(day)
    if amount<=0: raise ValueError("مبلغ الصرف يجب أن يكون أكبر من صفر.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        line=c.execute("SELECT l.*,p.status,p.payroll_date,p.payroll_id,s.full_name FROM staff_payroll_lines l JOIN staff_payroll_runs p USING(payroll_id) JOIN staff_members s USING(staff_id) WHERE line_id=?",(lid,)).fetchone()
        if not line or line["status"]=="ملغي": raise ValueError("بند المسير غير متاح للصرف.")
        remaining=round(float(line["net_amount"])-float(line["paid_amount"]),2)
        if amount>remaining+0.009: raise ValueError(f"المبلغ يتجاوز المتبقي {remaining:,.2f} جنيه.")
        if not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND account_type='ASSET' AND is_active=1",(account,)).fetchone(): raise ValueError("حساب الصرف غير صالح.")
        receipt=f"WAGE-{line['payroll_id']}-{lid}-{c.execute('SELECT COUNT(*) FROM staff_payroll_payments WHERE line_id=?',(lid,)).fetchone()[0]+1}"
        # Post a balanced journal first, then bind the immutable payment row to it.
        jid=post_journal(c,day,"STAFF_PAYROLL_PAYMENT",lid,f"صرف أجر {line['full_name']} - إيصال {receipt}",[("208",amount,0),(account,0,amount)],user_id)
        cur=c.execute("INSERT INTO staff_payroll_payments(line_id,payment_date,amount,payment_account_code,journal_id,receipt_no,created_by) VALUES(?,?,?,?,?,?,?)",(lid,day,amount,account,jid,receipt,user_id))
        payment_id=cur.lastrowid
        c.execute("UPDATE journal_entries SET reference_id=? WHERE journal_id=?",(payment_id,jid))
        c.execute("UPDATE staff_payroll_lines SET paid_amount=ROUND(paid_amount+?,2) WHERE line_id=?",(amount,lid))
        totals=c.execute("SELECT SUM(net_amount),SUM(paid_amount) FROM staff_payroll_lines WHERE payroll_id=?",(line["payroll_id"],)).fetchone()
        if round(float(totals[0] or 0)-float(totals[1] or 0),2)<=0.009: c.execute("UPDATE staff_payroll_runs SET status='مكتمل' WHERE payroll_id=?",(line["payroll_id"],))
        audit(c,user_id,"CREATE","staff_payroll_payments",payment_id,receipt)
        return {"payment_id":payment_id,"receipt_no":receipt,"journal_id":jid,"amount":amount,"staff_name":line["full_name"]}

def list_staff_payroll_payments(payroll_id,path=DB_PATH):
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("""SELECT x.*,s.full_name,l.payroll_id FROM staff_payroll_payments x
        JOIN staff_payroll_lines l USING(line_id) JOIN staff_members s USING(staff_id) WHERE l.payroll_id=? ORDER BY x.payment_date,x.payment_id""",(payroll_id,)).fetchall()]

def get_staff_payroll_statement(staff_id, date_from=None, date_to=None, path=DB_PATH):
    """Return an employee's payroll entitlements and actual disbursements without inventing cash entries."""
    sid=int(staff_id)
    with get_connection(path) as c:
        staff=c.execute("SELECT staff_id,full_name,staff_type,job_title,wage_type,active FROM staff_members WHERE staff_id=?",(sid,)).fetchone()
        if not staff: raise ValueError("العامل غير موجود.")
        sql="""SELECT p.payroll_id,p.period_from,p.period_to,p.payroll_date,p.status,
          l.line_id,l.base_amount,l.additions,l.deductions,l.net_amount,l.paid_amount,
          ROUND(l.net_amount-l.paid_amount,2) remaining,l.wage_type
          FROM staff_payroll_lines l JOIN staff_payroll_runs p USING(payroll_id)
          WHERE l.staff_id=? AND p.status<>'ملغي'"""
        args=[sid]
        if date_from:
            date.fromisoformat(date_from); sql+=" AND p.period_to>=?"; args.append(date_from)
        if date_to:
            date.fromisoformat(date_to); sql+=" AND p.period_from<=?"; args.append(date_to)
        sql+=" ORDER BY p.period_from,p.payroll_id"
        rows=[dict(r) for r in c.execute(sql,args).fetchall()]
        payment_rows=[]
        for row in rows:
            payment_rows.extend(dict(x) for x in c.execute("""SELECT payment_id,payment_date,amount,payment_account_code,journal_id,receipt_no
                FROM staff_payroll_payments WHERE line_id=? ORDER BY payment_date,payment_id""",(row['line_id'],)).fetchall())
        return {"staff":dict(staff),"payroll_lines":rows,"payments":payment_rows,
          "totals":{"gross":round(sum(x['base_amount']+x['additions'] for x in rows),2),
                    "deductions":round(sum(x['deductions'] for x in rows),2),
                    "net":round(sum(x['net_amount'] for x in rows),2),
                    "paid":round(sum(x['paid_amount'] for x in rows),2),
                    "remaining":round(sum(x['remaining'] for x in rows),2)}}

def add_staff_advance(data,user_id,path=DB_PATH):
    amount=round(float(data["amount"]),2)
    if amount<=0: raise ValueError("قيمة السلفة يجب أن تكون أكبر من صفر.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        staff_id=data.get("staff_id")
        if staff_id is not None and not c.execute("SELECT 1 FROM staff_members WHERE staff_id=?",(int(staff_id),)).fetchone():
            raise ValueError("العامل المحدد غير موجود.")
        cur=c.execute("INSERT INTO staff_advances(advance_date,beneficiary_type,beneficiary_name,amount,payment_account_code,notes,created_by,staff_id) VALUES(?,?,?,?,?,?,?,?)",
            (data["advance_date"],data["beneficiary_type"],data["beneficiary_name"],amount,data["payment_account_code"],data.get("notes"),user_id,staff_id))
        aid=cur.lastrowid
        post_journal(c,data["advance_date"],"STAFF_ADVANCE",aid,"صرف سلفة - "+data["beneficiary_name"],[("220",amount,0),(data["payment_account_code"],0,amount)],user_id)
        audit(c,user_id,"CREATE","staff_advances",aid)
        return aid

def add_staff_advance_repayment(data,user_id,path=DB_PATH):
    amount=round(float(data["amount"]),2)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT a.*,COALESCE((SELECT SUM(amount) FROM staff_advance_repayments r WHERE r.advance_id=a.advance_id),0) repaid FROM staff_advances a WHERE advance_id=?",(data["advance_id"],)).fetchone()
        if not row: raise ValueError("السلفة غير موجودة.")
        remaining=round(row["amount"]-row["repaid"],2)
        if amount<=0 or amount>remaining+0.009: raise ValueError(f"قيمة الاسترداد تتجاوز المتبقي {remaining:.2f}.")
        cur=c.execute("INSERT INTO staff_advance_repayments(advance_id,repayment_date,amount,receipt_account_code,notes,created_by) VALUES(?,?,?,?,?,?)",
            (data["advance_id"],data["repayment_date"],amount,data["receipt_account_code"],data.get("notes"),user_id))
        post_journal(c,data["repayment_date"],"STAFF_ADVANCE_REPAYMENT",cur.lastrowid,"استرداد سلفة - "+row["beneficiary_name"],[(data["receipt_account_code"],amount,0),("220",0,amount)],user_id)
        audit(c,user_id,"CREATE","staff_advance_repayments",cur.lastrowid)
        return cur.lastrowid

def add_gratuity(data,user_id,path=DB_PATH):
    amount=round(float(data["amount"]),2)
    if amount<=0: raise ValueError("قيمة الإكرامية يجب أن تكون أكبر من صفر.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM accounts WHERE account_code='6210'").fetchone():
            c.execute("INSERT INTO accounts(account_code,account_name,account_type,system_managed) VALUES('6210','إكراميات نظير خدمات','EXPENSE',1)")
        cur=c.execute("INSERT INTO gratuities(gratuity_date,beneficiary_type,beneficiary_name,service_description,customer_name,amount,payment_account_code,notes,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
            (data["gratuity_date"],data["beneficiary_type"],data["beneficiary_name"],data["service_description"],data.get("customer_name"),amount,data["payment_account_code"],data.get("notes"),user_id))
        post_journal(c,data["gratuity_date"],"GRATUITY",cur.lastrowid,"إكرامية نظير خدمة - "+data["beneficiary_name"],[("6210",amount,0),(data["payment_account_code"],0,amount)],user_id)
        audit(c,user_id,"CREATE","gratuities",cur.lastrowid)
        return cur.lastrowid

def add_customer_commission(data,user_id,path=DB_PATH):
    collected=round(float(data["collected_amount"]),2); rate=round(float(data["commission_rate"]),4)
    if collected<=0 or rate<0: raise ValueError("المبلغ المحصل أو النسبة غير صحيحة.")
    commission=round(collected*rate/100,2)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM accounts WHERE account_code='6211'").fetchone():
            c.execute("INSERT INTO accounts(account_code,account_name,account_type,system_managed) VALUES('6211','عمولات اتفاقات العملاء','EXPENSE',1)")
        cur=c.execute("INSERT INTO customer_commissions(commission_date,customer_name,beneficiary_name,collected_amount,commission_rate,commission_amount,payment_account_code,notes,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
            (data["commission_date"],data["customer_name"],data["beneficiary_name"],collected,rate,commission,data["payment_account_code"],data.get("notes"),user_id))
        post_journal(c,data["commission_date"],"CUSTOMER_COMMISSION",cur.lastrowid,"عمولة اتفاق عميل - "+data["customer_name"],[("6211",commission,0),(data["payment_account_code"],0,commission)],user_id)
        audit(c,user_id,"CREATE","customer_commissions",cur.lastrowid)
        return cur.lastrowid

def add_transfer(data,user_id,path=DB_PATH):
    amount=round(float(data["amount"]),2)
    fee=round(float(data.get("fee_amount",0) or 0),2)
    if amount<=0 or fee<0 or fee>=amount or data["from_account_code"]==data["to_account_code"]:
        raise ValueError("بيانات التحويل أو المصروف البنكي غير صحيحة.")
    fee_account=data.get("fee_account_code")
    if fee and not fee_account:
        raise ValueError("حدد حساب مصروفات التحويل البنكي.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        source_account=c.execute("SELECT account_type,account_name FROM accounts WHERE account_code=? AND is_active=1",(data["from_account_code"],)).fetchone()
        if not source_account: raise ValueError("حساب المصدر غير موجود أو غير نشط.")
        # Only cash/bank/asset source accounts are restricted by available debit balance.
        # Party/liability/equity accounts may legitimately carry a credit balance and be settled in reverse.
        if source_account["account_type"]=="ASSET":
            bal=c.execute("""SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_lines l
                JOIN journal_entries j USING(journal_id) WHERE l.account_code=? AND j.is_posted=1""",(data["from_account_code"],)).fetchone()[0]
            if amount>bal+0.009:
                raise ValueError(f"الرصيد المتاح في الحساب {data['from_account_code']} لا يكفي للتحويل. الرصيد الحالي {bal:.2f}.")
        cur=c.execute("INSERT INTO account_transfers(transfer_date,from_account_code,to_account_code,amount,description,created_by,fee_amount,fee_account_code) VALUES(?,?,?,?,?,?,?,?)",
                      (data["transfer_date"],data["from_account_code"],data["to_account_code"],amount,data.get("description","تحويل بين الحسابات"),user_id,fee,fee_account))
        tid=cur.lastrowid
        if source_account["account_type"] in ("LIABILITY","EQUITY"):
            # A credit-normal party account used as the source means the party is settling
            # an amount owed to the academy: debit the party balance, credit the destination.
            lines=[(data["from_account_code"],amount,0),(data["to_account_code"],0,amount)]
        else:
            lines=[(data["to_account_code"],amount-fee,0)]
            if fee: lines.append((fee_account,fee,0))
            lines.append((data["from_account_code"],0,amount))
        post_journal(c,data["transfer_date"],"TRANSFER",tid,data.get("description","تحويل بين الحسابات"),lines,user_id)
        audit(c,user_id,"CREATE","account_transfers",tid,details=f"amount={amount}; fee={fee}")
        return tid

def get_refund_sources(path=DB_PATH):
    """Return revenue/subscription sources with refundable collected balances for the refund form."""
    with get_connection(path) as c:
        revenues=c.execute("""SELECT r.revenue_id AS source_id, r.revenue_date AS source_date,
            COALESCE(a.activity_name,'نشاط') AS activity_name, COALESCE(r.customer_name,'بدون اسم عميل') AS customer_name,
            COALESCE(r.description,'إيراد') AS description,
            ROUND(r.cash_amount+r.bank_amount+r.vodafone_amount+
              COALESCE((SELECT SUM(w.amount) FROM waffarha_collections w WHERE w.revenue_id=r.revenue_id),0),2) AS collected_amount,
            ROUND(COALESCE((SELECT SUM(f.amount) FROM refunds f WHERE f.source_type='REVENUE' AND f.source_id=r.revenue_id),0),2) AS refunded_amount
            FROM revenues r LEFT JOIN activities a ON a.activity_id=r.activity_id
            WHERE (r.cash_amount+r.bank_amount+r.vodafone_amount+
              COALESCE((SELECT SUM(w.amount) FROM waffarha_collections w WHERE w.revenue_id=r.revenue_id),0)) >
              COALESCE((SELECT SUM(f.amount) FROM refunds f WHERE f.source_type='REVENUE' AND f.source_id=r.revenue_id),0)+0.009
            ORDER BY r.revenue_id DESC LIMIT 500""").fetchall()
        subscriptions=c.execute("""SELECT s.sale_id AS source_id, s.sale_date AS source_date,
            'اشتراك' AS activity_name, COALESCE(s.customer_name,'بدون اسم متدرب') AS customer_name,
            COALESCE(p.plan_name,'اشتراك') AS description, s.amount AS collected_amount,
            COALESCE((SELECT SUM(f.amount) FROM refunds f WHERE f.source_type='SUBSCRIPTION' AND f.source_id=s.sale_id),0) AS refunded_amount
            FROM subscription_sales s LEFT JOIN subscription_plans p ON p.plan_id=s.plan_id
            WHERE s.amount > COALESCE((SELECT SUM(f.amount) FROM refunds f WHERE f.source_type='SUBSCRIPTION' AND f.source_id=s.sale_id),0)+0.009
            ORDER BY s.sale_id DESC LIMIT 500""").fetchall()
    result=[]
    for source_type, rows in (("REVENUE",revenues),("SUBSCRIPTION",subscriptions)):
        for row in rows:
            item=dict(row)
            item["source_type"]=source_type
            item["remaining_amount"]=round(float(item["collected_amount"] or 0)-float(item["refunded_amount"] or 0),2)
            result.append(item)
    return sorted(result,key=lambda x:(x["source_date"] or "",x["source_id"]),reverse=True)


def add_refund(data,user_id,path=DB_PATH):
    amount=round(float(data["amount"]),2)
    if amount<=0: raise ValueError("المبلغ يجب أن يكون أكبر من صفر.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if data["source_type"]=="REVENUE":
            source=c.execute("""SELECT cash_amount+bank_amount+vodafone_amount+
                COALESCE((SELECT SUM(amount) FROM waffarha_collections WHERE revenue_id=revenues.revenue_id),0) AS amount
                FROM revenues WHERE revenue_id=?""",(data["source_id"],)).fetchone()
        else:
            source=c.execute("SELECT amount FROM subscription_sales WHERE sale_id=?",(data["source_id"],)).fetchone()
        if not source:
            raise ValueError("العملية الأصلية غير موجودة.")
        refunded=c.execute("""SELECT COALESCE(SUM(r.amount),0)
            FROM refunds r
            WHERE r.source_type=? AND r.source_id=?
              AND NOT EXISTS (SELECT 1 FROM financial_source_cancellations x
                              WHERE x.source_type='REFUND' AND x.source_id=r.refund_id)""",
                           (data["source_type"],data["source_id"])).fetchone()[0]
        if amount+refunded>float(source["amount"])+0.009:
            raise ValueError("قيمة المردود تتجاوز المبلغ المحصل فعليًا بعد احتساب المردودات السابقة.")
        cur=c.execute("INSERT INTO refunds(refund_date,source_type,source_id,source_revenue_date,amount,payment_account_code,reason,created_by) VALUES(?,?,?,?,?,?,?,?)",
                      (data["refund_date"],data["source_type"],data["source_id"],data.get("source_revenue_date"),amount,data["payment_account_code"],data.get("reason",""),user_id))
        rid=cur.lastrowid
        post_journal(c,data["refund_date"],"REFUND",rid,data.get("reason","مردودات إيرادات"),
                     [("408",amount,0),(data["payment_account_code"],0,amount)],user_id)
        audit(c,user_id,"CREATE","refunds",rid)
        return rid



def cancel_financial_source(source_type, source_id, reversal_date, reason, user_id, path=DB_PATH):
    """Cancel a supported financial source by deactivating its original journal(s), never reversing them."""
    maps={
        "PLATFORM_SERVICE":("institutional_services","service_id",[("INSTITUTIONAL_SERVICE",None)]),
        "PLATFORM_COLLECTION":("institutional_collections","collection_id",[("INSTITUTIONAL_COLLECTION",None)]),
        "WAFFARHA_COLLECTION":("waffarha_collections","collection_id",[("WAFFARHA_COLLECTION",None),("WAFFARHA_RECOGNITION",None)]),
        "TRANSFER":("account_transfers","transfer_id",[("TRANSFER",None)]),
        "REFUND":("refunds","refund_id",[("REFUND",None)]),
    }
    if source_type not in maps: raise ValueError("نوع العملية لا يدعم الإلغاء المحاسبي من هذا المسار.")
    if not str(reason or '').strip(): raise ValueError("سبب الإلغاء إلزامي.")
    try: day=date.fromisoformat(str(reversal_date)).isoformat()
    except Exception: raise ValueError("تاريخ الإلغاء غير صحيح؛ استخدم YYYY-MM-DD.")
    table,pk,types=maps[source_type]; sid=int(source_id)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("CREATE TABLE IF NOT EXISTS financial_source_cancellations (cancellation_id INTEGER PRIMARY KEY AUTOINCREMENT, source_type TEXT NOT NULL, source_id INTEGER NOT NULL, reversal_date TEXT NOT NULL, reason TEXT NOT NULL, reversal_journals TEXT NOT NULL, created_by INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(source_type,source_id))")
        if not c.execute(f"SELECT 1 FROM {table} WHERE {pk}=?",(sid,)).fetchone(): raise ValueError("العملية الأصلية غير موجودة.")
        if c.execute("SELECT 1 FROM financial_source_cancellations WHERE source_type=? AND source_id=?",(source_type,sid)).fetchone(): raise ValueError("هذه العملية ملغاة بالفعل.")
        if source_type == "PLATFORM_SERVICE":
            active_child=c.execute("SELECT COUNT(*) FROM institutional_collections ic WHERE service_id=? AND NOT EXISTS (SELECT 1 FROM financial_source_cancellations x WHERE x.source_type='PLATFORM_COLLECTION' AND x.source_id=ic.collection_id)",(sid,)).fetchone()[0]
            if active_child: raise ValueError("لا يمكن إلغاء خدمة المنصة قبل إلغاء التحصيلات التابعة لها.")
        if source_type == "PLATFORM_COLLECTION":
            parent=c.execute("SELECT service_id FROM institutional_collections WHERE collection_id=?",(sid,)).fetchone()
            if parent and c.execute("SELECT 1 FROM financial_source_cancellations WHERE source_type='PLATFORM_SERVICE' AND source_id=?",(parent['service_id'],)).fetchone():
                raise ValueError("الخدمة الأصلية ملغاة بالفعل؛ لا يمكن تعديل تحصيل تابع لها.")
        if source_type == "WAFFARHA_COLLECTION":
            parent=c.execute("SELECT revenue_id FROM waffarha_collections WHERE collection_id=?",(sid,)).fetchone()
            if parent and parent['revenue_id'] is not None and c.execute("SELECT 1 FROM financial_source_cancellations WHERE source_type='REVENUE' AND source_id=?",(parent['revenue_id'],)).fetchone():
                raise ValueError("الإيراد الأصلي ملغى؛ راجع تسوية الإيراد قبل إلغاء التحصيل.")
        journals=[]
        for ttype,_ in types:
            journals.extend(int(r[0]) for r in c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type=? AND reference_id=? AND is_posted=1 ORDER BY journal_id",(ttype,sid)).fetchall())
        journals=list(dict.fromkeys(journals))
        if not journals: raise ValueError("لم يتم العثور على قيود نشطة للعملية؛ أوقفنا الإلغاء حفاظاً على سلامة الدفاتر.")
        for jid in journals:
            original=c.execute("SELECT journal_date FROM journal_entries WHERE journal_id=?",(jid,)).fetchone()
            if not original: raise ValueError(f"القيد الأصلي رقم {jid} غير موجود.")
            if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(str(original['journal_date']),str(original['journal_date']))).fetchone():
                raise ValueError("لا يمكن إلغاء قيد أصلي داخل فترة محاسبية مغلقة.")
            period=c.execute("SELECT status FROM accounting_periods WHERE date_from<=? AND date_to>=? ORDER BY date_from DESC LIMIT 1",(day,day)).fetchone()
            if period and period['status']=='CLOSED': raise ValueError("تاريخ الإلغاء يقع داخل فترة محاسبية مغلقة.")
            c.execute("UPDATE journal_entries SET is_posted=0 WHERE journal_id=?",(jid,))
            audit(c,user_id,"CANCEL_ORIGINAL_JOURNAL","journal_entries",jid,f"source={source_type}:{sid}; cancellation_date={day}; reason={reason}; no_reversal=true")
        c.execute("INSERT INTO financial_source_cancellations(source_type,source_id,reversal_date,reason,reversal_journals,created_by) VALUES(?,?,?,?,?,?)",(source_type,sid,day,str(reason).strip(),'',user_id))
        audit(c,user_id,"CANCEL_IN_PLACE",table,sid,f"original_journals={journals}; no_reversal=true; reason={reason}")
        return {"source_type":source_type,"source_id":sid,"original_journal_ids":journals,"reversal_journals":[]}

def add_maintenance_request(data,user_id,path=DB_PATH):
    amount=round(float(data.get("proposed_amount") or 0),2)
    if amount<0: raise ValueError("المبلغ المقترح لا يمكن أن يكون سالباً.")
    equipment=(data.get("equipment_name") or "").strip()
    fault=(data.get("fault_description") or "").strip()
    requester=(data.get("requester_name") or "").strip()
    if not equipment or not fault or not requester:
        raise ValueError("أدخل المعدة أو المركب والعطل واسم طالب الصيانة.")
    with get_connection(path) as c:
        cur=c.execute("""INSERT INTO maintenance_requests
            (request_date,equipment_name,equipment_code,fault_description,requester_name,
             proposed_amount,required_parts,technical_notes,created_by)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (data["request_date"],equipment,data.get("equipment_code",""),fault,requester,
             amount,data.get("required_parts",""),data.get("technical_notes",""),user_id))
        rid=cur.lastrowid
        audit(c,user_id,"CREATE","maintenance_requests",rid,equipment)
        return rid


def maintenance_requests_list(path=DB_PATH):
    with get_connection(path) as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM maintenance_requests ORDER BY request_id DESC").fetchall()]


def add_fixed_asset_maintenance(data, user_id=None, path=DB_PATH):
    """Record paid maintenance for an active asset and post its expense/cash journal atomically."""
    asset_id=int(data.get("asset_id") or 0)
    service_date=str(data.get("service_date") or "")
    try:
        day=date.fromisoformat(service_date)
        if day.isoformat()!=service_date: raise ValueError
    except Exception:
        raise ValueError("تاريخ الصيانة غير صحيح؛ استخدم YYYY-MM-DD.")
    kind=str(data.get("maintenance_type") or "OTHER").upper()
    if kind not in {"PREVENTIVE","REPAIR","INSPECTION","OTHER"}:
        raise ValueError("نوع الصيانة غير صحيح.")
    description=str(data.get("description") or "").strip()
    if not description: raise ValueError("وصف أعمال الصيانة مطلوب.")
    cost=round(float(data.get("cost") or 0),2)
    if cost<=0: raise ValueError("تكلفة الصيانة يجب أن تكون أكبر من صفر.")
    expense=str(data.get("expense_account_code") or "5200")
    payment=str(data.get("payment_account_code") or "101")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        asset=c.execute("SELECT asset_name FROM fixed_assets WHERE asset_id=? AND is_active=1",(asset_id,)).fetchone()
        if not asset: raise ValueError("الأصل غير موجود أو غير نشط.")
        closed=c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(service_date,service_date)).fetchone()
        if closed: raise ValueError("لا يمكن تسجيل صيانة داخل فترة محاسبية مغلقة.")
        exp=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code=?",(expense,)).fetchone()
        pay=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code=?",(payment,)).fetchone()
        if not exp or exp["account_type"]!="EXPENSE" or not exp["is_active"]:
            raise ValueError("حساب مصروف الصيانة غير صالح أو غير نشط.")
        if not pay or pay["account_type"]!="ASSET" or not pay["is_active"]:
            raise ValueError("حساب السداد يجب أن يكون صندوقاً أو بنكاً نشطاً.")
        jid=post_journal(c,service_date,"FIXED_ASSET_MAINTENANCE",asset_id,
            f"صيانة الأصل {asset['asset_name']}: {description}",[(expense,cost,0),(payment,0,cost)],user_id)
        cur=c.execute("""INSERT INTO fixed_asset_maintenance(asset_id,service_date,maintenance_type,description,vendor_name,cost,expense_account_code,payment_account_code,journal_id,notes,created_by)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(asset_id,service_date,kind,description,str(data.get("vendor_name") or "").strip(),cost,expense,payment,jid,str(data.get("notes") or ""),user_id))
        mid=int(cur.lastrowid)
        audit(c,user_id,"CREATE","fixed_asset_maintenance",mid,f"asset={asset_id};date={service_date};cost={cost};journal={jid}")
        return {"maintenance_id":mid,"asset_id":asset_id,"journal_id":jid,"cost":cost}


def fixed_asset_maintenance_report(asset_id=None, date_from=None, date_to=None, path=DB_PATH):
    if date_from and date_to and date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    with get_connection(path) as c:
        rows=[dict(r) for r in c.execute("""SELECT m.*,a.asset_code,a.asset_name
            FROM fixed_asset_maintenance m JOIN fixed_assets a USING(asset_id)
            WHERE (? IS NULL OR m.asset_id=?) AND (? IS NULL OR m.service_date>=?) AND (? IS NULL OR m.service_date<=?)
            ORDER BY m.service_date,m.maintenance_id""",(asset_id,asset_id,date_from,date_from,date_to,date_to))]
    return {"rows":rows,"total_cost":round(sum(float(r["cost"]) for r in rows),2),"count":len(rows)}


def add_manual_journal(data,user_id,path=DB_PATH):
    lines=[]
    for i in range(1,5):
        code=data.get(f"account_{i}")
        debit=round(float(data.get(f"debit_{i}",0) or 0),2)
        credit=round(float(data.get(f"credit_{i}",0) or 0),2)
        if code and (debit or credit):
            lines.append((code,debit,credit))
    if len(lines)<2:
        raise ValueError("القيد اليدوي يحتاج إلى سطرين على الأقل.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        debit=sum(x[1] for x in lines); credit=sum(x[2] for x in lines)
        if abs(debit-credit)>0.009:
            raise ValueError(f"القيد غير متوازن: مدين {debit:.2f} ودائن {credit:.2f}")
        jid=post_journal(c,data["journal_date"],"MANUAL",None,data["description"],lines,user_id)
        audit(c,user_id,"CREATE","journal_entries",jid,data["description"])
        return jid



def _initialize_advanced_reports_schema(c):
    """Add Stage285 reporting ledgers without rewriting historic journals or source records."""
    refund_cols={r[1] for r in c.execute("PRAGMA table_info(refunds)")}
    if "source_revenue_date" not in refund_cols:
        c.execute("ALTER TABLE refunds ADD COLUMN source_revenue_date TEXT")
    c.execute("""CREATE TABLE IF NOT EXISTS maintenance_requests(
        request_id INTEGER PRIMARY KEY AUTOINCREMENT,
        request_date TEXT NOT NULL, equipment_name TEXT NOT NULL,
        equipment_code TEXT, fault_description TEXT NOT NULL,
        requester_name TEXT NOT NULL, proposed_amount REAL NOT NULL DEFAULT 0,
        required_parts TEXT, technical_notes TEXT, manager_approval TEXT NOT NULL DEFAULT 'PENDING',
        board_approval TEXT NOT NULL DEFAULT 'PENDING', status TEXT NOT NULL DEFAULT 'NEW',
        created_by INTEGER REFERENCES users(user_id), created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    c.execute("CREATE TABLE IF NOT EXISTS schema_migrations(migration_key TEXT PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
    # Equity, inventory, contra-asset and VAT control accounts are created only when absent.
    extra_accounts=[
        ("1300","مخزون مستلزمات التشغيل","ASSET",""),
        ("1591","مجمع إهلاك الأصول الثابتة","ASSET",""),
        ("218","ضريبة قيمة مضافة مستحقة","LIABILITY",""),
        ("219","ضريبة قيمة مضافة قابلة للخصم","ASSET",""),
        ("3000","رأس المال","EQUITY",""),
        ("3010","مسحوبات المالك","EQUITY",""),
        ("3020","أرباح محتجزة / أرصدة سنوات سابقة","EQUITY",""),
        ("3090","حساب تسوية الأرصدة الافتتاحية","EQUITY",""),
    ]
    for code,name,typ,_ in extra_accounts:
        c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type) VALUES(?,?,?)",(code,name,typ))
    # Preserve all existing fixed asset rows; add only missing metadata columns.
    asset_cols={r[1] for r in c.execute("PRAGMA table_info(fixed_assets)")}
    for col,definition in {
        "residual_value":"REAL NOT NULL DEFAULT 0",
        "depreciation_method":"TEXT NOT NULL DEFAULT 'STRAIGHT_LINE'",
        "depreciation_start_date":"TEXT",
        # Links the asset register row to the actual acquisition journal entry.
        # Legacy assets remain NULL until their original posted acquisition is linked.
        "acquisition_journal_id":"INTEGER REFERENCES journal_entries(journal_id)",
        "market_value":"REAL NOT NULL DEFAULT 0",
        "valuation_date":"TEXT",
        "location":"TEXT NOT NULL DEFAULT ''",
        "condition_status":"TEXT NOT NULL DEFAULT ''",
        "custodian":"TEXT NOT NULL DEFAULT ''",
    }.items():
        if col not in asset_cols:
            c.execute(f"ALTER TABLE fixed_assets ADD COLUMN {col} {definition}")
    c.execute("CREATE INDEX IF NOT EXISTS ix_fixed_assets_acquisition_journal ON fixed_assets(acquisition_journal_id)")
    c.executescript("""
      CREATE TABLE IF NOT EXISTS fixed_asset_maintenance(
        maintenance_id INTEGER PRIMARY KEY AUTOINCREMENT,
        asset_id INTEGER NOT NULL REFERENCES fixed_assets(asset_id),
        service_date TEXT NOT NULL,
        maintenance_type TEXT NOT NULL CHECK(maintenance_type IN ('PREVENTIVE','REPAIR','INSPECTION','OTHER')),
        description TEXT NOT NULL,
        vendor_name TEXT NOT NULL DEFAULT '',
        cost REAL NOT NULL CHECK(cost>=0),
        expense_account_code TEXT NOT NULL REFERENCES accounts(account_code),
        payment_account_code TEXT NOT NULL REFERENCES accounts(account_code),
        journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
        notes TEXT, created_by INTEGER REFERENCES users(user_id),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
      );
      CREATE INDEX IF NOT EXISTS ix_asset_maintenance_date ON fixed_asset_maintenance(service_date,asset_id);
      CREATE TABLE IF NOT EXISTS fixed_asset_valuations(
        valuation_id INTEGER PRIMARY KEY AUTOINCREMENT,
        asset_id INTEGER NOT NULL REFERENCES fixed_assets(asset_id),
        valuation_date TEXT NOT NULL,
        market_value REAL NOT NULL CHECK(market_value>=0),
        valuation_basis TEXT NOT NULL DEFAULT '',
        appraiser_name TEXT NOT NULL DEFAULT '',
        notes TEXT, created_by INTEGER REFERENCES users(user_id),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
      );
      CREATE INDEX IF NOT EXISTS ix_asset_valuations_date ON fixed_asset_valuations(asset_id,valuation_date,valuation_id);
    """)
    # Preserve the currently displayed valuation as the first history row for legacy assets.
    c.execute("""INSERT INTO fixed_asset_valuations(asset_id,valuation_date,market_value,valuation_basis,notes)
        SELECT a.asset_id,COALESCE(NULLIF(a.valuation_date,''),a.acquisition_date),COALESCE(a.market_value,0),
               'MIGRATED_CURRENT_VALUE','تم حفظ القيمة الحالية كسجل افتتاحي لسجل التقييمات'
        FROM fixed_assets a WHERE COALESCE(a.market_value,0)>0
          AND NOT EXISTS(SELECT 1 FROM fixed_asset_valuations v WHERE v.asset_id=a.asset_id)
          AND COALESCE(NULLIF(a.valuation_date,''),a.acquisition_date) IS NOT NULL""")
    # Inventory uses the existing equipment register as item master. Existing quantities become
    # opening quantities exactly once; missing historic unit cost remains visibly unvalued.
    inv_cols={r[1] for r in c.execute("PRAGMA table_info(equipment_inventory)")}
    added_opening="opening_quantity" not in inv_cols
    for col,definition in {
        "opening_quantity":"REAL",
        "opening_unit_cost":"REAL NOT NULL DEFAULT 0",
        "opening_date":"TEXT",
        "opening_journal_id":"INTEGER REFERENCES journal_entries(journal_id)",
        "minimum_quantity":"REAL NOT NULL DEFAULT 0",
        "inventory_account_code":"TEXT NOT NULL DEFAULT '1300'",
        "issue_expense_account_code":"TEXT NOT NULL DEFAULT '5200'",
    }.items():
        if col not in inv_cols:
            c.execute(f"ALTER TABLE equipment_inventory ADD COLUMN {col} {definition}")
    if added_opening:
        c.execute("UPDATE equipment_inventory SET opening_quantity=quantity,opening_date=? WHERE opening_quantity IS NULL",(date.today().isoformat(),))
    # Keep an item with zero opening stock genuinely undated. A creation date is not
    # an opening-balance date and must not block legitimate historical movements.
    c.execute("UPDATE equipment_inventory SET opening_quantity=COALESCE(opening_quantity,quantity,0)")
    c.executescript("""
      CREATE TABLE IF NOT EXISTS inventory_movements(
        movement_id INTEGER PRIMARY KEY AUTOINCREMENT,
        equipment_id INTEGER NOT NULL REFERENCES equipment_inventory(equipment_id),
        movement_date TEXT NOT NULL,
        movement_type TEXT NOT NULL CHECK(movement_type IN ('IN','OUT')),
        quantity REAL NOT NULL CHECK(quantity>0),
        unit_cost REAL NOT NULL CHECK(unit_cost>=0),
        total_cost REAL NOT NULL CHECK(total_cost>=0),
        source_account_code TEXT REFERENCES accounts(account_code),
        expense_account_code TEXT REFERENCES accounts(account_code),
        reference TEXT, notes TEXT,
        journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
        created_by INTEGER REFERENCES users(user_id),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
      );
      CREATE INDEX IF NOT EXISTS ix_inventory_movements_date ON inventory_movements(movement_date,equipment_id);
      CREATE TABLE IF NOT EXISTS asset_depreciation_runs(
        depreciation_run_id INTEGER PRIMARY KEY AUTOINCREMENT,
        asset_id INTEGER NOT NULL REFERENCES fixed_assets(asset_id),
        period_start TEXT NOT NULL, period_end TEXT NOT NULL,
        depreciation_amount REAL NOT NULL CHECK(depreciation_amount>=0),
        accumulated_after REAL NOT NULL CHECK(accumulated_after>=0),
        journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
        created_by INTEGER REFERENCES users(user_id),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(asset_id,period_start,period_end)
      );
      CREATE TABLE IF NOT EXISTS fixed_asset_disposals(
        disposal_id INTEGER PRIMARY KEY AUTOINCREMENT,
        asset_id INTEGER NOT NULL UNIQUE REFERENCES fixed_assets(asset_id),
        disposal_date TEXT NOT NULL,
        proceeds REAL NOT NULL DEFAULT 0 CHECK(proceeds>=0),
        proceeds_account_code TEXT REFERENCES accounts(account_code),
        carrying_amount REAL NOT NULL CHECK(carrying_amount>=0),
        accumulated_depreciation REAL NOT NULL CHECK(accumulated_depreciation>=0),
        gain_amount REAL NOT NULL DEFAULT 0 CHECK(gain_amount>=0),
        loss_amount REAL NOT NULL DEFAULT 0 CHECK(loss_amount>=0),
        journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
        reason TEXT NOT NULL,
        created_by INTEGER REFERENCES users(user_id),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
      );
      CREATE INDEX IF NOT EXISTS ix_asset_disposals_date ON fixed_asset_disposals(disposal_date);
      CREATE TABLE IF NOT EXISTS vat_documents(
        vat_document_id INTEGER PRIMARY KEY AUTOINCREMENT,
        tax_date TEXT NOT NULL,
        tax_type TEXT NOT NULL CHECK(tax_type IN ('OUTPUT','INPUT')),
        source_type TEXT NOT NULL CHECK(source_type IN ('REVENUE','EXPENSE')),
        source_id INTEGER NOT NULL,
        invoice_number TEXT, party_name TEXT, tax_number TEXT,
        taxable_amount REAL NOT NULL CHECK(taxable_amount>=0),
        tax_rate REAL NOT NULL CHECK(tax_rate>=0 AND tax_rate<=100),
        tax_amount REAL NOT NULL CHECK(tax_amount>=0),
        total_amount REAL NOT NULL CHECK(total_amount>0),
        journal_id INTEGER NOT NULL UNIQUE REFERENCES journal_entries(journal_id),
        created_by INTEGER REFERENCES users(user_id),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(source_type,source_id),
        CHECK(ABS(taxable_amount+tax_amount-total_amount)<0.02)
      );
      CREATE INDEX IF NOT EXISTS ix_vat_documents_date ON vat_documents(tax_date,tax_type);
      CREATE TABLE IF NOT EXISTS bank_statement_lines(
        statement_line_id INTEGER PRIMARY KEY AUTOINCREMENT,
        bank_account_code TEXT NOT NULL REFERENCES accounts(account_code),
        statement_date TEXT NOT NULL,
        description TEXT NOT NULL,
        reference TEXT,
        signed_amount REAL NOT NULL,
        matched_journal_id INTEGER REFERENCES journal_entries(journal_id),
        import_hash TEXT NOT NULL UNIQUE,
        notes TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
      );
      CREATE INDEX IF NOT EXISTS ix_bank_statement_date ON bank_statement_lines(bank_account_code,statement_date);
    """)
    # Add invoice due date to the party subledger. Legacy party transactions are due on their
    # transaction date unless an operator supplies a later contractual due date.
    pt_cols={r[1] for r in c.execute("PRAGMA table_info(party_transactions)")}
    if "due_date" not in pt_cols:
        c.execute("ALTER TABLE party_transactions ADD COLUMN due_date TEXT")
        c.execute("UPDATE party_transactions SET due_date=transaction_date WHERE due_date IS NULL")
    c.execute("INSERT OR IGNORE INTO schema_migrations(migration_key) VALUES('stage285_advanced_reports')")
    # Stage401: source-traceability fields for the reviewed fixed-asset import.
    asset_cols={r[1] for r in c.execute("PRAGMA table_info(fixed_assets)")}
    for col,definition in {
        "import_source_row":"INTEGER",
        "import_source_key":"TEXT",
        "import_source_name":"TEXT",
        "import_unit":"TEXT",
        "import_unit_cost":"REAL",
        "import_payment_date":"TEXT",
        "import_check_number":"TEXT",
        "ownership_status":"TEXT NOT NULL DEFAULT 'غير محدد بالمصدر'",
        "review_status":"TEXT NOT NULL DEFAULT 'بانتظار المراجعة'",
    }.items():
        if col not in asset_cols:
            c.execute(f"ALTER TABLE fixed_assets ADD COLUMN {col} {definition}")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_fixed_assets_import_source_key ON fixed_assets(import_source_key) WHERE import_source_key IS NOT NULL")
    c.executescript("""
      CREATE TABLE IF NOT EXISTS asset_import_review(
        review_id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_key TEXT NOT NULL UNIQUE,
        source_row INTEGER NOT NULL,
        item_name TEXT NOT NULL, category TEXT, quantity REAL, unit TEXT,
        unit_cost REAL, total_cost REAL, acquisition_date TEXT, payment_date TEXT,
        check_number TEXT, ownership_status TEXT, review_status TEXT,
        review_note TEXT, source_description TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
      );
    """)
    # Import the 60 potential assets as non-capitalized review records. No GL entry,
    # depreciation, ownership assumption, or quantity estimate is created.
    stage401_assets = Path(__file__).resolve().parent.parent / "data" / "asset_inventory_stage401.json"
    if stage401_assets.exists():
        try:
            for item in json.loads(stage401_assets.read_text(encoding="utf-8")):
                source_row=item.get("source_row")
                source_key=str(item.get("source_key") or "")
                if source_row is None or not source_key:
                    continue
                existing=c.execute("SELECT asset_id FROM fixed_assets WHERE import_source_key=?",(source_key,)).fetchone()
                if existing:
                    continue
                # Reuse a prior review-only import of the same source line when possible.
                legacy=c.execute("""SELECT asset_id FROM fixed_assets
                    WHERE asset_name=? COLLATE NOCASE AND acquisition_date IS ?
                      AND ABS(COALESCE(acquisition_cost,0)-COALESCE(?,0))<0.01
                      AND acquisition_journal_id IS NULL AND import_source_key IS NULL
                    ORDER BY asset_id LIMIT 1""",
                    (item["asset_name"],item.get("acquisition_date"),item.get("acquisition_cost"))).fetchone()
                notes=("استيراد من كشف الأصول والمعدات المراجع. "
                       "لا يوجد قيد محاسبي أو اعتماد ملكية تلقائي. "
                       + str(item.get("review_note") or ""))
                if legacy:
                    c.execute("""UPDATE fixed_assets SET import_source_row=?,import_source_key=?,import_source_name=?,
                        import_unit=?,import_unit_cost=?,import_payment_date=?,import_check_number=?,
                        ownership_status=?,review_status=?,notes=? WHERE asset_id=?""",
                        (source_row,source_key,"كشف_الأصول_والمعدات_منظم_ومراجع.xlsx",item.get("unit"),
                         item.get("unit_cost"),item.get("payment_date"),item.get("check_number"),
                         item.get("ownership_status") or "غير محدد بالمصدر",item.get("review_status") or "أصل/معدة محتملة",notes,legacy["asset_id"]))
                else:
                    code=f"OAR-IMPORT-{source_key}"
                    c.execute("""INSERT OR IGNORE INTO fixed_assets
                        (asset_code,asset_name,category,quantity,acquisition_date,acquisition_cost,
                         asset_account_code,notes,is_active,import_source_row,import_source_key,import_source_name,
                         import_unit,import_unit_cost,import_payment_date,import_check_number,
                         ownership_status,review_status)
                        VALUES(?,?,?,?,?,?,NULL,?,1,?,?,?,?,?,?,?,?,?)""",
                        (code,item["asset_name"],item.get("category"),item.get("quantity") or 0,
                         item.get("acquisition_date"),item.get("acquisition_cost"),notes,
                         source_row,source_key,"كشف_الأصول_والمعدات_منظم_ومراجع.xlsx",item.get("unit"),
                         item.get("unit_cost"),item.get("payment_date"),item.get("check_number"),
                         item.get("ownership_status") or "غير محدد بالمصدر",item.get("review_status") or "أصل/معدة محتملة"))
            c.execute("INSERT OR IGNORE INTO schema_migrations(migration_key) VALUES('stage401_asset_register_import')")
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            # Keep startup safe; import can be rerun after correcting a malformed seed.
            pass
    # The other 44 lines are expense/repair/transport/supply candidates, not fixed assets.
    # Preserve them in a separate review table rather than capitalizing them.
    stage401_review = Path(__file__).resolve().parent.parent / "data" / "asset_inventory_nonasset_review_stage401.json"
    if stage401_review.exists():
        try:
            for item in json.loads(stage401_review.read_text(encoding="utf-8")):
                if item.get("source_row") is None or not item.get("source_key"): continue
                c.execute("""INSERT OR IGNORE INTO asset_import_review
                    (source_key,source_row,item_name,category,quantity,unit,unit_cost,total_cost,acquisition_date,
                     payment_date,check_number,ownership_status,review_status,review_note,source_description)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (item["source_key"],item["source_row"],item["asset_name"],item.get("category"),item.get("quantity"),
                     item.get("unit"),item.get("unit_cost"),item.get("acquisition_cost"),
                     item.get("acquisition_date"),item.get("payment_date"),item.get("check_number"),
                     item.get("ownership_status"),item.get("review_status"),item.get("review_note"),
                     item.get("source_description")))
            c.execute("INSERT OR IGNORE INTO schema_migrations(migration_key) VALUES('stage401_nonasset_review_import')")
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            pass

    # Stage328: import the reviewed inventory list as UNPOSTED review records only.
    # These rows deliberately have no asset account and no journal link: ownership,
    # physical quantity and supporting documents must be verified before capitalization.
    seed_path = Path(__file__).resolve().parent.parent / "data" / "asset_inventory_review_seed.json"
    if seed_path.exists() and not (Path(__file__).resolve().parent.parent / "data" / "asset_inventory_stage401.json").exists():
        try:
            inventory_seed = json.loads(seed_path.read_text(encoding="utf-8"))
            for item in inventory_seed:
                c.execute("""INSERT OR IGNORE INTO fixed_assets
                    (asset_code,asset_name,category,quantity,acquisition_date,acquisition_cost,
                     useful_life_months,asset_account_code,notes,is_active)
                    VALUES(?,?,?,?,?,?,NULL,NULL,?,1)""",
                    (item["asset_code"],item["asset_name"],item["category"],float(item.get("quantity") or 0),
                     item["acquisition_date"],item["acquisition_cost"],item["notes"]))
            # Stage376: enrich existing review-only rows with explicitly stated quantities.
            # Do not overwrite a quantity already physically verified by academy staff.
            for item in inventory_seed:
                quantity=float(item.get("quantity") or 0)
                if quantity>0:
                    c.execute("""UPDATE fixed_assets SET quantity=?,notes=?
                        WHERE asset_code=? AND COALESCE(quantity,0)=0 AND acquisition_journal_id IS NULL""",
                        (quantity,item.get("notes") or "",item["asset_code"]))
            c.execute("INSERT OR IGNORE INTO schema_migrations(migration_key) VALUES('stage328_asset_inventory_review_import')")
            c.execute("INSERT OR IGNORE INTO schema_migrations(migration_key) VALUES('stage376_asset_inventory_quantity_review')")
        except (OSError, ValueError, KeyError, TypeError):
            # Never prevent the application from opening because a review seed is unavailable.
            pass


def _month_start(value):
    d=date.fromisoformat(str(value))
    return d.replace(day=1)


def _month_end(value):
    d=date.fromisoformat(str(value))
    return d.replace(day=calendar.monthrange(d.year,d.month)[1])


def equity_changes_report(date_from, date_to, path=DB_PATH):
    """Statement of changes in equity from posted journal lines only."""
    if date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    with get_connection(path) as c:
        accounts=c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='EQUITY' AND is_active=1 ORDER BY account_code").fetchall()
        rows=[]; opening_total=0.0; period_credit=0.0; period_debit=0.0
        for a in accounts:
            opening=c.execute("""SELECT COALESCE(SUM(l.credit-l.debit),0) FROM journal_lines l JOIN journal_entries j USING(journal_id)
                WHERE l.account_code=? AND j.is_posted=1 AND j.journal_date<?""",(a["account_code"],date_from)).fetchone()[0]
            movement=c.execute("""SELECT COALESCE(SUM(l.credit),0) cr,COALESCE(SUM(l.debit),0) dr FROM journal_lines l JOIN journal_entries j USING(journal_id)
                WHERE l.account_code=? AND j.is_posted=1 AND j.journal_date BETWEEN ? AND ?""",(a["account_code"],date_from,date_to)).fetchone()
            op=float(opening or 0); cr=float(movement["cr"] or 0); dr=float(movement["dr"] or 0)
            opening_total+=op; period_credit+=cr; period_debit+=dr
            rows.append({"account_code":a["account_code"],"account_name":a["account_name"],"opening_balance":round(op,2),"contributions_and_credits":round(cr,2),"drawings_and_debits":round(dr,2),"closing_balance":round(op+cr-dr,2)})
    income=income_statement(date_from,date_to,path)
    profit=float(income.get("net_profit",0) or 0)
    return {"date_from":date_from,"date_to":date_to,"rows":rows,"opening_equity":round(opening_total,2),
        "period_credits":round(period_credit,2),"period_debits":round(period_debit,2),"period_profit":round(profit,2),
        "closing_equity_before_profit":round(opening_total+period_credit-period_debit,2),
        "closing_equity_with_profit":round(opening_total+period_credit-period_debit+profit,2),
        "note":"نتيجة الفترة محسوبة من قائمة الدخل للقيود المرحلة؛ لا تُرحّل تلقائياً إلى الأرباح المحتجزة."}



def register_fixed_asset(data, user_id=None, path=DB_PATH):
    """Register a fixed asset and either post or link its acquisition journal atomically.

    mode='POST' creates the debit-to-asset / credit-to-payment-account journal.
    mode='LINK' links a matching pre-existing posted acquisition journal.
    mode='OPEN' posts a verified historical opening balance: Dr asset / Cr 3090.
    OPEN does not invent a payment or start depreciation without an approved useful life.
    """
    name=str(data.get("asset_name") or "").strip()
    code=str(data.get("asset_code") or "").strip() or None
    category=str(data.get("category") or "").strip()
    qty=round(float(data.get("quantity") or 1),4)
    cost=round(float(data.get("acquisition_cost") or 0),2)
    residual=round(float(data.get("residual_value") or 0),2)
    life=int(data.get("useful_life_months") or 0)
    asset_account=str(data.get("asset_account_code") or "")
    depreciation_account=str(data.get("depreciation_account_code") or "1591")
    depreciation_expense=str(data.get("depreciation_expense_account_code") or "5600")
    acquisition_date=str(data.get("acquisition_date") or "")
    mode=str(data.get("posting_mode") or "POST").upper()
    if not name: raise ValueError("اسم الأصل مطلوب.")
    if mode not in {"POST","LINK","OPEN"}: raise ValueError("طريقة إثبات الاقتناء غير صحيحة.")
    if qty<=0 or cost<=0 or residual<0 or residual>cost:
        raise ValueError("تحقق من الكمية والتكلفة والقيمة المتبقية.")
    if mode in {"POST","LINK"} and life<=0:
        raise ValueError("العمر الإنتاجي مطلوب عند تسجيل اقتناء جديد أو ربط قيد اقتناء.")
    if mode=="OPEN" and life<0:
        raise ValueError("العمر الإنتاجي غير صحيح.")
    try:
        acquisition_d=date.fromisoformat(acquisition_date)
        if acquisition_d.isoformat()!=acquisition_date: raise ValueError
    except Exception:
        raise ValueError("تاريخ اقتناء الأصل غير صحيح.")
    depreciation_start=str(data.get("depreciation_start_date") or acquisition_date) if mode!="OPEN" else str(data.get("depreciation_start_date") or "")
    if depreciation_start:
        try:
            depreciation_start_d=date.fromisoformat(depreciation_start)
            if depreciation_start_d.isoformat()!=depreciation_start: raise ValueError
        except Exception:
            raise ValueError("تاريخ بدء الإهلاك غير صحيح.")
        if depreciation_start_d < acquisition_d:
            raise ValueError("لا يجوز أن يبدأ الإهلاك قبل تاريخ اقتناء الأصل.")
    if mode=="POST":
        payment_account=str(data.get("payment_account_code") or "")
        if payment_account not in {"101","102","103","104"}:
            raise ValueError("اختر الصندوق أو أحد الحسابات البنكية / فودافون كاش لسداد الاقتناء.")
    elif mode=="LINK":
        try: existing_journal_id=int(data.get("existing_journal_id") or 0)
        except Exception: existing_journal_id=0
        if existing_journal_id<=0: raise ValueError("أدخل رقم قيد الاقتناء المرحّل سابقاً.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        aa=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code=?",(asset_account,)).fetchone()
        da=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code=?",(depreciation_account,)).fetchone()
        ea=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code=?",(depreciation_expense,)).fetchone()
        if not aa or aa["account_type"]!="ASSET" or not aa["is_active"] or asset_account not in {"1501","1502","1503","1504"}:
            raise ValueError("اختر حساب أصل ثابت نشطاً من دليل الحسابات.")
        if not da or da["account_type"]!="ASSET" or not da["is_active"]:
            raise ValueError("حساب مجمع الإهلاك غير صالح أو غير نشط.")
        if not ea or ea["account_type"]!="EXPENSE" or not ea["is_active"]:
            raise ValueError("حساب مصروف الإهلاك غير صالح أو غير نشط.")
        if code and c.execute("SELECT 1 FROM fixed_assets WHERE asset_code=?",(code,)).fetchone():
            raise ValueError("كود الأصل مستخدم بالفعل.")
        if mode=="OPEN" and c.execute("SELECT 1 FROM fixed_assets WHERE asset_name=? COLLATE NOCASE AND acquisition_date=? AND ABS(COALESCE(acquisition_cost,0)-?)<0.01 AND asset_account_code=? AND is_active=1",(name,acquisition_date,cost,asset_account)).fetchone():
            raise ValueError("هذا الأصل التاريخي مسجل بالفعل بنفس الاسم والتاريخ والتكلفة والحساب؛ تم منع التكرار.")
        if mode=="POST":
            pa=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code=?",(payment_account,)).fetchone()
            if not pa or pa["account_type"]!="ASSET" or not pa["is_active"]:
                raise ValueError("حساب السداد يجب أن يكون حساب نقدية / بنك نشطاً.")
            journal_id=post_journal(c,acquisition_date,"FIXED_ASSET_ACQUISITION",None,
                f"اقتناء أصل ثابت: {name}",[(asset_account,cost,0),(payment_account,0,cost)],user_id)
        elif mode=="OPEN":
            journal_id=post_journal(c,acquisition_date,"FIXED_ASSET_OPENING",None,
                f"إثبات رصيد افتتاحي لأصل ثابت: {name}",[(asset_account,cost,0),("3090",0,cost)],user_id)
        else:
            j=c.execute("SELECT journal_id,journal_date,is_posted FROM journal_entries WHERE journal_id=?",(existing_journal_id,)).fetchone()
            if not j or not int(j["is_posted"]): raise ValueError("قيد الاقتناء المحدد غير موجود أو غير مرحّل.")
            if j["journal_date"]!=acquisition_date: raise ValueError("تاريخ قيد الاقتناء لا يطابق تاريخ اقتناء الأصل.")
            net_debit=float(c.execute("SELECT COALESCE(SUM(debit-credit),0) FROM journal_lines WHERE journal_id=? AND account_code=?",(existing_journal_id,asset_account)).fetchone()[0] or 0)
            if abs(net_debit-cost)>0.009: raise ValueError(f"صافي المدين في حساب الأصل بالقيد ({net_debit:.2f}) لا يطابق تكلفة الأصل ({cost:.2f}).")
            if c.execute("SELECT 1 FROM fixed_assets WHERE acquisition_journal_id=?",(existing_journal_id,)).fetchone():
                raise ValueError("قيد الاقتناء مرتبط بأصل آخر بالفعل؛ لا يمكن ربطه مرتين.")
            journal_id=existing_journal_id
        market_value=round(float(data.get("market_value") or cost),2)
        if market_value<0: raise ValueError("القيمة السوقية لا يمكن أن تكون سالبة.")
        cur=c.execute("""INSERT INTO fixed_assets(asset_code,asset_name,category,quantity,acquisition_date,
            acquisition_cost,useful_life_months,asset_account_code,depreciation_account_code,
            depreciation_expense_account_code,notes,residual_value,depreciation_method,
            depreciation_start_date,acquisition_journal_id,market_value,valuation_date,location,condition_status,custodian)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (code,name,category,qty,acquisition_date,cost,life,asset_account,depreciation_account,
             depreciation_expense,str(data.get("notes") or ""),residual,"STRAIGHT_LINE",
             depreciation_start,journal_id,market_value,
             str(data.get("valuation_date") or acquisition_date),str(data.get("location") or ""),
             str(data.get("condition_status") or ""),str(data.get("custodian") or "")))
        asset_id=int(cur.lastrowid)
        if mode in {"POST","OPEN"}:
            expected_type="FIXED_ASSET_ACQUISITION" if mode=="POST" else "FIXED_ASSET_OPENING"
            c.execute("UPDATE journal_entries SET reference_id=? WHERE journal_id=? AND transaction_type=?",(asset_id,journal_id,expected_type))
        valuation_date=str(data.get("valuation_date") or acquisition_date)
        c.execute("INSERT INTO fixed_asset_valuations(asset_id,valuation_date,market_value,valuation_basis,notes,created_by) VALUES(?,?,?,?,?,?)",
                  (asset_id,valuation_date,market_value,"INITIAL_REGISTRATION","التقييم المسجل عند إنشاء بطاقة الأصل",user_id))
        audit(c,user_id,"CREATE","fixed_assets",asset_id,f"cost={cost};acquisition_journal={journal_id};mode={mode};initial_market_value={market_value}")
        return {"asset_id":asset_id,"journal_id":journal_id,"acquisition_posted":mode in {"POST","OPEN"},"opening_balance":mode=="OPEN"}


def register_custody_item(data, user_id=None, path=DB_PATH):
    """Register third-party property held by the academy; informational only, no GL posting."""
    name=str(data.get("item_name") or "").strip(); owner=str(data.get("owner_name") or "").strip()
    qty=round(float(data.get("quantity") or 0),4); received=str(data.get("received_date") or "")
    if not name or not owner or qty<=0: raise ValueError("اسم العهدة والمالك والكمية مطلوبة.")
    try:
        if date.fromisoformat(received).isoformat()!=received: raise ValueError
    except Exception: raise ValueError("تاريخ الاستلام غير صحيح.")
    with get_connection(path) as c:
        cur=c.execute("INSERT INTO custody_items(item_name,owner_name,category,quantity,received_date,location,condition,document_ref,notes,created_by) VALUES(?,?,?,?,?,?,?,?,?,?)",
          (name,owner,str(data.get("category") or ""),qty,received,str(data.get("location") or ""),str(data.get("condition") or ""),str(data.get("document_ref") or ""),str(data.get("notes") or ""),user_id))
        item_id=int(cur.lastrowid); audit(c,user_id,"CREATE","custody_items",item_id,f"owner={owner};quantity={qty};no_gl_posting")
        return item_id

def list_custody_items(path=DB_PATH, include_returned=True):
    with get_connection(path) as c:
        sql="SELECT * FROM custody_items" + ("" if include_returned else " WHERE status='IN_CUSTODY'") + " ORDER BY custody_id DESC"
        return [dict(r) for r in c.execute(sql)]

def return_custody_item(custody_id, return_date, user_id=None, path=DB_PATH):
    try:
        if date.fromisoformat(return_date).isoformat()!=return_date: raise ValueError
    except Exception: raise ValueError("تاريخ الرد غير صحيح.")
    with get_connection(path) as c:
        row=c.execute("SELECT * FROM custody_items WHERE custody_id=? AND status='IN_CUSTODY'",(int(custody_id),)).fetchone()
        if not row: raise ValueError("العهدة غير موجودة أو تم ردها بالفعل.")
        c.execute("UPDATE custody_items SET status='RETURNED',return_date=? WHERE custody_id=?",(return_date,int(custody_id)))
        audit(c,user_id,"RETURN","custody_items",int(custody_id),f"return_date={return_date};owner={row['owner_name']}")
        return True


def update_fixed_asset_register(asset_id, data, user_id=None, path=DB_PATH):
    """Edit descriptive and valuation metadata only; posted acquisition fields stay immutable."""
    name=str(data.get("asset_name") or "").strip()
    category=str(data.get("category") or "").strip()
    notes=str(data.get("notes") or "")
    qty=round(float(data.get("quantity") or 0),4)
    market_value=round(float(data.get("market_value") or 0),2) if "market_value" in data else None
    location=str(data.get("location") or "")
    condition_status=str(data.get("condition_status") or "")
    custodian=str(data.get("custodian") or "")
    valuation_date=str(data.get("valuation_date") or "")
    valuation_basis=str(data.get("valuation_basis") or "").strip()
    appraiser_name=str(data.get("appraiser_name") or "").strip()
    if not name or qty<=0: raise ValueError("اسم الأصل والكمية الصحيحة مطلوبان.")
    if market_value is not None and market_value<0: raise ValueError("القيمة السوقية لا يمكن أن تكون سالبة.")
    if valuation_date:
        try:
            if date.fromisoformat(valuation_date).isoformat()!=valuation_date: raise ValueError
        except Exception: raise ValueError("تاريخ التقييم غير صحيح.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT asset_id,asset_name,category,quantity,notes,market_value,valuation_date FROM fixed_assets WHERE asset_id=? AND is_active=1",(int(asset_id),)).fetchone()
        if not row: raise ValueError("الأصل غير موجود أو غير نشط.")
        c.execute("""UPDATE fixed_assets SET asset_name=?,category=?,quantity=?,
            market_value=COALESCE(?,market_value),valuation_date=COALESCE(NULLIF(?,''),valuation_date),
            location=?,condition_status=?,custodian=?,notes=? WHERE asset_id=?""",
            (name,category,qty,market_value,valuation_date,location,condition_status,custodian,notes,int(asset_id)))
        valuation_changed = market_value is not None and (
            abs(float(row["market_value"] or 0) - market_value) >= 0.005
            or (valuation_date and valuation_date != str(row["valuation_date"] or ""))
        )
        if valuation_changed:
            if not valuation_date:
                raise ValueError("تاريخ التقييم مطلوب عند تسجيل قيمة سوقية جديدة.")
            c.execute("INSERT INTO fixed_asset_valuations(asset_id,valuation_date,market_value,valuation_basis,appraiser_name,notes,created_by) VALUES(?,?,?,?,?,?,?)",
                      (int(asset_id),valuation_date,market_value,valuation_basis,appraiser_name,notes,user_id))
        audit(c,user_id,"EDIT_METADATA","fixed_assets",int(asset_id),
              f"name:{row['asset_name']}->{name};category:{row['category']}->{category};quantity:{row['quantity']}->{qty};market_value={market_value};valuation_date={valuation_date}")
        return True




def fixed_asset_statistics(as_of_date=None, path=DB_PATH):
    """Return a reconciled snapshot of owned fixed assets, equipment stock and custody.

    Equipment inventory and third-party custody are deliberately reported separately:
    their acquisition cost / ownership is not established by the legacy equipment table.
    """
    as_of = as_of_date or date.today().isoformat()
    try:
        parsed = date.fromisoformat(str(as_of))
        if parsed.isoformat() != str(as_of):
            raise ValueError
    except Exception:
        raise ValueError("تاريخ الإحصائية غير صحيح.")
    with get_connection(path) as c:
        assets = [dict(r) for r in c.execute("SELECT * FROM fixed_assets WHERE is_active=1 AND asset_account_code IS NOT NULL ORDER BY category,asset_name,asset_id")]
        review_assets = [dict(r) for r in c.execute("""SELECT * FROM fixed_assets WHERE is_active=1
            AND asset_account_code IS NULL ORDER BY acquisition_date,asset_name,asset_id""")]
        disposed_count = int(c.execute("SELECT COUNT(*) FROM fixed_asset_disposals").fetchone()[0])
        equipment = [dict(r) for r in c.execute("SELECT equipment_id,equipment_name,quantity,unit,condition_status,notes FROM equipment_inventory ORDER BY equipment_name")]
        custody = [dict(r) for r in c.execute("""SELECT custody_id,item_name,owner_name,category,quantity,received_date,location,condition,status
            FROM custody_items WHERE status='IN_CUSTODY' ORDER BY category,item_name""")]
        categories = [dict(r) for r in c.execute("""SELECT COALESCE(NULLIF(TRIM(category),''),'غير مصنف') category,
            COUNT(*) asset_count,ROUND(SUM(quantity),2) quantity,
            ROUND(SUM(COALESCE(acquisition_cost,0)),2) acquisition_cost,
            ROUND(SUM(COALESCE(market_value,0)),2) market_value
            FROM fixed_assets WHERE is_active=1 AND asset_account_code IS NOT NULL GROUP BY COALESCE(NULLIF(TRIM(category),''),'غير مصنف')
            ORDER BY category""")]
        for a in assets:
            sched = _asset_schedule(a, as_of)
            a['net_book_value'] = round(float(sched.get('net_book_value') or 0), 2) if sched.get('valid') else None
            a['depreciation_status'] = 'مكتمل' if sched.get('valid') else 'بيانات الإهلاك غير مكتملة'
            a['acquisition_link_status'] = 'قيد الاقتناء مربوط' if a.get('acquisition_journal_id') else 'قيد الاقتناء غير مربوط'
            # Acquisition cost is stored as the total historical cost; expose the
            # historical per-unit price without changing the posted acquisition record.
            qty = float(a.get('quantity') or 0)
            total_cost = float(a.get('acquisition_cost') or 0)
            a['unit_acquisition_cost'] = round(total_cost / qty, 2) if qty > 0 else None
            a['current_condition'] = a.get('condition_status') or 'غير محددة'
    linked = [a for a in assets if a.get('acquisition_journal_id')]
    unlinked = [a for a in assets if not a.get('acquisition_journal_id')]
    book_values = [a['net_book_value'] for a in linked if a.get('net_book_value') is not None]
    return {
        'as_of_date': as_of,
        'asset_count': len(assets),
        'asset_quantity': round(sum(float(a.get('quantity') or 0) for a in assets), 2),
        'acquisition_cost': round(sum(float(a.get('acquisition_cost') or 0) for a in assets), 2),
        'market_value': round(sum(float(a.get('market_value') or 0) for a in assets), 2),
        'net_book_value_linked': round(sum(book_values), 2),
        'linked_asset_count': len(linked),
        'unlinked_asset_count': len(unlinked),
        'unlinked_acquisition_cost': round(sum(float(a.get('acquisition_cost') or 0) for a in unlinked), 2),
        'disposed_asset_count': disposed_count,
        'equipment_item_types': len(equipment),
        'equipment_quantity': round(sum(float(x.get('quantity') or 0) for x in equipment), 2),
        'custody_item_types': len(custody),
        'custody_quantity': round(sum(float(x.get('quantity') or 0) for x in custody), 2),
        'assets': assets, 'review_assets': review_assets,
        'review_asset_count': len(review_assets),
        'review_asset_cost': round(sum(float(x.get('acquisition_cost') or 0) for x in review_assets), 2),
        'categories': categories, 'equipment': equipment, 'custody': custody,
        'note': 'القيم المحاسبية للأصول تشمل الأصول المعتمدة ذات حساب أصل فقط. بنود كشف الجرد غير المعتمدة تعرض في قائمة مراجعة مستقلة ولا تدخل في الأصول أو الإهلاك أو القوائم المالية.'
    }

def fixed_asset_valuation_report(asset_id=None, date_from=None, date_to=None, path=DB_PATH):
    """Return immutable chronological market-valuation history for fixed assets."""
    for label, value in (("date_from", date_from), ("date_to", date_to)):
        if value:
            try:
                if date.fromisoformat(str(value)).isoformat() != str(value): raise ValueError
            except Exception: raise ValueError("تاريخ فلترة التقييم غير صحيح.")
    if date_from and date_to and date_from > date_to:
        raise ValueError("بداية فترة التقييم يجب ألا تتجاوز نهايتها.")
    with get_connection(path) as c:
        rows=[dict(r) for r in c.execute("""SELECT v.*,a.asset_code,a.asset_name,a.category
            FROM fixed_asset_valuations v JOIN fixed_assets a USING(asset_id)
            WHERE (? IS NULL OR v.asset_id=?) AND (? IS NULL OR v.valuation_date>=?)
              AND (? IS NULL OR v.valuation_date<=?)
            ORDER BY v.valuation_date DESC,v.valuation_id DESC""",
            (asset_id,asset_id,date_from,date_from,date_to,date_to))]
    return {"rows":rows,"count":len(rows),"latest_market_value":(rows[0]["market_value"] if rows else 0.0)}


def dispose_fixed_asset(asset_id, disposal_date, proceeds=0, proceeds_account_code=None,
                       reason="", user_id=None, path=DB_PATH):
    """Dispose of an asset once, remove its cost/accumulated depreciation and post gain/loss."""
    try:
        day=date.fromisoformat(str(disposal_date))
        if day.isoformat()!=str(disposal_date): raise ValueError
    except Exception:
        raise ValueError("تاريخ الاستبعاد غير صحيح.")
    proceeds=round(float(proceeds or 0),2)
    reason=str(reason or "").strip()
    if proceeds<0: raise ValueError("متحصلات البيع لا يمكن أن تكون سالبة.")
    if not reason: raise ValueError("سبب الاستبعاد أو بيانات البيع مطلوبة.")
    if proceeds and not proceeds_account_code:
        raise ValueError("اختر حساب تحصيل متحصلات البيع.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        asset=c.execute("SELECT * FROM fixed_assets WHERE asset_id=? AND is_active=1",(int(asset_id),)).fetchone()
        if not asset: raise ValueError("الأصل غير موجود أو سبق استبعاده.")
        if c.execute("SELECT 1 FROM fixed_asset_disposals WHERE asset_id=?",(int(asset_id),)).fetchone():
            raise ValueError("سبق استبعاد هذا الأصل؛ لا يمكن تكرار العملية.")
        if not asset["acquisition_journal_id"]:
            raise ValueError("لا يمكن استبعاد أصل قبل ربط قيد الاقتناء المرحّل.")
        acq=c.execute("SELECT is_posted FROM journal_entries WHERE journal_id=?",(asset["acquisition_journal_id"],)).fetchone()
        if not acq or not int(acq["is_posted"]): raise ValueError("قيد الاقتناء غير مرحّل.")
        if day.isoformat()<str(asset["acquisition_date"] or ""):
            raise ValueError("تاريخ الاستبعاد لا يمكن أن يسبق تاريخ الاقتناء.")
        accumulated=float(c.execute("SELECT COALESCE(SUM(depreciation_amount),0) FROM asset_depreciation_runs WHERE asset_id=?",(int(asset_id),)).fetchone()[0] or 0)
        cost=round(float(asset["acquisition_cost"] or 0),2)
        residual=round(float(asset["residual_value"] or 0),2)
        if accumulated>cost-residual+0.01: raise ValueError("مجمع الإهلاك يتجاوز القيمة القابلة للإهلاك؛ راجع سجل الإهلاك.")
        carrying=round(max(0,cost-accumulated),2)
        if proceeds:
            pa=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code=?",(str(proceeds_account_code),)).fetchone()
            if not pa or pa["account_type"]!="ASSET" or not pa["is_active"]:
                raise ValueError("حساب متحصلات البيع يجب أن يكون حساب نقدية/بنك نشطاً.")
        gain=round(max(0,proceeds-carrying),2)
        loss=round(max(0,carrying-proceeds),2)
        lines=[]
        if accumulated: lines.append((asset["depreciation_account_code"],accumulated,0))
        if proceeds: lines.append((str(proceeds_account_code),proceeds,0))
        if loss: lines.append(("5700",loss,0))
        lines.append((asset["asset_account_code"],0,cost))
        if gain: lines.append(("6206",0,gain))
        jid=post_journal(c,day.isoformat(),"FIXED_ASSET_DISPOSAL",int(asset_id),
            f"استبعاد أصل ثابت: {asset['asset_name']} — {reason}",lines,user_id)
        cur=c.execute("INSERT INTO fixed_asset_disposals(asset_id,disposal_date,proceeds,proceeds_account_code,carrying_amount,accumulated_depreciation,gain_amount,loss_amount,journal_id,reason,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (int(asset_id),day.isoformat(),proceeds,str(proceeds_account_code) if proceeds else None,carrying,accumulated,gain,loss,jid,reason,user_id))
        c.execute("UPDATE fixed_assets SET is_active=0 WHERE asset_id=?",(int(asset_id),))
        audit(c,user_id,"DISPOSE","fixed_assets",int(asset_id),f"date={day};proceeds={proceeds};carrying={carrying};gain={gain};loss={loss};journal={jid}")
        return {"disposal_id":int(cur.lastrowid),"asset_id":int(asset_id),"journal_id":jid,
                "carrying_amount":carrying,"accumulated_depreciation":round(accumulated,2),
                "proceeds":proceeds,"gain":gain,"loss":loss}


def fixed_asset_disposal_report(date_from=None,date_to=None,path=DB_PATH):
    if date_from and date_to and date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    with get_connection(path) as c:
        rows=[dict(r) for r in c.execute("""SELECT d.*,a.asset_code,a.asset_name,a.category
            FROM fixed_asset_disposals d JOIN fixed_assets a USING(asset_id)
            WHERE (? IS NULL OR d.disposal_date>=?) AND (? IS NULL OR d.disposal_date<=?)
            ORDER BY d.disposal_date,d.disposal_id""",(date_from,date_from,date_to,date_to))]
    return {"rows":rows,"total_proceeds":round(sum(r["proceeds"] for r in rows),2),
            "total_gain":round(sum(r["gain_amount"] for r in rows),2),
            "total_loss":round(sum(r["loss_amount"] for r in rows),2)}


def _asset_schedule(asset, as_of_date):
    cost=float(asset["acquisition_cost"] or 0); residual=float(asset["residual_value"] or 0)
    life=int(asset["useful_life_months"] or 0); start=asset["depreciation_start_date"] or asset["acquisition_date"]
    if not start or not cost or life<=0 or cost<residual:
        return {"valid":False,"reason":"بيانات الاقتناء أو القيمة المتبقية أو العمر الإنتاجي غير مكتملة/غير صحيحة"}
    start_date=date.fromisoformat(start); end_date=date.fromisoformat(as_of_date)
    if start_date>end_date:
        return {"valid":True,"monthly":0.0,"months_elapsed":0,"accumulated":0.0,"net_book_value":round(cost,2)}
    monthly=round((cost-residual)/life,2)
    months=max(0,(end_date.year-start_date.year)*12+end_date.month-start_date.month+1)
    months=min(months,life)
    depreciable=round(cost-residual,2)
    # On the final useful-life month, absorb any cent-rounding remainder so
    # accumulated depreciation equals the exact depreciable base.
    accumulated=depreciable if months>=life else round(min(depreciable,monthly*months),2)
    return {"valid":True,"monthly":monthly,"months_elapsed":months,"accumulated":accumulated,"net_book_value":round(cost-accumulated,2)}


def fixed_asset_depreciation_report(date_from, date_to, path=DB_PATH):
    """Show scheduled straight-line depreciation for each registered asset."""
    if date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    with get_connection(path) as c:
        assets=[dict(r) for r in c.execute("SELECT * FROM fixed_assets WHERE is_active=1 AND asset_account_code IS NOT NULL ORDER BY asset_name")]
        rows=[]
        for a in assets:
            sched=_asset_schedule(a,date_to)
            if not sched["valid"]:
                rows.append({**a,"status":"بيانات ناقصة","reason":sched["reason"],"period_depreciation":0.0,"accumulated_depreciation":0.0,"net_book_value":float(a.get("acquisition_cost") or 0)})
                continue
            # Period depreciation equals cumulative scheduled depreciation at the
            # period end less the cumulative amount before the first period month.
            # This also makes the final useful-life month absorb rounding cents.
            period_month_start=_month_start(date_from)
            prior_period_day=period_month_start-timedelta(days=1)
            before_period=_asset_schedule(a,prior_period_day.isoformat())
            period=round(max(0.0,float(sched["accumulated"])-float(before_period.get("accumulated",0))),2)
            posted=c.execute("SELECT COALESCE(SUM(depreciation_amount),0) FROM asset_depreciation_runs WHERE asset_id=? AND period_start>=? AND period_end<=?",(a["asset_id"],date_from,date_to)).fetchone()[0]
            acquisition_linked=bool(a.get("acquisition_journal_id"))
            rows.append({**a,"status":"مكتمل البيانات" if acquisition_linked else "قيد الاقتناء غير مربوط",
                "reason":"" if acquisition_linked else "اربط الأصل بقيد اقتناء مرحّل قبل ترحيل الإهلاك",
                "period_depreciation":period,"accumulated_depreciation":sched["accumulated"],
                "net_book_value":sched["net_book_value"],"months_elapsed":sched["months_elapsed"],
                "monthly_depreciation":sched["monthly"],"posted_in_period":round(float(posted or 0),2)})
    linked=[r for r in rows if r.get("status")=="مكتمل البيانات"]
    unlinked=[r for r in rows if r.get("status")=="قيد الاقتناء غير مربوط"]
    return {"date_from":date_from,"date_to":date_to,"rows":rows,
        # Financial totals include only assets tied to a posted acquisition journal.
        "total_period_depreciation":round(sum(r.get("period_depreciation",0) for r in linked),2),
        "total_accumulated_depreciation":round(sum(r.get("accumulated_depreciation",0) for r in linked),2),
        "total_net_book_value":round(sum(r.get("net_book_value",0) for r in linked),2),
        "unlinked_asset_count":len(unlinked),
        "unlinked_asset_cost":round(sum(float(r.get("acquisition_cost") or 0) for r in unlinked),2),
        "estimated_unlinked_depreciation":round(sum(float(r.get("period_depreciation") or 0) for r in unlinked),2),
        "incomplete_count":sum(r.get("status")=="بيانات ناقصة" for r in rows),
        "note":"المجاميع المحاسبية تشمل الأصول المرتبطة بقيود اقتناء مرحلة فقط. الأصول غير المرتبطة تظهر للتنبيه ولا تدخل في مجاميع الإهلاك أو صافي القيمة الدفترية حتى ربط قيد الاقتناء."}


def post_fixed_asset_depreciation_period(period_start, period_end, user_id=None, path=DB_PATH):
    """Post straight-line depreciation for a single calendar month, once per asset."""
    start=_month_start(period_start); end=_month_end(period_end)
    if start!=_month_start(period_end) or start.month!=end.month or start.year!=end.year:
        raise ValueError("يجب تحديد شهر محاسبي واحد كامل لترحيل الإهلاك.")
    posted=[]; skipped=[]
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        assets=[dict(r) for r in c.execute("SELECT * FROM fixed_assets WHERE is_active=1 ORDER BY asset_id")]
        for a in assets:
            if c.execute("SELECT 1 FROM asset_depreciation_runs WHERE asset_id=? AND period_start=? AND period_end=?",(a["asset_id"],start.isoformat(),end.isoformat())).fetchone():
                skipped.append({"asset_id":a["asset_id"],"reason":"تم ترحيل الشهر مسبقاً"}); continue
            sched=_asset_schedule(a,end.isoformat())
            if not a.get("acquisition_journal_id"):
                skipped.append({"asset_id":a["asset_id"],"reason":"قيد اقتناء الأصل غير مربوط؛ راجع القيد الأصلي واربطه أولاً"}); continue
            acquisition=c.execute("SELECT is_posted FROM journal_entries WHERE journal_id=?",(a["acquisition_journal_id"],)).fetchone()
            if not acquisition or not int(acquisition["is_posted"]):
                skipped.append({"asset_id":a["asset_id"],"reason":"قيد اقتناء الأصل غير مرحّل"}); continue
            if not sched["valid"] or not a.get("depreciation_account_code") or not a.get("depreciation_expense_account_code"):
                skipped.append({"asset_id":a["asset_id"],"reason":sched.get("reason") or "حدد حساب مجمع الإهلاك وحساب مصروف الإهلاك"}); continue
            start_date=date.fromisoformat(a.get("depreciation_start_date") or a.get("acquisition_date"))
            if start_date> end or (end.year-start_date.year)*12+end.month-start_date.month >= int(a["useful_life_months"]):
                skipped.append({"asset_id":a["asset_id"],"reason":"خارج العمر الإنتاجي أو لم يبدأ الإهلاك"}); continue
            previous=c.execute("SELECT COALESCE(SUM(depreciation_amount),0) FROM asset_depreciation_runs WHERE asset_id=?",(a["asset_id"],)).fetchone()[0]
            # Calculate only this month's scheduled movement. The final useful-life
            # month takes the exact remaining depreciable balance after prior runs.
            previous_month_end=start-timedelta(days=1)
            prior_schedule=_asset_schedule(a,previous_month_end.isoformat())
            amount=round(float(sched["accumulated"])-float(prior_schedule.get("accumulated",0)),2)
            if amount<=0: skipped.append({"asset_id":a["asset_id"],"reason":"قيمة الإهلاك لهذا الشهر صفر أو سبق استنفاد العمر الإنتاجي"}); continue
            remaining=round(float(a["acquisition_cost"] or 0)-float(a.get("residual_value") or 0)-float(previous or 0),2)
            amount=round(min(amount,remaining),2)
            if amount<=0: skipped.append({"asset_id":a["asset_id"],"reason":"تم استنفاد القيمة القابلة للإهلاك"}); continue
            accum=round(float(previous or 0)+amount,2)
            jid=post_journal(c,end.isoformat(),"ASSET_DEPRECIATION",a["asset_id"],f"إهلاك الأصل {a['asset_name']} عن {start.strftime('%Y-%m')}",
                [(a["depreciation_expense_account_code"],amount,0),(a["depreciation_account_code"],0,amount)],user_id)
            c.execute("INSERT INTO asset_depreciation_runs(asset_id,period_start,period_end,depreciation_amount,accumulated_after,journal_id,created_by) VALUES(?,?,?,?,?,?,?)",
                (a["asset_id"],start.isoformat(),end.isoformat(),amount,accum,jid,user_id))
            audit(c,user_id,"POST_DEPRECIATION","fixed_assets",a["asset_id"],f"period={start};amount={amount};journal={jid}")
            posted.append({"asset_id":a["asset_id"],"asset_name":a["asset_name"],"amount":amount,"journal_id":jid})
    return {"period_start":start.isoformat(),"period_end":end.isoformat(),"posted":posted,"skipped":skipped}


def inventory_valuation_report(date_from=None, date_to=None, path=DB_PATH):
    """Weighted-average stock ledger and movement details as of date_to."""
    if date_from and date_to and date_from>date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    with get_connection(path) as c:
        items=[dict(r) for r in c.execute("SELECT * FROM equipment_inventory ORDER BY equipment_name")]
        result=[]; total_value=0.0; total_qty=0.0; missing_cost=[]; unposted_openings=[]; movement_details=[]
        for item in items:
            opening_date=item.get("opening_date")
            opening_qty=float(item.get("opening_quantity") or 0)
            opening_active=bool(opening_qty) and (date_to is None or (opening_date and opening_date<=date_to))
            qty=opening_qty if opening_active else 0.0
            value=qty*float(item.get("opening_unit_cost") or 0) if opening_active else 0.0
            movements=c.execute("""SELECT * FROM inventory_movements
                WHERE equipment_id=? AND (? IS NULL OR movement_date>=?) AND (? IS NULL OR movement_date<=?)
                ORDER BY movement_date,movement_id""",
                (item["equipment_id"],opening_date,opening_date,date_to,date_to)).fetchall()
            for m in movements:
                if m["movement_type"]=="IN":
                    qty+=float(m["quantity"]); value+=float(m["total_cost"])
                else:
                    qty-=float(m["quantity"]); value-=float(m["total_cost"] or 0)
            qty=round(qty,4); value=round(max(0,value),2)
            avg=round(value/qty,4) if qty>0 else 0
            period_rows=c.execute("""SELECT * FROM inventory_movements WHERE equipment_id=?
                AND (? IS NULL OR movement_date>=?) AND (? IS NULL OR movement_date<=?)
                ORDER BY movement_date,movement_id""",
                (item["equipment_id"],date_from,date_from,date_to,date_to)).fetchall()
            opening_qty=float(item.get("opening_quantity") or 0)
            if opening_qty>0 and item.get("opening_journal_id") and (not date_from or opening_date>=date_from) and (not date_to or opening_date<=date_to):
                movement_details.append({"movement_id":"—","movement_date":opening_date,
                    "equipment_id":item["equipment_id"],"equipment_name":item["equipment_name"],
                    "movement_type":"OPENING","quantity":opening_qty,
                    "unit_cost":float(item.get("opening_unit_cost") or 0),
                    "total_cost":round(opening_qty*float(item.get("opening_unit_cost") or 0),2),
                    "journal_id":item.get("opening_journal_id"),"reference":"رصيد افتتاحي",
                    "notes":"إثبات الرصيد الافتتاحي للمخزون"})
            if qty>0 and avg<=0:
                missing_cost.append(item["equipment_name"])
            if opening_qty>0 and not item.get("opening_journal_id") and (date_to is None or (opening_date and opening_date<=date_to)):
                unposted_openings.append(item["equipment_name"])
            minimum=float(item.get("minimum_quantity") or 0)
            if qty>0 and avg<=0:
                status="تحتاج تكلفة افتتاحية"
            elif opening_qty>0 and not item.get("opening_journal_id") and (date_to is None or (opening_date and opening_date<=date_to)):
                status="رصيد افتتاحي يحتاج ترحيلاً محاسبياً"
            elif minimum>0 and qty<=minimum:
                status="مخزون منخفض"
            else:
                status="متاح"
            total_qty+=qty; total_value+=value
            result.append({"equipment_id":item["equipment_id"],"equipment_name":item["equipment_name"],
                "unit":item.get("unit") or "","quantity":qty,"minimum_quantity":minimum,
                "average_unit_cost":avg,"stock_value":value,"movement_count":len(period_rows),"status":status,
                "condition_status":item.get("condition_status") or "GOOD"})
            for m in period_rows:
                movement_details.append({"movement_id":m["movement_id"],"movement_date":m["movement_date"],
                    "equipment_id":item["equipment_id"],"equipment_name":item["equipment_name"],
                    "movement_type":m["movement_type"],"quantity":float(m["quantity"]),
                    "unit_cost":float(m["unit_cost"]),"total_cost":float(m["total_cost"]),
                    "journal_id":m["journal_id"],"reference":m["reference"],"notes":m["notes"]})
    return {"date_from":date_from,"date_to":date_to,"rows":result,"movements":movement_details,
        "total_quantity":round(total_qty,4),"total_stock_value":round(total_value,2),
        "items_missing_cost":missing_cost,"items_with_unposted_opening":unposted_openings,
        "note":"التقييم بطريقة متوسط التكلفة المرجح. الأصناف ذات تكلفة ناقصة أو رصيد افتتاحي غير مرحل تظهر بحالة واضحة، ولا تُعامل قيمتها على أنها معتمدة محاسبياً."}


def add_inventory_item(data, user_id=None, path=DB_PATH):
    """Create an item master only. Opening stock is entered through a separate journalled action."""
    name=str(data.get("equipment_name") or "").strip()
    unit=str(data.get("unit") or "قطعة").strip() or "قطعة"
    condition=str(data.get("condition_status") or "GOOD").strip().upper()
    minimum=round(float(data.get("minimum_quantity") or 0),4)
    if not name: raise ValueError("اسم الصنف مطلوب.")
    if minimum<0: raise ValueError("حد التنبيه لا يمكن أن يكون سالباً.")
    if condition not in {"GOOD","NEEDS_REPAIR","DAMAGED"}: raise ValueError("حالة الصنف غير صحيحة.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM equipment_inventory WHERE equipment_name=? COLLATE NOCASE",(name,)).fetchone():
            raise ValueError("هذا الصنف مسجل من قبل. اختره من القائمة بدلاً من تكراره.")
        cur=c.execute("""INSERT INTO equipment_inventory(equipment_name,quantity,unit,condition_status,notes,
            opening_quantity,opening_unit_cost,opening_date,minimum_quantity,inventory_account_code,issue_expense_account_code)
            VALUES(?,0,?,?,?,0,0,?,?,'1300','5200')""",
            (name,unit,condition,str(data.get("notes") or ""),None,minimum))
        audit(c,user_id,"CREATE","equipment_inventory",cur.lastrowid,f"item={name};unit={unit};min={minimum}")
        return int(cur.lastrowid)


def post_inventory_opening_balance(equipment_id, opening_date, quantity, unit_cost, user_id=None, path=DB_PATH):
    """Post the verified stock count once: Dr inventory / Cr opening-balance clearing."""
    equipment_id=int(equipment_id or 0); quantity=round(float(quantity or 0),4); unit_cost=round(float(unit_cost or 0),4)
    try:
        if date.fromisoformat(str(opening_date)).isoformat()!=str(opening_date): raise ValueError
    except Exception: raise ValueError("تاريخ الرصيد الافتتاحي غير صحيح؛ استخدم YYYY-MM-DD.")
    if equipment_id<=0 or quantity<=0 or unit_cost<=0: raise ValueError("الصنف والكمية والتكلفة الافتتاحية مطلوبة ويجب أن تكون موجبة.")
    total=round(quantity*unit_cost,2)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        item=c.execute("SELECT * FROM equipment_inventory WHERE equipment_id=?",(equipment_id,)).fetchone()
        if not item: raise ValueError("الصنف غير موجود.")
        if item["opening_journal_id"]:
            raise ValueError("تم ترحيل الرصيد الافتتاحي لهذا الصنف من قبل. استخدم حركة إضافة أو تسوية جرد.")
        if c.execute("SELECT 1 FROM inventory_movements WHERE equipment_id=? LIMIT 1",(equipment_id,)).fetchone():
            raise ValueError("لا يمكن إنشاء رصيد افتتاحي بعد وجود حركات. استخدم حركة وارد أو تسوية جرد معتمدة.")
        inv_code=item["inventory_account_code"] or "1300"
        if not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND is_active=1",(inv_code,)).fetchone():
            raise ValueError("حساب المخزون غير موجود أو غير نشط.")
        if not c.execute("SELECT 1 FROM accounts WHERE account_code='3090' AND is_active=1").fetchone():
            raise ValueError("حساب تسوية الأرصدة الافتتاحية غير موجود.")
        jid=post_journal(c,str(opening_date),"INVENTORY_OPENING",equipment_id,
            f"إثبات رصيد افتتاحي للمخزون: {item['equipment_name']}",
            [(inv_code,total,0),("3090",0,total)],user_id)
        c.execute("""UPDATE equipment_inventory SET opening_quantity=?,opening_unit_cost=?,opening_date=?,
            quantity=?,opening_journal_id=? WHERE equipment_id=?""",
            (quantity,unit_cost,str(opening_date),quantity,jid,equipment_id))
        audit(c,user_id,"POST_OPENING","equipment_inventory",equipment_id,f"qty={quantity};unit_cost={unit_cost};amount={total};journal={jid}")
        return {"equipment_id":equipment_id,"journal_id":jid,"quantity":quantity,"unit_cost":unit_cost,"total_cost":total}


def add_inventory_movement(data, user_id=None, path=DB_PATH):
    """Record a receipt or issue, post the balanced journal, and update the weighted-average stock ledger."""
    equipment_id=int(data.get("equipment_id") or 0); kind=str(data.get("movement_type") or "").upper()
    movement_date=str(data.get("movement_date") or ""); quantity=round(float(data.get("quantity") or 0),4)
    if kind not in {"IN","OUT"} or equipment_id<=0 or quantity<=0: raise ValueError("نوع الحركة والصنف والكمية مطلوبة.")
    try:
        if date.fromisoformat(movement_date).isoformat()!=movement_date: raise ValueError
    except Exception: raise ValueError("تاريخ حركة المخزون غير صحيح؛ استخدم YYYY-MM-DD.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        item=c.execute("SELECT * FROM equipment_inventory WHERE equipment_id=?",(equipment_id,)).fetchone()
        if not item: raise ValueError("الصنف غير موجود في سجل المخزون.")
        if float(item["opening_quantity"] or 0)>0 and item["opening_date"] and movement_date<item["opening_date"]:
            raise ValueError("تاريخ الحركة لا يجوز أن يسبق تاريخ رصيد المخزون الافتتاحي.")
        if float(item["opening_quantity"] or 0)>0 and not item["opening_journal_id"]:
            raise ValueError("يوجد رصيد افتتاحي غير مرحّل لهذا الصنف. سجّل كميته وتكلفته ورحّل قيده أولاً قبل أي وارد أو صرف.")
        # A backdated movement can change the weighted-average cost of later issues.
        # Recalculate those issues atomically; never rewrite journals inside a closed period.
        affected=c.execute("""SELECT m.movement_id,m.movement_date,m.journal_id
            FROM inventory_movements m WHERE m.equipment_id=? AND m.movement_date>=?
            ORDER BY m.movement_date,m.movement_id""",(equipment_id,movement_date)).fetchall()
        for old in affected:
            closed=c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",
                (old['movement_date'],old['movement_date'])).fetchone()
            if closed:
                raise ValueError(f"الحركة التاريخية ستؤثر على حركة مخزون داخل فترة مغلقة بتاريخ {old['movement_date']}. افتح الفترة بصلاحية معتمدة قبل التصحيح.")
        acct=item["inventory_account_code"] or "1300"
        opening_qty=float(item["opening_quantity"] or 0) if (item["opening_date"] and item["opening_date"]<=movement_date) else 0.0
        opening_value=opening_qty*float(item["opening_unit_cost"] or 0)
        prior=c.execute("SELECT * FROM inventory_movements WHERE equipment_id=? AND movement_date<=? ORDER BY movement_date,movement_id",(equipment_id,movement_date)).fetchall()
        qty=opening_qty; value=opening_value
        for m in prior:
            if m["movement_type"]=="IN": qty+=float(m["quantity"]); value+=float(m["total_cost"])
            else: qty-=float(m["quantity"]); value-=float(m["total_cost"] or 0)
        if kind=="IN":
            unit_cost=round(float(data.get("unit_cost") or 0),4)
            if unit_cost<=0: raise ValueError("تكلفة الوحدة مطلوبة عند إضافة كمية للمخزون.")
            total=round(quantity*unit_cost,2); source=str(data.get("source_account_code") or "101")
            source_row=c.execute("SELECT account_type FROM accounts WHERE account_code=? AND is_active=1",(source,)).fetchone()
            if not source_row or source_row["account_type"] not in {"ASSET","LIABILITY"}:
                raise ValueError("الحساب المقابل للشراء يجب أن يكون صندوقاً أو بنكاً أو فودافون كاش أو حساب مورد دائن.")
            lines=[(acct,total,0),(source,0,total)]; expense_code=None
        else:
            if qty<=0 or value<=0:
                raise ValueError("لا يمكن صرف صنف بلا رصيد مُقيّم. سجل الرصيد الافتتاحي أو تكلفة الوارد أولاً.")
            if quantity>qty+0.0001: raise ValueError(f"الكمية المطلوبة للصرف أكبر من المتاح ({qty:,.4f}).")
            unit_cost=round(value/qty,4); total=round(unit_cost*quantity,2)
            expense_code=str(data.get("expense_account_code") or item["issue_expense_account_code"] or "5200")
            if not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND account_type='EXPENSE' AND is_active=1",(expense_code,)).fetchone():
                raise ValueError("حساب المصروف المختار غير صالح.")
            lines=[(expense_code,total,0),(acct,0,total)]; source=None
        jid=post_journal(c,movement_date,"INVENTORY_"+kind,None,
            str(data.get("description") or (("إضافة كمية للمخزون: " if kind=="IN" else "صرف من المخزون: ")+item["equipment_name"])),lines,user_id)
        cur=c.execute("""INSERT INTO inventory_movements(equipment_id,movement_date,movement_type,quantity,unit_cost,total_cost,
            source_account_code,expense_account_code,reference,notes,journal_id,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (equipment_id,movement_date,kind,quantity,unit_cost,total,source,expense_code,data.get("reference"),data.get("notes"),jid,user_id))
        # Rebuild the dated weighted-average ledger from the opening balance onward.
        # Later OUT journal lines are adjusted in-place only in open periods, with audit entries.
        opening_active=bool(item["opening_date"])
        q_now=float(item["opening_quantity"] or 0) if opening_active else 0.0
        v_now=q_now*float(item["opening_unit_cost"] or 0) if opening_active else 0.0
        ledger=c.execute("SELECT * FROM inventory_movements WHERE equipment_id=? ORDER BY movement_date,movement_id",(equipment_id,)).fetchall()
        revalued=[]
        for movement in ledger:
            mq=float(movement["quantity"])
            if movement["movement_type"]=="IN":
                q_now+=mq; v_now+=float(movement["total_cost"])
                continue
            if q_now+0.0001<mq or q_now<=0 or v_now<=0:
                raise ValueError(f"الحركة رقم {movement['movement_id']} ستؤدي إلى رصيد مخزون سالب بعد إدخال الحركة بأثر رجعي؛ لم يتم حفظ أي تغيير.")
            new_unit=round(v_now/q_now,4)
            new_total=round(new_unit*mq,2)
            old_total=round(float(movement["total_cost"] or 0),2)
            if abs(new_total-old_total)>=0.01:
                journal=c.execute("SELECT transaction_type,is_posted FROM journal_entries WHERE journal_id=?",(movement["journal_id"],)).fetchone()
                if not journal or journal["transaction_type"]!="INVENTORY_OUT" or not journal["is_posted"]:
                    raise ValueError(f"قيد صرف المخزون رقم {movement['journal_id']} غير صالح لإعادة التقييم؛ أوقفنا العملية دون حفظ.")
                lines=c.execute("SELECT line_id,account_code,debit,credit FROM journal_lines WHERE journal_id=?",(movement["journal_id"],)).fetchall()
                expense_line=next((x for x in lines if x["account_code"]==movement["expense_account_code"] and float(x["debit"])>0),None)
                inventory_line=next((x for x in lines if x["account_code"]==(item["inventory_account_code"] or "1300") and float(x["credit"])>0),None)
                if len(lines)!=2 or not expense_line or not inventory_line:
                    raise ValueError(f"قيد صرف المخزون رقم {movement['journal_id']} لا يطابق بنية القيد المتوقعة؛ لم يتم حفظ العملية.")
                c.execute("UPDATE journal_lines SET debit=? WHERE line_id=?",(new_total,expense_line["line_id"]))
                c.execute("UPDATE journal_lines SET credit=? WHERE line_id=?",(new_total,inventory_line["line_id"]))
                c.execute("UPDATE inventory_movements SET unit_cost=?,total_cost=? WHERE movement_id=?",(new_unit,new_total,movement["movement_id"]))
                audit(c,user_id,"REVALUE_BACKDATED_INVENTORY_ISSUE","inventory_movements",movement["movement_id"],
                    f"movement_date={movement['movement_date']};old_total={old_total};new_total={new_total};journal={movement['journal_id']};trigger_movement={cur.lastrowid}")
                revalued.append({"movement_id":movement["movement_id"],"journal_id":movement["journal_id"],"old_total":old_total,"new_total":new_total})
            q_now-=mq; v_now-=new_total
            if abs(v_now)<0.01: v_now=0.0
        # Current quantity is derived from the full dated ledger, including future-dated entries only
        # when their date has arrived; historical valuation remains queryable independently.
        today=date.today().isoformat()
        q_today=float(item["opening_quantity"] or 0) if (item["opening_date"] and item["opening_date"]<=today) else 0.0
        for mm in ledger:
            if mm["movement_date"]<=today:
                q_today += float(mm["quantity"]) if mm["movement_type"]=="IN" else -float(mm["quantity"])
        c.execute("UPDATE equipment_inventory SET quantity=? WHERE equipment_id=?",(round(q_today,4),equipment_id))
        audit(c,user_id,"CREATE","inventory_movements",cur.lastrowid,f"{kind};qty={quantity};cost={total};journal={jid};revalued_later_issues={len(revalued)}")
        return {"movement_id":cur.lastrowid,"journal_id":jid,"total_cost":total,"unit_cost":unit_cost,
            "quantity_after":round(q_today,4),"revalued_later_issues":revalued}


def register_vat_document(data, user_id=None, path=DB_PATH):
    """Attach VAT to an existing gross revenue/expense and reclassify tax in the ledger.

    The source transaction is assumed to have been recorded inclusive of VAT; this routine
    does not create a second cash movement or a second gross revenue/expense.
    """
    source_type=str(data.get("source_type") or "").upper(); source_id=int(data.get("source_id") or 0)
    if source_type not in {"REVENUE","EXPENSE"} or source_id<=0: raise ValueError("حدد مصدر المستند الضريبي.")
    tax_date=str(data.get("tax_date") or "")
    try:
        if date.fromisoformat(tax_date).isoformat()!=tax_date: raise ValueError
    except Exception: raise ValueError("تاريخ المستند الضريبي غير صحيح.")
    taxable=round(float(data.get("taxable_amount") or 0),2); tax=round(float(data.get("tax_amount") or 0),2)
    rate=round(float(data.get("tax_rate") or 0),4); total=round(float(data.get("total_amount") or taxable+tax),2)
    if taxable<=0 or tax<0 or rate<0 or rate>100 or abs(taxable+tax-total)>0.02: raise ValueError("قيم الفاتورة والضريبة غير متطابقة.")
    expected=round(taxable*rate/100,2)
    if abs(expected-tax)>0.02: raise ValueError(f"الضريبة لا تطابق النسبة المدخلة؛ المتوقع {expected:.2f} جنيه.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if source_type=="REVENUE":
            src=c.execute("SELECT total_amount,revenue_account_code,customer_name FROM revenues WHERE revenue_id=?",(source_id,)).fetchone()
            tax_type="OUTPUT"
        else:
            src=c.execute("SELECT amount,expense_account_code,supplier_id FROM expenses WHERE expense_id=?",(source_id,)).fetchone()
            tax_type="INPUT"
        if not src: raise ValueError("العملية الأصلية غير موجودة.")
        source_journal=c.execute("""SELECT journal_id FROM journal_entries
            WHERE transaction_type=? AND reference_id=? AND is_posted=1
            ORDER BY journal_id DESC LIMIT 1""",(source_type,source_id)).fetchone()
        if not source_journal:
            raise ValueError("لا يمكن تسجيل المستند الضريبي قبل ترحيل العملية الأصلية إلى دفتر اليومية الموحد.")
        src_amount=float(src["total_amount"] if source_type=="REVENUE" else src["amount"])
        if abs(src_amount-total)>0.02: raise ValueError(f"إجمالي المستند ({total:.2f}) يجب أن يطابق إجمالي العملية المسجلة ({src_amount:.2f}) لتجنب ازدواجية الإيراد أو المصروف.")
        if c.execute("SELECT 1 FROM vat_documents WHERE source_type=? AND source_id=?",(source_type,source_id)).fetchone(): raise ValueError("تم تسجيل الضريبة لهذه العملية من قبل.")
        tax_account="218" if tax_type=="OUTPUT" else "219"
        source_account=str(src["revenue_account_code"] if source_type=="REVENUE" else src["expense_account_code"])
        if tax_type=="OUTPUT": lines=[(source_account,tax,0),(tax_account,0,tax)]
        else: lines=[(tax_account,tax,0),(source_account,0,tax)]
        jid=post_journal(c,tax_date,"VAT_RECLASSIFICATION",source_id,f"إعادة تصنيف ضريبة {('مخرجات' if tax_type=='OUTPUT' else 'مدخلات')} للمستند {data.get('invoice_number') or source_id}",lines,user_id)
        cur=c.execute("INSERT INTO vat_documents(tax_date,tax_type,source_type,source_id,invoice_number,party_name,tax_number,taxable_amount,tax_rate,tax_amount,total_amount,journal_id,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (tax_date,tax_type,source_type,source_id,data.get("invoice_number"),data.get("party_name"),data.get("tax_number"),taxable,rate,tax,total,jid,user_id))
        audit(c,user_id,"CREATE","vat_documents",cur.lastrowid,f"{tax_type};source={source_type}:{source_id};tax={tax};journal={jid}")
        return {"vat_document_id":cur.lastrowid,"journal_id":jid,"tax_type":tax_type,"tax_amount":tax}


def vat_summary_report(date_from, date_to, path=DB_PATH):
    if date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    with get_connection(path) as c:
        rows=[dict(r) for r in c.execute("SELECT * FROM vat_documents WHERE tax_date BETWEEN ? AND ? ORDER BY tax_date,vat_document_id",(date_from,date_to))]
    output=sum(r["tax_amount"] for r in rows if r["tax_type"]=="OUTPUT")
    input_tax=sum(r["tax_amount"] for r in rows if r["tax_type"]=="INPUT")
    return {"date_from":date_from,"date_to":date_to,"rows":rows,"output_tax":round(output,2),"input_tax":round(input_tax,2),"net_tax_payable":round(output-input_tax,2),
        "note":"يعرض هذا التقرير المستندات الضريبية المسجلة فقط. عدم وجود مستندات لا يعني عدم وجود التزام ضريبي؛ يلزم استكمال التسجيلات ومراجعة موقف التسجيل الضريبي للأكاديمية."}


def import_bank_statement_csv(csv_path, bank_account_code, user_id=None, path=DB_PATH):
    """Import bank statement CSV. Required headers: date, description, amount; optional reference,direction."""
    bank=str(bank_account_code)
    with get_connection(path) as c:
        acct=c.execute("SELECT account_type FROM accounts WHERE account_code=? AND is_active=1",(bank,)).fetchone()
    if not acct or acct["account_type"]!="ASSET" or bank in {"101","104"}: raise ValueError("اختر حساب بنك نشطاً صالحاً لمطابقة كشف البنك.")
    import hashlib
    inserted=0; skipped=0
    with open(csv_path,"r",encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames: raise ValueError("ملف CSV فارغ أو بلا عناوين أعمدة.")
        norm={str(x).strip().lower():x for x in reader.fieldnames}
        date_col=norm.get("date") or norm.get("التاريخ")
        desc_col=norm.get("description") or norm.get("البيان")
        amount_col=norm.get("amount") or norm.get("المبلغ")
        ref_col=norm.get("reference") or norm.get("المرجع")
        dir_col=norm.get("direction") or norm.get("الاتجاه")
        if not date_col or not desc_col or not amount_col: raise ValueError("الأعمدة المطلوبة: date, description, amount (أو: التاريخ، البيان، المبلغ).")
        with get_connection(path) as c:
            c.execute("BEGIN IMMEDIATE")
            for row in reader:
                raw_date=str(row.get(date_col) or "").strip()
                parsed=None
                for fmt in ("%Y-%m-%d","%d/%m/%Y","%d-%m-%Y"):
                    try: parsed=datetime.strptime(raw_date,fmt).date().isoformat(); break
                    except ValueError: pass
                if not parsed: raise ValueError(f"تاريخ غير صالح في كشف البنك: {raw_date}")
                desc=str(row.get(desc_col) or "كشف بنك").strip()
                ref=str(row.get(ref_col) or "").strip() if ref_col else ""
                amount=round(float(str(row.get(amount_col) or "0").replace(",","").strip()),2)
                direction=str(row.get(dir_col) or "").strip().upper() if dir_col else ""
                if amount==0: continue
                if direction in {"DEBIT","مدين","OUT","خصم"}: amount=-abs(amount)
                elif direction in {"CREDIT","دائن","IN","إضافة"}: amount=abs(amount)
                raw=f"{bank}|{parsed}|{desc}|{ref}|{amount:.2f}"
                key=hashlib.sha256(raw.encode("utf-8")).hexdigest()
                cur=c.execute("INSERT OR IGNORE INTO bank_statement_lines(bank_account_code,statement_date,description,reference,signed_amount,import_hash,notes) VALUES(?,?,?,?,?,?,?)",
                    (bank,parsed,desc,ref,amount,key,"استيراد CSV"))
                if cur.rowcount: inserted+=1
                else: skipped+=1
    return {"inserted":inserted,"skipped_duplicates":skipped}


def bank_reconciliation_report(bank_account_code, date_from, date_to, path=DB_PATH):
    if date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    bank=str(bank_account_code)
    with get_connection(path) as c:
        acct=c.execute("SELECT account_name FROM accounts WHERE account_code=? AND is_active=1",(bank,)).fetchone()
        if not acct: raise ValueError("حساب البنك غير موجود أو موقوف.")
        # Exact automatic matching is conservative: only a unique date+amount candidate is linked.
        statements=[dict(r) for r in c.execute("SELECT * FROM bank_statement_lines WHERE bank_account_code=? AND statement_date BETWEEN ? AND ? ORDER BY statement_date,statement_line_id",(bank,date_from,date_to))]
        book=[dict(r) for r in c.execute("""SELECT j.journal_id,j.journal_date,j.description,
            ROUND(SUM(l.debit-l.credit),2) signed_amount
            FROM journal_entries j JOIN journal_lines l USING(journal_id)
            WHERE j.is_posted=1 AND l.account_code=? AND j.journal_date BETWEEN ? AND ?
            GROUP BY j.journal_id,j.journal_date,j.description ORDER BY j.journal_date,j.journal_id""",(bank,date_from,date_to))]
        for st in statements:
            if st.get("matched_journal_id"): continue
            cand=[b for b in book if b["journal_id"] not in {x.get("matched_journal_id") for x in statements if x.get("matched_journal_id")} and b["journal_date"]==st["statement_date"] and abs(float(b["signed_amount"])-float(st["signed_amount"]))<0.011]
            if len(cand)==1:
                c.execute("UPDATE bank_statement_lines SET matched_journal_id=? WHERE statement_line_id=?",(cand[0]["journal_id"],st["statement_line_id"]))
                st["matched_journal_id"]=cand[0]["journal_id"]
        matched_ids={int(r["matched_journal_id"]) for r in statements if r.get("matched_journal_id")}
        book_by_id={int(r["journal_id"]):r for r in book}
        for st in statements:
            st["status"]="مطابق" if st.get("matched_journal_id") in book_by_id else "غير مطابق"
        unmatched_book=[r for r in book if int(r["journal_id"]) not in matched_ids]
    stmt_total=round(sum(float(r["signed_amount"]) for r in statements),2)
    book_total=round(sum(float(r["signed_amount"]) for r in book),2)
    return {"bank_account_code":bank,"bank_account_name":acct["account_name"],"date_from":date_from,"date_to":date_to,
        "statement_rows":statements,"book_rows":book,"unmatched_statement": [r for r in statements if r["status"]!="مطابق"],
        "unmatched_book":unmatched_book,"statement_total":stmt_total,"book_total":book_total,
        "difference":round(stmt_total-book_total,2),"matched_count":sum(r["status"]=="مطابق" for r in statements),
        "note":"المطابقة التلقائية تطابق التاريخ والمبلغ فقط عند وجود مرشح وحيد؛ البنود المتبقية تحتاج مراجعة يدوية للمرجع والبيان."}


def match_bank_statement_line(statement_line_id, journal_id, path=DB_PATH):
    """Manually match one imported bank statement line to a posted journal entry after exact amount validation."""
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        st=c.execute("SELECT * FROM bank_statement_lines WHERE statement_line_id=?",(int(statement_line_id),)).fetchone()
        j=c.execute("""SELECT j.journal_id,j.journal_date,ROUND(SUM(l.debit-l.credit),2) signed_amount
            FROM journal_entries j JOIN journal_lines l USING(journal_id)
            WHERE j.journal_id=? AND j.is_posted=1 AND l.account_code=? GROUP BY j.journal_id,j.journal_date""",
            (int(journal_id),st["bank_account_code"] if st else "")).fetchone()
        if not st or not j: raise ValueError("حركة كشف البنك أو قيد اليومية غير موجود.")
        if abs(float(st["signed_amount"])-float(j["signed_amount"]))>0.009:
            raise ValueError("مبلغ كشف البنك لا يطابق صافي حركة الحساب البنكي في القيد.")
        if st["matched_journal_id"] and int(st["matched_journal_id"])!=int(journal_id):
            raise ValueError("حركة كشف البنك مرتبطة بقيد آخر بالفعل.")
        already=c.execute("SELECT statement_line_id FROM bank_statement_lines WHERE matched_journal_id=? AND statement_line_id<>? LIMIT 1",(int(journal_id),int(statement_line_id))).fetchone()
        if already:
            raise ValueError("قيد اليومية مرتبط بحركة كشف بنك أخرى بالفعل؛ لا يمكن مطابقته مرتين.")
        c.execute("UPDATE bank_statement_lines SET matched_journal_id=? WHERE statement_line_id=?",(int(journal_id),int(statement_line_id)))
        return True


def accounts_payable_aging_report(as_of_date, party_type=None, path=DB_PATH):
    """Age outstanding supplier/creditor PARTY_CREDIT invoices after allocating payments FIFO."""
    allowed={None,"SUPPLIER","OTHER","BOARD_MEMBER"}
    if party_type not in allowed: raise ValueError("نوع الطرف غير صحيح.")
    target=date.fromisoformat(as_of_date)
    buckets={"غير مستحق":0.0,"1-30 يومًا":0.0,"31-60 يومًا":0.0,"61-90 يومًا":0.0,"أكثر من 90 يومًا":0.0}
    result=[]
    with get_connection(path) as c:
        parties=c.execute("SELECT p.party_account_id,p.party_name,p.party_type,p.account_code FROM party_accounts p WHERE (? IS NULL OR p.party_type=?) ORDER BY p.party_name",(party_type,party_type)).fetchall()
        for p in parties:
            tx=[dict(r) for r in c.execute("""SELECT transaction_date,COALESCE(due_date,transaction_date) due_date,transaction_kind,amount
                FROM party_transactions t JOIN journal_entries j USING(journal_id)
                WHERE party_account_id=? AND j.is_posted=1 AND transaction_date<=? AND transaction_kind IN ('PARTY_CREDIT','PAYMENT')
                ORDER BY transaction_date,party_transaction_id""",(p["party_account_id"],as_of_date))]
            invoices=[]
            for t in tx:
                if t["transaction_kind"]=="PARTY_CREDIT": invoices.append({"due_date":t["due_date"],"remaining":float(t["amount"])})
                else:
                    remaining=float(t["amount"])
                    for inv in invoices:
                        applied=min(inv["remaining"],remaining); inv["remaining"]-=applied; remaining-=applied
                        if remaining<=0.009: break
            pb={k:0.0 for k in buckets}
            for inv in invoices:
                if inv["remaining"]<=0.009: continue
                overdue=(target-date.fromisoformat(inv["due_date"])).days
                key="غير مستحق" if overdue<=0 else "1-30 يومًا" if overdue<=30 else "31-60 يومًا" if overdue<=60 else "61-90 يومًا" if overdue<=90 else "أكثر من 90 يومًا"
                pb[key]+=inv["remaining"]
            balance=round(sum(pb.values()),2)
            if balance>0.009:
                item={"party_account_id":p["party_account_id"],"party_name":p["party_name"],"party_type":p["party_type"],"account_code":p["account_code"],**{k:round(v,2) for k,v in pb.items()},"total_due":balance}
                result.append(item)
                for k,v in pb.items(): buckets[k]+=v
    return {"as_of_date":as_of_date,"rows":result,"totals":{k:round(v,2) for k,v in buckets.items()},"total_due":round(sum(buckets.values()),2),
        "note":"يعتمد التقرير على معاملات PARTY_CREDIT والمدفوعات المسجلة في حسابات الأطراف. المشتريات المسددة فوراً لا تظهر كدائنين. يتم توزيع المدفوعات على أقدم استحقاق أولاً."}


def create_backup(path=DB_PATH):
    """Create and verify an atomic SQLite backup before exposing its path."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp=datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    target=BACKUP_DIR/f"OarSailPro_{stamp}.sqlite"
    temporary=target.with_suffix(".sqlite.tmp")
    try:
        with get_connection(path) as src:
            dst=sqlite3.connect(temporary)
            try:
                src.backup(dst)
                check=dst.execute("PRAGMA integrity_check").fetchone()[0]
                if check != "ok":
                    raise sqlite3.DatabaseError(f"Backup integrity check failed: {check}")
            finally:
                dst.close()
        temporary.replace(target)
        return target
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except Exception:
            pass
        raise

def list_backups(directory=None):
    """Return newest AcademyOSL backup files; never modify them."""
    folder=Path(directory) if directory is not None else BACKUP_DIR
    if not folder.exists():
        return []
    return sorted((p for p in folder.glob("OarSailPro_*.sqlite") if p.is_file()),
                  key=lambda p:p.stat().st_mtime, reverse=True)


def verify_backup(path):
    """Verify that a selected backup is a readable SQLite database."""
    candidate=Path(path)
    if not candidate.is_file():
        raise FileNotFoundError("ملف النسخة الاحتياطية غير موجود.")
    with closing(sqlite3.connect(f"file:{candidate.resolve().as_posix()}?mode=ro", uri=True)) as c:
        result=c.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise sqlite3.DatabaseError(f"فشل فحص سلامة النسخة: {result}")
        tables=c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
    return {"integrity":"ok","table_count":tables,"size_bytes":candidate.stat().st_size}


def export_verified_backup(source_path, destination_path):
    """Copy a verified backup to an external location and verify byte identity."""
    source=Path(source_path); destination=Path(destination_path)
    if not source.is_file(): raise FileNotFoundError("ملف النسخة الاحتياطية غير موجود.")
    if source.resolve()==destination.resolve(): raise ValueError("اختر مكانًا خارجيًا مختلفًا عن مكان النسخة الأصلية.")
    verify_backup(source)
    if destination.exists(): raise FileExistsError("الملف المحدد موجود بالفعل؛ اختر اسمًا آخر.")
    destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(source,destination)
    try:
        verify_backup(destination)
        def digest(path):
            h=hashlib.sha256()
            with open(path,"rb") as f:
                for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
            return h.hexdigest()
        source_hash=digest(source); destination_hash=digest(destination)
        if source_hash!=destination_hash: raise sqlite3.DatabaseError("فشل تطابق بصمة النسخة المنسوخة مع النسخة الأصلية.")
        return {"path":destination,"sha256":destination_hash,"size_bytes":destination.stat().st_size}
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def prune_backups(keep=30, directory=None):
    """Keep the newest N verified backup files; delete only older backup files."""
    if int(keep) < 1:
        raise ValueError("يجب الاحتفاظ بنسخة واحدة على الأقل.")
    files=list_backups(directory)
    removed=[]
    for old in files[int(keep):]:
        old.unlink()
        removed.append(old)
    return removed


def create_restore_candidate(backup_path, live_path=DB_PATH):
    """Prepare a verified restore candidate without replacing the live database."""
    info=verify_backup(backup_path)
    live=Path(live_path)
    candidate=live.with_name(live.stem+"_RESTORE_REVIEW"+live.suffix)
    if candidate.exists():
        candidate=candidate.with_name(candidate.stem+"_"+datetime.now().strftime("%Y%m%d_%H%M%S")+candidate.suffix)
    with closing(sqlite3.connect(f"file:{Path(backup_path).resolve().as_posix()}?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(candidate)) as dst:
            src.backup(dst)
            check=dst.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok":
                dst.close()
                candidate.unlink(missing_ok=True)
                raise sqlite3.DatabaseError(f"فشل فحص نسخة الاستعادة: {check}")
    return candidate, info


def account_statement_report(account_code, date_from=None, date_to=None, path=DB_PATH):
    """Return a posted-only account statement with correct natural-side running balance.

    Debit-normal accounts: ASSET, EXPENSE, CONTRA_REVENUE.
    Credit-normal accounts: LIABILITY, EQUITY, REVENUE.
    The opening balance includes all posted entries strictly before date_from.
    """
    if date_from and date_to and date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    for value in (date_from, date_to):
        if value:
            try:
                datetime.strptime(str(value), "%Y-%m-%d")
            except ValueError as exc:
                raise ValueError("صيغة التاريخ يجب أن تكون YYYY-MM-DD.") from exc
    with get_connection(path) as c:
        account = c.execute(
            "SELECT account_code,account_name,account_type FROM accounts WHERE account_code=?",
            (str(account_code),)
        ).fetchone()
        if not account:
            raise ValueError("الحساب المحدد غير موجود.")
        account = dict(account)
        debit_normal = account["account_type"] in ("ASSET", "EXPENSE", "CONTRA_REVENUE")
        if date_from:
            opening_row = c.execute("""
                SELECT COALESCE(SUM(l.debit),0) debit, COALESCE(SUM(l.credit),0) credit
                FROM journal_lines l JOIN journal_entries j USING(journal_id)
                WHERE l.account_code=? AND j.is_posted=1 AND j.journal_date < ?
            """, (str(account_code), date_from)).fetchone()
            opening_debit = float(opening_row["debit"] or 0)
            opening_credit = float(opening_row["credit"] or 0)
        else:
            opening_debit = opening_credit = 0.0
        opening_balance = opening_debit-opening_credit if debit_normal else opening_credit-opening_debit
        sql = """SELECT j.journal_id,j.journal_date,j.description,l.debit,l.credit
                 FROM journal_lines l JOIN journal_entries j USING(journal_id)
                 WHERE l.account_code=? AND j.is_posted=1
                   AND (? IS NULL OR j.journal_date>=?)
                   AND (? IS NULL OR j.journal_date<=?)
                 ORDER BY j.journal_date,j.journal_id,l.line_id"""
        rows = [dict(r) for r in c.execute(sql, (str(account_code), date_from, date_from, date_to, date_to)).fetchall()]
    balance = float(opening_balance)
    for row in rows:
        movement = float(row["debit"] or 0)-float(row["credit"] or 0)
        balance += movement if debit_normal else -movement
        row["running_balance"] = round(balance, 2)
        row["running_side"] = ("مدين" if balance > 0 else "دائن" if balance < 0 else "متزن")
        row["running_balance_abs"] = round(abs(balance), 2)
    opening_side = ("مدين" if opening_balance > 0 else "دائن" if opening_balance < 0 else "متزن")
    closing_side = ("مدين" if balance > 0 else "دائن" if balance < 0 else "متزن")
    return {
        "account": account,
        "normal_side": "مدين" if debit_normal else "دائن",
        "opening_side_actual": opening_side,
        "opening_balance_abs": round(abs(opening_balance), 2),
        "closing_side_actual": closing_side,
        "closing_balance_abs": round(abs(balance), 2),
        "date_from": date_from, "date_to": date_to,
        "opening_debit": round(opening_debit, 2),
        "opening_credit": round(opening_credit, 2),
        "opening_balance": round(opening_balance, 2),
        "rows": rows,
        "total_debit": round(sum(float(r["debit"] or 0) for r in rows), 2),
        "total_credit": round(sum(float(r["credit"] or 0) for r in rows), 2),
        "closing_balance": round(balance, 2),
    }


def trial_balance(path=DB_PATH, date_from=None, date_to=None):
    """Return posted-only trial-balance movements for a validated date range."""
    for value in (date_from, date_to):
        if value:
            try:
                if datetime.strptime(str(value), "%Y-%m-%d").date().isoformat() != str(value):
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise ValueError("صيغة التاريخ يجب أن تكون YYYY-MM-DD.") from exc
    if date_from and date_to and date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    with get_connection(path) as c:
        join_conditions=["j.journal_id=l.journal_id","j.is_posted=1"]
        params=[]
        if date_from:
            join_conditions.append("j.journal_date>=?")
            params.append(date_from)
        if date_to:
            join_conditions.append("j.journal_date<=?")
            params.append(date_to)
        sql="""SELECT a.account_code,a.account_name,a.account_type,
        COALESCE(SUM(CASE WHEN j.journal_id IS NOT NULL THEN l.debit ELSE 0 END),0) debit,
        COALESCE(SUM(CASE WHEN j.journal_id IS NOT NULL THEN l.credit ELSE 0 END),0) credit
        FROM accounts a LEFT JOIN journal_lines l ON l.account_code=a.account_code
        LEFT JOIN journal_entries j ON """+" AND ".join(join_conditions)+"""
        GROUP BY a.account_code,a.account_name,a.account_type ORDER BY a.account_code"""
        rows=c.execute(sql,params).fetchall()
        return [dict(r) for r in rows]



def trial_balance_detailed(path=DB_PATH, date_from=None, date_to=None):
    """Return one independent opening/movement/closing line for every chart account.

    The report is posted-journal-only. Opening balances include every posted entry
    before date_from; period movements cover the selected inclusive range. Accounts
    with no activity are still returned with zero balances so the account list is
    complete and each account can be opened in the general ledger.
    """
    for value in (date_from, date_to):
        if value:
            try:
                parsed = datetime.strptime(str(value), "%Y-%m-%d").date().isoformat()
                if parsed != str(value):
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise ValueError("صيغة التاريخ يجب أن تكون YYYY-MM-DD.") from exc
    if date_from and date_to and date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")

    with get_connection(path) as c:
        accounts = c.execute("""SELECT account_code,account_name,account_type,parent_code,is_active
            FROM accounts ORDER BY account_code""").fetchall()
        result = []
        for account_row in accounts:
            account = dict(account_row)
            code = str(account["account_code"])
            if date_from:
                opening = c.execute("""SELECT COALESCE(SUM(l.debit),0) debit,
                    COALESCE(SUM(l.credit),0) credit
                    FROM journal_lines l JOIN journal_entries j USING(journal_id)
                    WHERE l.account_code=? AND j.is_posted=1 AND j.journal_date<?""",
                    (code, date_from)).fetchone()
                opening_debit = float(opening["debit"] or 0)
                opening_credit = float(opening["credit"] or 0)
            else:
                opening_debit = opening_credit = 0.0

            clauses = ["l.account_code=?", "j.is_posted=1"]
            params = [code]
            if date_from:
                clauses.append("j.journal_date>=?"); params.append(date_from)
            if date_to:
                clauses.append("j.journal_date<=?"); params.append(date_to)
            period = c.execute("""SELECT COALESCE(SUM(l.debit),0) debit,
                COALESCE(SUM(l.credit),0) credit
                FROM journal_lines l JOIN journal_entries j USING(journal_id)
                WHERE """ + " AND ".join(clauses), params).fetchone()
            period_debit = float(period["debit"] or 0)
            period_credit = float(period["credit"] or 0)

            debit_normal = account["account_type"] in ("ASSET", "EXPENSE", "CONTRA_REVENUE")
            opening_signed = (opening_debit-opening_credit) if debit_normal else (opening_credit-opening_debit)
            closing_signed = opening_signed + ((period_debit-period_credit) if debit_normal else (period_credit-period_debit))
            normal_label = "مدين" if debit_normal else "دائن"
            opposite_label = "دائن" if debit_normal else "مدين"
            opening_side = normal_label if opening_signed > 0.005 else opposite_label if opening_signed < -0.005 else "متزن"
            closing_side = normal_label if closing_signed > 0.005 else opposite_label if closing_signed < -0.005 else "متزن"
            closing_debit_balance = max(closing_signed, 0.0) if debit_normal else max(-closing_signed, 0.0)
            closing_credit_balance = max(-closing_signed, 0.0) if debit_normal else max(closing_signed, 0.0)
            row = {
                **account,
                "normal_side": "مدين" if debit_normal else "دائن",
                "opening_debit": round(opening_debit, 2),
                "opening_credit": round(opening_credit, 2),
                "opening_balance": round(abs(opening_signed), 2),
                "opening_side": opening_side,
                "period_debit": round(period_debit, 2),
                "period_credit": round(period_credit, 2),
                "closing_balance": round(abs(closing_signed), 2),
                "closing_side": closing_side,
                "closing_debit_balance": round(closing_debit_balance, 2),
                "closing_credit_balance": round(closing_credit_balance, 2),
            }
            result.append(row)

    totals = {
        "opening_debit": round(sum(x["opening_debit"] for x in result), 2),
        "opening_credit": round(sum(x["opening_credit"] for x in result), 2),
        "period_debit": round(sum(x["period_debit"] for x in result), 2),
        "period_credit": round(sum(x["period_credit"] for x in result), 2),
        "closing_debit": round(sum(x["closing_debit_balance"] for x in result), 2),
        "closing_credit": round(sum(x["closing_credit_balance"] for x in result), 2),
    }
    totals["opening_difference"] = round(totals["opening_debit"]-totals["opening_credit"], 2)
    totals["period_difference"] = round(totals["period_debit"]-totals["period_credit"], 2)
    totals["closing_difference"] = round(totals["closing_debit"]-totals["closing_credit"], 2)
    return {"date_from": date_from, "date_to": date_to, "rows": result, "totals": totals,
            "account_count": len(result), "active_account_count": sum(1 for x in result if x["is_active"])}

def income_statement(date_from, date_to, path=DB_PATH):
    """Return a posted-only income statement for the requested period."""
    if date_from < ACCOUNTING_START_DATE:
        raise ValueError(f"تاريخ بداية قائمة الدخل لا يسبق بداية النظام {ACCOUNTING_START_DATE}.")
    if date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    with get_connection(path) as c:
        rows = c.execute("""
            SELECT a.account_code, a.account_name, a.account_type,
                   COALESCE(SUM(CASE WHEN j.journal_id IS NOT NULL THEN l.debit ELSE 0 END),0) AS debit,
                   COALESCE(SUM(CASE WHEN j.journal_id IS NOT NULL THEN l.credit ELSE 0 END),0) AS credit
            FROM accounts a
            LEFT JOIN journal_lines l ON l.account_code=a.account_code
            LEFT JOIN journal_entries j ON j.journal_id=l.journal_id
                 AND j.is_posted=1 AND j.journal_date BETWEEN ? AND ?
            WHERE a.account_type IN ('REVENUE','CONTRA_REVENUE','EXPENSE')
            GROUP BY a.account_code,a.account_name,a.account_type
            ORDER BY a.account_code
        """, (date_from,date_to)).fetchall()
    revenues=[]; contra_revenues=[]; expenses=[]
    for row in rows:
        r=dict(row)
        r['balance']=round((r['credit']-r['debit']) if r['account_type']=='REVENUE' else
                           (r['debit']-r['credit']) if r['account_type']=='EXPENSE' else
                           (r['debit']-r['credit']),2)
        if r['account_type']=='REVENUE': revenues.append(r)
        elif r['account_type']=='CONTRA_REVENUE': contra_revenues.append(r)
        else: expenses.append(r)
    total_revenue=round(sum(x['balance'] for x in revenues),2)
    total_contra=round(sum(x['balance'] for x in contra_revenues),2)
    net_revenue=round(total_revenue-total_contra,2)
    total_expenses=round(sum(x['balance'] for x in expenses),2)
    return {'date_from':date_from,'date_to':date_to,'revenues':revenues,
            'contra_revenues':contra_revenues,'expenses':expenses,
            'total_revenue':total_revenue,'total_contra_revenue':total_contra,
            'net_revenue':net_revenue,'total_expenses':total_expenses,
            'net_profit':round(net_revenue-total_expenses,2)}


def financial_position(as_of_date, path=DB_PATH):
    """Return a cumulative statement of financial position from the approved zero opening date."""
    if as_of_date < ACCOUNTING_START_DATE:
        raise ValueError(f"تاريخ المركز المالي لا يسبق بداية النظام {ACCOUNTING_START_DATE}.")
    with get_connection(path) as c:
        rows = c.execute("""
            SELECT a.account_code,a.account_name,a.account_type,
                   COALESCE(SUM(CASE WHEN j.journal_id IS NOT NULL THEN l.debit ELSE 0 END),0) debit,
                   COALESCE(SUM(CASE WHEN j.journal_id IS NOT NULL THEN l.credit ELSE 0 END),0) credit
            FROM accounts a
            LEFT JOIN journal_lines l ON l.account_code=a.account_code
            LEFT JOIN journal_entries j ON j.journal_id=l.journal_id
                 AND j.is_posted=1 AND j.journal_date>=? AND j.journal_date<=?
            GROUP BY a.account_code,a.account_name,a.account_type
            ORDER BY a.account_code
        """, (ACCOUNTING_START_DATE, as_of_date)).fetchall()
    assets=[]; liabilities=[]; equity=[]; income=[]; expenses=[]
    for row in rows:
        r=dict(row); typ=r["account_type"]
        if typ == "ASSET":
            r["balance"] = round(r["debit"]-r["credit"],2); assets.append(r)
        elif typ == "LIABILITY":
            r["balance"] = round(r["credit"]-r["debit"],2); liabilities.append(r)
        elif typ == "EQUITY":
            r["balance"] = round(r["credit"]-r["debit"],2); equity.append(r)
        elif typ == "REVENUE":
            r["balance"] = round(r["credit"]-r["debit"],2); income.append(r)
        elif typ == "CONTRA_REVENUE":
            # Contra-revenue is debit-normal and must reduce, not increase, profit.
            r["balance"] = round(r["debit"]-r["credit"],2); income.append(r)
        elif typ == "EXPENSE":
            r["balance"] = round(r["debit"]-r["credit"],2); expenses.append(r)
    total_assets=round(sum(x["balance"] for x in assets),2)
    total_liabilities=round(sum(x["balance"] for x in liabilities),2)
    total_equity=round(sum(x["balance"] for x in equity),2)
    total_revenue=round(sum(x["balance"] for x in income if x["account_type"] == "REVENUE"),2)
    total_contra_revenue=round(sum(x["balance"] for x in income if x["account_type"] == "CONTRA_REVENUE"),2)
    period_profit=round(total_revenue-total_contra_revenue-sum(x["balance"] for x in expenses),2)
    total_equity_with_profit=round(total_equity+period_profit,2)
    total_liabilities_equity=round(total_liabilities+total_equity_with_profit,2)
    return {"as_of_date":as_of_date,"assets":assets,"liabilities":liabilities,"equity":equity,
            "income":income,"expenses":expenses,"total_assets":total_assets,
            "total_liabilities":total_liabilities,"total_equity":total_equity,
            "total_revenue":total_revenue,"total_contra_revenue":total_contra_revenue,
            "period_profit":period_profit,"total_equity_with_profit":total_equity_with_profit,
            "total_liabilities_equity":total_liabilities_equity,
            "difference":round(total_assets-total_liabilities_equity,2)}

def account_transfer_journal_reconciliation(date_from=None, date_to=None, path=DB_PATH):
    """Read-only reconciliation of transfer source records against their posted journal entries."""
    if date_from and date_to and date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    clauses=[]; params=[]
    if date_from:
        clauses.append("t.transfer_date>=?"); params.append(date_from)
    if date_to:
        clauses.append("t.transfer_date<=?"); params.append(date_to)
    where=(" WHERE "+" AND ".join(clauses)) if clauses else ""
    with get_connection(path) as c:
        transfers=[dict(r) for r in c.execute("SELECT t.* FROM account_transfers t"+where+" ORDER BY t.transfer_date,t.transfer_id",params)]
        results=[]
        for t in transfers:
            journals=[dict(r) for r in c.execute("""SELECT j.journal_id,j.journal_date,j.is_posted,
                COALESCE(SUM(l.debit),0) debit,COALESCE(SUM(l.credit),0) credit,
                COUNT(l.line_id) line_count
                FROM journal_entries j LEFT JOIN journal_lines l USING(journal_id)
                WHERE j.transaction_type='TRANSFER' AND j.reference_id=?
                GROUP BY j.journal_id ORDER BY j.journal_id""",(t['transfer_id'],))]
            issues=[]
            if not journals:
                issues.append("لا يوجد قيد مرتبط")
            elif len(journals)>1:
                issues.append("أكثر من قيد مرتبط بالتحويل")
            posted=[j for j in journals if j['is_posted']]
            if len(posted)!=1:
                issues.append("لا يوجد قيد مرحل وحيد")
            if posted:
                j=posted[0]
                if j['line_count']<2:
                    issues.append("القيد بلا تفاصيل كافية")
                if abs(float(j['debit'])-float(j['credit']))>0.009:
                    issues.append("القيد غير متوازن")
                if abs(float(j['debit'])-float(t['amount']))>0.009:
                    issues.append("إجمالي القيد لا يساوي مبلغ التحويل")
                if j.get('journal_date') and j['journal_date'] != t['transfer_date']:
                    issues.append("تاريخ القيد لا يطابق تاريخ التحويل")
                lines=c.execute("SELECT l.account_code,COALESCE(SUM(l.debit),0) debit,COALESCE(SUM(l.credit),0) credit FROM journal_lines l WHERE l.journal_id=? GROUP BY l.account_code",(j['journal_id'],)).fetchall()
                actual={str(line['account_code']):(round(float(line['debit'] or 0),2),round(float(line['credit'] or 0),2)) for line in lines}
                source=c.execute("SELECT account_type FROM accounts WHERE account_code=?",(t['from_account_code'],)).fetchone()
                fee=round(float(t.get('fee_amount') or 0),2)
                expected={}
                if source and source['account_type'] in ('LIABILITY','EQUITY'):
                    expected[str(t['from_account_code'])]=(round(float(t['amount']),2),0.0)
                    expected[str(t['to_account_code'])]=(0.0,round(float(t['amount']),2))
                else:
                    expected[str(t['to_account_code'])]=(round(float(t['amount'])-fee,2),0.0)
                    expected[str(t['from_account_code'])]=(0.0,round(float(t['amount']),2))
                    if fee:
                        fee_code=str(t.get('fee_account_code') or '')
                        old=expected.get(fee_code,(0.0,0.0))
                        expected[fee_code]=(round(old[0]+fee,2),old[1])
                for code in set(expected)|set(actual):
                    exp=expected.get(code,(0.0,0.0)); got=actual.get(code,(0.0,0.0))
                    if abs(exp[0]-got[0])>0.009 or abs(exp[1]-got[1])>0.009:
                        issues.append(f"حركة الحساب {code} لا تطابق تفاصيل التحويل")
            results.append({"transfer_id":t['transfer_id'],"transfer_date":t['transfer_date'],
                "amount":round(float(t['amount']),2),"from_account_code":t['from_account_code'],
                "to_account_code":t['to_account_code'],"journal_count":len(journals),
                "status":"مطابق" if not issues else "يتطلب مراجعة",
                "issues":"؛ ".join(issues)})
    return {"transfers":results,"total":len(results),
        "matched":sum(1 for r in results if r['status']=="مطابق"),
        "mismatched":sum(1 for r in results if r['status']!="مطابق")}



def supplier_expense_journal_reconciliation(date_from=None, date_to=None, supplier_id=None, path=DB_PATH):
    """Read-only reconciliation of supplier-linked invoices/payments to their posted journals.

    This is an invoice-settlement control, not a supplier accounts-payable subledger:
    the current expense workflow requires the invoice to be fully paid at entry.
    """
    if date_from and date_to and date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    for value in (date_from, date_to):
        if value:
            try:
                if datetime.strptime(str(value), "%Y-%m-%d").date().isoformat() != str(value):
                    raise ValueError
            except ValueError as exc:
                raise ValueError("صيغة التاريخ يجب أن تكون YYYY-MM-DD.") from exc
    clauses=["e.supplier_id IS NOT NULL"]
    params=[]
    if date_from:
        clauses.append("e.expense_date>=?"); params.append(date_from)
    if date_to:
        clauses.append("e.expense_date<=?"); params.append(date_to)
    if supplier_id is not None:
        clauses.append("e.supplier_id=?"); params.append(int(supplier_id))
    where=" AND ".join(clauses)
    with get_connection(path) as c:
        expenses=[dict(r) for r in c.execute(f"""SELECT e.*,s.supplier_name,
            COALESCE(NULLIF(e.invoice_amount,0),e.amount) AS reconciled_invoice_amount,
            COALESCE(e.discount_amount,0) AS reconciled_discount_amount
            FROM expenses e JOIN suppliers s USING(supplier_id)
            WHERE {where} ORDER BY e.expense_date,e.expense_id""",params)]
        results=[]
        for e in expenses:
            expected_invoice=round(float(e['reconciled_invoice_amount'] or 0),2)
            expected_discount=round(float(e['reconciled_discount_amount'] or 0),2)
            expected_net=round(float(e['amount'] or 0),2)
            payment_parts={"101":round(float(e['cash_amount'] or 0),2),
                           "102":round(float(e['bank_amount'] or 0),2),
                           "104":round(float(e['vodafone_amount'] or 0),2),
                           "103":round(float(e['other_bank_amount'] or 0),2)}
            discount_kind=str(e.get('discount_kind') or 'EARNED').upper()
            expected={str(e['expense_account_code']):round(expected_invoice-expected_discount,2) if discount_kind=='INVOICE' else expected_invoice}
            if expected_discount and discount_kind=='EARNED':
                expected['411']=round(expected.get('411',0)-expected_discount,2)
            for code,amount in payment_parts.items():
                if amount:
                    expected[code]=round(expected.get(code,0)-amount,2)
            journals=[dict(r) for r in c.execute("""SELECT j.journal_id,j.is_posted,
                COALESCE(SUM(l.debit),0) debit,COALESCE(SUM(l.credit),0) credit,
                COUNT(l.line_id) line_count
                FROM journal_entries j LEFT JOIN journal_lines l USING(journal_id)
                WHERE j.transaction_type='EXPENSE' AND j.reference_id=?
                GROUP BY j.journal_id ORDER BY j.journal_id""",(e['expense_id'],))]
            issues=[]
            if abs(expected_invoice-expected_discount-expected_net)>0.009:
                issues.append("صافي الفاتورة لا يساوي الإجمالي ناقص الخصم")
            if abs(sum(payment_parts.values())-expected_net)>0.009:
                issues.append("وسائل السداد لا تساوي صافي الفاتورة")
            if not journals:
                issues.append("لا يوجد قيد مصروف مرتبط")
            elif len(journals)>1:
                issues.append("أكثر من قيد مرتبط بالفاتورة")
            posted=[j for j in journals if j['is_posted']]
            if len(posted)!=1:
                issues.append("لا يوجد قيد مرحل وحيد")
            actual={}
            if len(posted)==1:
                journal=posted[0]
                lines=c.execute("SELECT account_code,COALESCE(SUM(debit),0) debit,COALESCE(SUM(credit),0) credit FROM journal_lines WHERE journal_id=? GROUP BY account_code",(journal['journal_id'],)).fetchall()
                for line in lines:
                    actual[str(line['account_code'])]=round(float(line['debit'] or 0)-float(line['credit'] or 0),2)
                if journal['line_count']<2:
                    issues.append("القيد لا يحتوي على طرفين كافيين")
                if abs(float(journal['debit'])-float(journal['credit']))>0.009:
                    issues.append("القيد غير متوازن")
                for code in set(expected)|set(actual):
                    if abs(expected.get(code,0)-actual.get(code,0))>0.009:
                        issues.append(f"اختلاف في حساب {code}")
            results.append({"expense_id":e['expense_id'],"expense_date":e['expense_date'],
                "supplier_id":e['supplier_id'],"supplier_name":e['supplier_name'],"discount_kind":discount_kind,
                "description":e['description'],"invoice_amount":expected_invoice,
                "discount_amount":expected_discount,"net_amount":expected_net,
                "paid_amount":round(sum(payment_parts.values()),2),
                "journal_count":len(journals),"status":"مطابق" if not issues else "يتطلب مراجعة",
                "issues":"؛ ".join(issues)})
    return {"rows":results,"total":len(results),
        "matched":sum(1 for r in results if r['status']=="مطابق"),
        "mismatched":sum(1 for r in results if r['status']!="مطابق"),
        "invoice_total":round(sum(r['invoice_amount'] for r in results),2),
        "discount_total":round(sum(r['discount_amount'] for r in results),2),
        "net_total":round(sum(r['net_amount'] for r in results),2),
        "paid_total":round(sum(r['paid_amount'] for r in results),2)}


def posted_period_control(date_from, date_to, path=DB_PATH):
    """Summarize posted journal activity and flag unposted entries for a selected period."""
    if date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    with get_connection(path) as c:
        row = c.execute("""SELECT
            COALESCE(SUM(l.debit),0) AS total_debit,
            COALESCE(SUM(l.credit),0) AS total_credit,
            COALESCE(SUM(CASE WHEN a.account_type IN ('REVENUE','CONTRA_REVENUE') THEN l.credit-l.debit ELSE 0 END),0) AS net_revenue,
            COALESCE(SUM(CASE WHEN a.account_type='EXPENSE' THEN l.debit-l.credit ELSE 0 END),0) AS expenses,
            COUNT(DISTINCT j.journal_id) AS posted_entries
            FROM journal_entries j
            JOIN journal_lines l ON l.journal_id=j.journal_id
            JOIN accounts a ON a.account_code=l.account_code
            WHERE j.is_posted=1 AND j.journal_date BETWEEN ? AND ?""", (date_from,date_to)).fetchone()
        unposted = c.execute("SELECT COUNT(*) FROM journal_entries WHERE is_posted=0 AND journal_date BETWEEN ? AND ?",(date_from,date_to)).fetchone()[0]
        unbalanced = c.execute("""SELECT COUNT(*) FROM (
            SELECT j.journal_id FROM journal_entries j JOIN journal_lines l USING(journal_id)
            WHERE j.journal_date BETWEEN ? AND ? AND j.is_posted=1
            GROUP BY j.journal_id HAVING ABS(SUM(l.debit)-SUM(l.credit))>0.009
        )""",(date_from,date_to)).fetchone()[0]
    result=dict(row)
    result.update({"unposted_entries":int(unposted),"unbalanced_posted_entries":int(unbalanced),
                   "difference":round(float(row['total_debit'])-float(row['total_credit']),2),
                   "net_revenue":round(float(row['net_revenue']),2),"expenses":round(float(row['expenses']),2)})
    return result


def accounting_integrity_review(date_from, date_to, path=DB_PATH):
    """Read-only diagnostics for posted journal integrity and chart-of-account classifications."""
    if date_from < ACCOUNTING_START_DATE:
        raise ValueError(f"تاريخ البداية لا يسبق بداية النظام {ACCOUNTING_START_DATE}.")
    if date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    allowed = ("ASSET", "LIABILITY", "EQUITY", "REVENUE", "CONTRA_REVENUE", "EXPENSE")
    with get_connection(path) as c:
        invalid_accounts = [dict(r) for r in c.execute(
            "SELECT account_code,account_name,account_type FROM accounts WHERE account_type NOT IN (?,?,?,?,?,?) ORDER BY account_code", allowed)]
        unbalanced = [dict(r) for r in c.execute("""SELECT j.journal_id,j.journal_date,j.description,
            ROUND(COALESCE(SUM(l.debit),0),2) debit, ROUND(COALESCE(SUM(l.credit),0),2) credit,
            ROUND(COALESCE(SUM(l.debit),0)-COALESCE(SUM(l.credit),0),2) difference
            FROM journal_entries j LEFT JOIN journal_lines l ON l.journal_id=j.journal_id
            WHERE j.is_posted=1 AND j.journal_date BETWEEN ? AND ?
            GROUP BY j.journal_id HAVING COUNT(l.line_id)=0 OR ABS(SUM(l.debit)-SUM(l.credit))>0.009
            ORDER BY j.journal_date,j.journal_id""", (date_from,date_to))]
        empty_posted = [dict(r) for r in c.execute("""SELECT j.journal_id,j.journal_date,j.description
            FROM journal_entries j LEFT JOIN journal_lines l ON l.journal_id=j.journal_id
            WHERE j.is_posted=1 AND j.journal_date BETWEEN ? AND ?
            GROUP BY j.journal_id HAVING COUNT(l.line_id)=0 ORDER BY j.journal_date,j.journal_id""", (date_from,date_to))]
        before_start = [dict(r) for r in c.execute("""SELECT journal_id,journal_date,description FROM journal_entries
            WHERE is_posted=1 AND journal_date<? ORDER BY journal_date,journal_id""", (ACCOUNTING_START_DATE,))]
        integrity = c.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_keys = [dict(r) for r in c.execute("PRAGMA foreign_key_check")]
    return {"date_from":date_from,"date_to":date_to,"allowed_account_types":list(allowed),
        "invalid_accounts":invalid_accounts,"unbalanced_posted_entries":unbalanced,
        "empty_posted_entries":empty_posted,"posted_entries_before_start":before_start,
        "sqlite_integrity":integrity,"foreign_key_violations":foreign_keys,
        "ok": integrity == "ok" and not invalid_accounts and not unbalanced and not before_start and not foreign_keys}


def report_summary(date_from,date_to,path=DB_PATH):
    with get_connection(path) as c:
        revenue=c.execute("""SELECT COALESCE(SUM(cash_amount+bank_amount+vodafone_amount),0) FROM revenues WHERE COALESCE(is_cancelled,0)=0 AND revenue_date BETWEEN ? AND ?""",(date_from,date_to)).fetchone()[0]
        subs=c.execute("SELECT COALESCE(SUM(amount),0) FROM subscription_sales WHERE COALESCE(status,'ACTIVE')<>'CANCELLED' AND sale_date BETWEEN ? AND ?",(date_from,date_to)).fetchone()[0]
        collections=c.execute("SELECT COALESCE(SUM(amount),0) FROM waffarha_collections WHERE collection_date BETWEEN ? AND ?",(date_from,date_to)).fetchone()[0]
        refunds=c.execute("SELECT COALESCE(SUM(amount),0) FROM refunds WHERE refund_date BETWEEN ? AND ?",(date_from,date_to)).fetchone()[0]
        expenses=c.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE COALESCE(is_cancelled,0)=0 AND expense_date BETWEEN ? AND ?",(date_from,date_to)).fetchone()[0]
        waffarha_open=c.execute("""SELECT COALESCE(SUM(CASE WHEN r.waffarha_receivable_amount>0 OR r.waffarha_amount=0 THEN r.waffarha_receivable_amount ELSE r.waffarha_amount END),0)-COALESCE((SELECT SUM(w.amount) FROM waffarha_collections w WHERE w.revenue_id=r.revenue_id AND w.collection_date<=?),0)
        FROM revenues r WHERE COALESCE(r.is_cancelled,0)=0 AND r.revenue_date<=?""",(date_to,date_to)).fetchone()[0]
        return {"activity_collections":revenue,"subscriptions":subs,"waffarha_collections":collections,
                "refunds":refunds,"expenses":expenses,"net":revenue+subs+collections-refunds-expenses,
                "waffarha_outstanding":waffarha_open}



def activity_wage_ratio_report(date_from, date_to, path=DB_PATH):
    """Compare activity gross revenue and the same reconciled wages used by activity P&Ls.

    Kayak includes immediate operation rates plus independent paid vouchers, excluding
    vouchers already represented by the same operation. Rowing includes direct and
    one-session income as sessions, multi-session plans as subscriptions, and only
    actual monthly cash wage payments (plus unlinked historical 5102 cash expenses).
    """
    if date_from > date_to:
        raise ValueError("تاريخ بداية الفترة يجب ألا يتجاوز تاريخ نهايتها.")
    with get_connection(path) as c:
        kayak_income = float(c.execute("""SELECT COALESCE(SUM(r.total_amount),0)
            FROM revenues r JOIN activities a USING(activity_id)
            WHERE UPPER(a.activity_name)='KAYAKING' AND COALESCE(r.is_cancelled,0)=0
              AND date(COALESCE(r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)""",
            (date_from, date_to)).fetchone()[0] or 0)
    rowing_report=rowing_net_revenue_report(date_from,date_to,path)
    wage_summary=captain_wage_period_summary(date_from,date_to,path)
    wages={'5101':round(float(wage_summary['totals']['kayak_paid']),2),
           '5102':round(float(wage_summary['totals']['rowing_paid']),2)}
    definitions=(
        ('الكاياك',round(kayak_income,2),wages['5101'],'5101'),
        ('التجديف',round(float(rowing_report['gross_revenue']),2),wages['5102'],'5102'),
    )
    rows=[]
    for activity,income,wage,account in definitions:
        net=round(income-wage,2)
        wage_pct=round((wage/income*100),2) if income else 0.0
        net_pct=round((net/income*100),2) if income else 0.0
        rows.append({'activity':activity,'income':income,'captain_wages':round(wage,2),
                     'wage_percent':wage_pct,'net_after_wages':net,
                     'net_percent':net_pct,'wage_account_code':account})
    total_income=round(sum(r['income'] for r in rows),2)
    total_wages=round(sum(r['captain_wages'] for r in rows),2)
    total_net=round(total_income-total_wages,2)
    totals={'income':total_income,'captain_wages':total_wages,
            'wage_percent':round(total_wages/total_income*100,2) if total_income else 0.0,
            'net_after_wages':total_net,
            'net_percent':round(total_net/total_income*100,2) if total_income else 0.0}
    return {'date_from':date_from,'date_to':date_to,'rows':rows,'totals':totals}


def waffarha_outstanding_for_period(date_from, date_to, path=DB_PATH):
    """Outstanding Waffarha receivables generated by revenues in the selected period,
    net of collections applied to those revenues up to the selected period end.
    """
    if date_from > date_to:
        raise ValueError("تاريخ بداية الفترة يجب ألا يتجاوز تاريخ نهايتها.")
    with get_connection(path) as c:
        value=c.execute("""
            SELECT COALESCE(SUM(
                (CASE WHEN r.waffarha_receivable_amount>0 OR r.waffarha_amount=0 THEN r.waffarha_receivable_amount ELSE r.waffarha_amount END) -
                COALESCE((SELECT SUM(w.amount) FROM waffarha_collections w
                          WHERE w.revenue_id=r.revenue_id AND w.collection_date<=?),0)
            ),0)
            FROM revenues r
            WHERE r.revenue_date BETWEEN ? AND ?
        """,(date_to,date_from,date_to)).fetchone()[0]
    return round(float(value or 0),2)



def waffarha_receivables_report(date_from, date_to, path=DB_PATH):
    """Read-only Waffarha receivables report across legacy revenue and platform-service workflows.

    Historical legacy rows retain their stored receivable basis; newly entered rows already
    carry the 10% commission in waffarha_commission_amount/waffarha_receivable_amount.
    Institutional Waffarha services use the commission stored on each service.
    Collections are applied only once and only through the report end date.
    """
    if date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    rows=[]
    collections=[]
    with get_connection(path) as c:
        legacy=c.execute("""
            SELECT r.revenue_id AS source_id, r.revenue_date AS service_date,
                   COALESCE(r.description,'إيراد وفرها') AS description,
                   COALESCE(r.customer_name,'-') AS customer_name,
                   r.waffarha_amount AS gross_amount,
                   COALESCE(r.waffarha_commission_amount,0) AS commission_amount,
                   CASE WHEN COALESCE(r.waffarha_receivable_amount,0)>0
                        THEN r.waffarha_receivable_amount ELSE r.waffarha_amount END AS receivable_amount,
                   COALESCE((SELECT SUM(w.amount) FROM waffarha_collections w
                             WHERE w.revenue_id=r.revenue_id AND w.collection_date<=?),0) AS collected_amount,
                   COALESCE((SELECT SUM(w.amount) FROM waffarha_collections w
                             WHERE w.revenue_id=r.revenue_id AND w.collection_date<?),0) AS collected_before_period,
                   COALESCE((SELECT SUM(w.amount) FROM waffarha_collections w
                             WHERE w.revenue_id=r.revenue_id AND w.collection_date BETWEEN ? AND ?),0) AS collected_in_period,
                   (SELECT MAX(w.collection_date) FROM waffarha_collections w
                    WHERE w.revenue_id=r.revenue_id AND w.collection_date<=?) AS last_collection_date
            FROM revenues r
            WHERE r.waffarha_amount>0 AND r.revenue_date<=?
            ORDER BY r.revenue_date,r.revenue_id
        """,(date_to,date_from,date_from,date_to,date_to,date_to)).fetchall()
        for r in legacy:
            item=dict(r); item.update(platform="وفرها",source_type="إيراد",reference=f"REV-{r['source_id']}")
            item['commission_amount']=round(float(item['gross_amount'] or 0)-float(item['receivable_amount'] or 0),2)
            item['remaining_amount']=round(float(item['receivable_amount'] or 0)-float(item['collected_amount'] or 0),2)
            rows.append(item)
        institutional=c.execute("""
            SELECT s.service_id AS source_id,s.service_date, s.description,
                   COALESCE(s.external_reference,'-') AS customer_name,
                   s.gross_amount,s.commission_amount,s.receivable_amount,
                   COALESCE((SELECT SUM(x.amount) FROM institutional_collections x
                             WHERE x.service_id=s.service_id AND x.collection_date<=?),0) AS collected_amount,
                   COALESCE((SELECT SUM(x.amount) FROM institutional_collections x
                             WHERE x.service_id=s.service_id AND x.collection_date<?),0) AS collected_before_period,
                   COALESCE((SELECT SUM(x.amount) FROM institutional_collections x
                             WHERE x.service_id=s.service_id AND x.collection_date BETWEEN ? AND ?),0) AS collected_in_period,
                   (SELECT MAX(x.collection_date) FROM institutional_collections x
                    WHERE x.service_id=s.service_id AND x.collection_date<=?) AS last_collection_date
            FROM institutional_services s
            WHERE s.platform_code='WAFFARHA' AND s.service_date<=?
            ORDER BY s.service_date,s.service_id
        """,(date_to,date_from,date_from,date_to,date_to,date_to)).fetchall()
        for r in institutional:
            item=dict(r); item.update(platform="وفرها",source_type="خدمة منصة",reference=f"WAF-{r['source_id']}")
            item['remaining_amount']=round(float(item['receivable_amount'] or 0)-float(item['collected_amount'] or 0),2)
            rows.append(item)
        legacy_collections=c.execute("""
            SELECT w.collection_date,w.amount,w.bank_account_code,w.revenue_id AS source_id,
                   'تحصيل إيراد' AS source_type, 'REV-'||w.revenue_id AS reference
            FROM waffarha_collections w JOIN revenues r ON r.revenue_id=w.revenue_id
            WHERE r.waffarha_amount>0 AND r.revenue_date<=? AND w.collection_date BETWEEN ? AND ?
            ORDER BY w.collection_date,w.collection_id
        """,(date_to,date_from,date_to)).fetchall()
        platform_collections=c.execute("""
            SELECT x.collection_date,x.amount,x.bank_account_code,x.service_id AS source_id,
                   'تحصيل خدمة منصة' AS source_type,'WAF-'||x.service_id AS reference
            FROM institutional_collections x JOIN institutional_services s ON s.service_id=x.service_id
            WHERE s.platform_code='WAFFARHA' AND s.service_date<=? AND x.collection_date BETWEEN ? AND ?
            ORDER BY x.collection_date,x.collection_id
        """,(date_to,date_from,date_to)).fetchall()
        collections=[dict(r) for r in legacy_collections]+[dict(r) for r in platform_collections]
    rows.sort(key=lambda x:(x['service_date'],x['reference']))
    period_rows=[r for r in rows if date_from<=r['service_date']<=date_to]
    gross=round(sum(float(r['gross_amount'] or 0) for r in period_rows),2)
    commission=round(sum(float(r['commission_amount'] or 0) for r in period_rows),2)
    receivable=round(sum(float(r['receivable_amount'] or 0) for r in period_rows),2)
    period_collected=round(sum(float(r['collected_in_period'] or 0) for r in rows),2)
    opening=round(sum(float(r['receivable_amount'] or 0)-float(r['collected_before_period'] or 0)
                      for r in rows if r['service_date']<date_from),2)
    outstanding=round(sum(float(r['remaining_amount'] or 0) for r in rows),2)
    return {"date_from":date_from,"date_to":date_to,"services":rows,"collections":collections,
            "gross_services":gross,"commission":commission,"net_receivable":receivable,
            "collected":period_collected,"outstanding":outstanding,"opening_balance":opening,
            "period_collected":period_collected,"closing_outstanding":outstanding,
            "commission_rate_note":"10% للعمليات الجديدة؛ السجلات التاريخية تحتفظ بالعمولة/المستحق المسجلين وقتها."}


def expense_journal_posting_status(date_from, date_to, path=DB_PATH):
    """List source expenses lacking a posted journal, including legacy captain expense links."""
    if str(date_from) > str(date_to):
        raise ValueError("تاريخ بداية فحص المصروفات يجب ألا يتجاوز تاريخ نهايته.")
    with get_connection(path) as c:
        rows=c.execute("""SELECT e.expense_id,e.expense_date,e.description,e.amount,
                e.expense_account_code,e.activity_id
            FROM expenses e
            WHERE e.expense_date BETWEEN ? AND ?
              AND NOT EXISTS(
                SELECT 1 FROM journal_entries j
                WHERE j.transaction_type='EXPENSE' AND j.reference_id=e.expense_id AND j.is_posted=1)
              AND NOT EXISTS(
                SELECT 1 FROM captain_payments p JOIN journal_entries j
                  ON j.transaction_type='CAPTAIN_WAGE' AND j.reference_id=p.payment_id AND j.is_posted=1
                WHERE p.expense_id=e.expense_id)
            ORDER BY e.expense_date,e.expense_id""",(date_from,date_to)).fetchall()
    result=[dict(r) for r in rows]
    unposted_total=round(sum(float(r.get("amount") or 0) for r in result),2)
    return {"rows":result,"count":len(result),"unposted_total":unposted_total,
            "missing_journal_count":len(result)}


def collection_account_reconciliation(date_from, date_to, path=DB_PATH):
    """Compare operational cash/bank/wallet movements with posted journal movements; read-only."""
    if date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    accounts = {"101":"نقدية الصندوق", "102":"البنك", "103":"بنك آخر", "104":"فودافون كاش"}
    expected = {code:0.0 for code in accounts}
    with get_connection(path) as c:
        def add(code, value):
            if code in expected: expected[code] += float(value or 0)
        # Revenue receipts and subscription receipts are inflows.
        r=c.execute("SELECT COALESCE(SUM(cash_amount),0),COALESCE(SUM(bank_amount),0),COALESCE(SUM(vodafone_amount),0) FROM revenues WHERE COALESCE(is_cancelled,0)=0 AND revenue_date BETWEEN ? AND ?",(date_from,date_to)).fetchone()
        for code,value in zip(("101","102","104"),r): add(code,value)
        for r in c.execute("SELECT payment_account_code,SUM(amount) amount FROM subscription_sales WHERE COALESCE(status,'ACTIVE')<>'CANCELLED' AND sale_date BETWEEN ? AND ? GROUP BY payment_account_code",(date_from,date_to)):
            add(r["payment_account_code"],r["amount"])
        # Customer booking deposits are cash/bank receipts but remain a liability until activity execution.
        for r in c.execute("SELECT payment_account_code,SUM(amount) amount FROM reservation_deposits WHERE deposit_date BETWEEN ? AND ? GROUP BY payment_account_code",(date_from,date_to)):
            add(r["payment_account_code"],r["amount"])
        # Payments/outflows recorded in expenses. Kayak daily captain pay is already included here.
        r=c.execute("SELECT COALESCE(SUM(cash_amount),0),COALESCE(SUM(bank_amount),0),COALESCE(SUM(other_bank_amount),0),COALESCE(SUM(vodafone_amount),0) FROM expenses WHERE COALESCE(is_cancelled,0)=0 AND expense_date BETWEEN ? AND ?",(date_from,date_to)).fetchone()
        for code,value in zip(("101","102","103","104"),r): add(code,-value)
        # Monthly rowing wage settlements are not in expenses; subtract them once.
        for r in c.execute("SELECT payment_account_code,SUM(amount) amount FROM captain_payments WHERE wage_type='ROWING_MONTHLY' AND payment_date BETWEEN ? AND ? AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=captain_payments.payment_id) GROUP BY payment_account_code",(date_from,date_to)):
            add(r["payment_account_code"],-r["amount"])
        # Waffarha collections increase the selected bank account.
        for r in c.execute("SELECT bank_account_code,SUM(amount) amount FROM waffarha_collections WHERE collection_date BETWEEN ? AND ? GROUP BY bank_account_code",(date_from,date_to)):
            add(r["bank_account_code"],r["amount"])
        # Refunds and inter-account transfers affect cash/bank balances.
        for r in c.execute("SELECT payment_account_code,SUM(amount) amount FROM refunds WHERE refund_date BETWEEN ? AND ? GROUP BY payment_account_code",(date_from,date_to)):
            add(r["payment_account_code"],-r["amount"])
        for r in c.execute("SELECT from_account_code,SUM(amount) amount FROM account_transfers WHERE transfer_date BETWEEN ? AND ? GROUP BY from_account_code",(date_from,date_to)):
            add(r["from_account_code"],-r["amount"])
        for r in c.execute("SELECT to_account_code,SUM(amount) amount FROM account_transfers WHERE transfer_date BETWEEN ? AND ? GROUP BY to_account_code",(date_from,date_to)):
            add(r["to_account_code"],r["amount"])
        posted={r["account_code"]:float(r["debit"] or 0)-float(r["credit"] or 0) for r in c.execute("""SELECT l.account_code,SUM(l.debit) debit,SUM(l.credit) credit
            FROM journal_lines l JOIN journal_entries j USING(journal_id)
            WHERE j.is_posted=1 AND j.journal_date BETWEEN ? AND ? AND l.account_code IN ('101','102','103','104')
            GROUP BY l.account_code""",(date_from,date_to))}
        result=[]
        for code,name in accounts.items():
            source=round(expected[code],2); journal=round(posted.get(code,0.0),2)
            result.append({"account_code":code,"account_name":name,"source_net":source,"posted_net":journal,
                           "difference":round(source-journal,2),"status":"مطابق" if abs(source-journal)<0.01 else "يحتاج مراجعة"})
        return result

def student_revenue_reconciliation_report(date_from, date_to, path=DB_PATH):
    """Reconcile rowing direct-session collections, subscription sales and attendance by student name.

    Names are presentation keys only; internal customer IDs remain the relational keys
    wherever the source transaction provides them. Name-only legacy revenue rows are
    retained and clearly reported so they can be linked to a customer record later.
    """
    if date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    from collections import defaultdict
    grouped = defaultdict(lambda: {
        "customer_name": "", "direct_session_amount": 0.0,
        "subscription_amount": 0.0, "direct_operations": 0,
        "subscription_sales": 0, "sessions_purchased": 0, "attendance_sessions": 0,
        "sessions_consumed": 0, "source_warnings": []
    })
    def key_name(value):
        return " ".join(str(value or "غير محدد").strip().split()).casefold()
    with get_connection(path) as c:
        direct_rows = c.execute("""SELECT COALESCE(NULLIF(TRIM(r.customer_name),''),'غير محدد') customer_name,
            COUNT(*) operations, COALESCE(SUM(r.total_amount),0) amount
            FROM revenues r JOIN activities a ON a.activity_id=r.activity_id
            WHERE UPPER(a.activity_name)='ROWING'
              AND date(COALESCE(r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)
            GROUP BY COALESCE(NULLIF(TRIM(r.customer_name),''),'غير محدد')""",(date_from,date_to)).fetchall()
        for row in direct_rows:
            item=grouped[key_name(row["customer_name"])]
            item["customer_name"]=row["customer_name"]
            item["direct_session_amount"]+=float(row["amount"] or 0)
            item["direct_operations"]+=int(row["operations"] or 0)
        subscription_rows = c.execute("""SELECT COALESCE(NULLIF(TRIM(ss.customer_name),''),'غير محدد') customer_name,
            COUNT(*) sales, COALESCE(SUM(ss.amount),0) amount,
            COALESCE(SUM(sp.sessions_count),0) sessions_purchased
            FROM subscription_sales ss JOIN subscription_plans sp USING(plan_id)
            WHERE date(ss.sale_date) BETWEEN date(?) AND date(?)
            GROUP BY COALESCE(NULLIF(TRIM(ss.customer_name),''),'غير محدد')""",(date_from,date_to)).fetchall()
        for row in subscription_rows:
            item=grouped[key_name(row["customer_name"])]
            item["customer_name"]=row["customer_name"]
            item["subscription_amount"]+=float(row["amount"] or 0)
            item["subscription_sales"]+=int(row["sales"] or 0)
            item["sessions_purchased"]+=int(row["sessions_purchased"] or 0)
        attendance_rows = c.execute("""SELECT COALESCE(NULLIF(TRIM(cu.customer_name),''),NULLIF(TRIM(rsp.participant_name),''),'غير محدد') customer_name,
            COUNT(CASE WHEN COALESCE(rsa.attendance_status,'PRESENT')='PRESENT' THEN 1 END) attendance_sessions,
            COALESCE(SUM(CASE WHEN COALESCE(rsa.attendance_status,'PRESENT')='PRESENT' THEN COALESCE(rsa.sessions_consumed,0) ELSE 0 END),0) sessions_consumed
            FROM rowing_session_participants rsp
            JOIN rowing_sessions rs ON rs.rowing_session_id=rsp.rowing_session_id
            LEFT JOIN customers cu ON cu.customer_id=rsp.customer_id
            LEFT JOIN rowing_session_attendance rsa ON rsa.participant_id=rsp.participant_id
            WHERE date(rs.session_date) BETWEEN date(?) AND date(?)
            GROUP BY COALESCE(NULLIF(TRIM(cu.customer_name),''),NULLIF(TRIM(rsp.participant_name),''),'غير محدد')""",(date_from,date_to)).fetchall()
        for row in attendance_rows:
            item=grouped[key_name(row["customer_name"])]
            item["customer_name"]=row["customer_name"]
            item["attendance_sessions"]+=int(row["attendance_sessions"] or 0)
            item["sessions_consumed"]+=int(row["sessions_consumed"] or 0)
        # Detect same-name customer records: they require customer-ID reconciliation,
        # not an automatic merge based only on spelling.
        duplicates=c.execute("""SELECT LOWER(TRIM(customer_name)) normalized,COUNT(*) n
            FROM customers GROUP BY LOWER(TRIM(customer_name)) HAVING COUNT(*)>1""").fetchall()
        duplicate_names={str(r["normalized"] or "") for r in duplicates}
    rows=[]
    for item in grouped.values():
        item["direct_session_amount"]=round(item["direct_session_amount"],2)
        item["subscription_amount"]=round(item["subscription_amount"],2)
        item["total_collected"]=round(item["direct_session_amount"]+item["subscription_amount"],2)
        if key_name(item["customer_name"]) in duplicate_names:
            item["source_warnings"].append("يوجد أكثر من ملف عميل بالاسم نفسه؛ يلزم التحقق بالرقم الداخلي")
        if item["customer_name"]=="غير محدد":
            item["source_warnings"].append("توجد عملية بلا اسم متدرب")
        rows.append(item)
    rows.sort(key=lambda x:(-x["total_collected"],x["customer_name"]))
    return {
        "rows":rows,
        "totals":{
            "direct_session_amount":round(sum(x["direct_session_amount"] for x in rows),2),
            "subscription_amount":round(sum(x["subscription_amount"] for x in rows),2),
            "total_collected":round(sum(x["total_collected"] for x in rows),2),
            "direct_operations":sum(x["direct_operations"] for x in rows),
            "subscription_sales":sum(x["subscription_sales"] for x in rows),
            "sessions_purchased":sum(x["sessions_purchased"] for x in rows),
            "attendance_sessions":sum(x["attendance_sessions"] for x in rows),
            "sessions_consumed":sum(x["sessions_consumed"] for x in rows),
        },
        "period_start":date_from,"period_end":date_to,
        "note":"المطابقة بالاسم لأغراض المراجعة فقط؛ لا يتم دمج ملفات متشابهة الاسم تلقائياً. المرجع المحاسبي النهائي هو سجل التحصيل والقيود المرحلة.",
    }


def reporting_details(date_from, date_to, path=DB_PATH):
    """Return customer, captain and operating-activity detail for a selected period."""
    if date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    with get_connection(path) as c:
        customers = c.execute("""SELECT COALESCE(ss.customer_name,'غير محدد') customer_name,
            SUM(CASE WHEN sp.sessions_count>1 THEN 1 ELSE 0 END) subscriptions,
            SUM(CASE WHEN sp.sessions_count=1 THEN 1 ELSE 0 END) single_session_sales,
            COALESCE(SUM(CASE WHEN sp.sessions_count>1 THEN ss.amount ELSE 0 END),0) subscription_amount,
            COALESCE(SUM(CASE WHEN sp.sessions_count=1 THEN ss.amount ELSE 0 END),0) single_session_amount,
            COALESCE(SUM(ss.amount),0) paid_amount,
            COALESCE(SUM(ss.sessions_used),0) sessions_used,
            SUM(CASE WHEN ss.status='ACTIVE' AND sp.sessions_count>1 THEN 1 ELSE 0 END) active_subscriptions
            FROM subscription_sales ss JOIN subscription_plans sp USING(plan_id)
            WHERE date(ss.sale_date) BETWEEN date(?) AND date(?)
            GROUP BY COALESCE(ss.customer_name,'غير محدد') ORDER BY customer_name""",
            (date_from,date_to)).fetchall()
        rowing = c.execute("""SELECT cp.captain_id,cp.captain_name,
            COUNT(rs.rowing_session_id) rowing_sessions,
            COALESCE(SUM(rs.participant_count),0) rowing_people,
            COALESCE(SUM(rs.duration_minutes),0) rowing_minutes,
            COALESCE(SUM(rs.captain_rate),0) rowing_accrued
            FROM captains cp LEFT JOIN rowing_sessions rs ON rs.captain_id=cp.captain_id
            AND rs.status='COMPLETED' AND rs.session_date BETWEEN ? AND ?
            GROUP BY cp.captain_id,cp.captain_name ORDER BY cp.captain_name""",
            (date_from,date_to)).fetchall()
        kayak = c.execute("""SELECT cp.captain_id,cp.captain_name,
            COUNT(CASE WHEN date(COALESCE(k.rate_date,r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?) THEN k.assignment_id END) kayak_operations,
            COUNT(CASE WHEN date(COALESCE(k.rate_date,r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?) THEN k.assignment_id END) kayak_payments,
            COALESCE(SUM(CASE WHEN date(COALESCE(k.rate_date,r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?) THEN k.rate ELSE 0 END),0) kayak_paid
            FROM captains cp LEFT JOIN kayak_operation_captains k ON k.captain_id=cp.captain_id
            LEFT JOIN revenues r ON r.revenue_id=k.revenue_id
            GROUP BY cp.captain_id,cp.captain_name ORDER BY cp.captain_name""",
            (date_from,date_to,date_from,date_to,date_from,date_to)).fetchall()
        activities = c.execute("""SELECT a.activity_name,
            COALESCE(SUM(r.cash_amount),0) cash, COALESCE(SUM(r.bank_amount),0) bank,
            COALESCE(SUM(r.vodafone_amount),0) vodafone, COALESCE(SUM(r.waffarha_amount),0) waffarha,
            COALESCE(SUM(r.total_amount),0) total, COUNT(r.revenue_id) operations
            FROM activities a LEFT JOIN revenues r ON r.activity_id=a.activity_id
            AND date(COALESCE(r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?) GROUP BY a.activity_id,a.activity_name
            ORDER BY a.activity_name""",(date_from,date_to)).fetchall()
        # Captain detail must use the same reconciled paid-wage source as the
        # payroll and kayak net-revenue reports. It includes both operation rates
        # (paid immediately) and independent historical cash payouts, while an
        # exactly matching voucher is never counted a second time.
        wage_summary=captain_wage_period_summary(date_from,date_to,path)
        wage_by_captain={int(x["captain_id"]):x for x in wage_summary["kayak"]
                         if x.get("captain_id") is not None}
        operation_by_captain={int(x["captain_id"]):dict(x) for x in kayak if x["kayak_operations"]}
        kayak_details=[]
        for captain_id,wage_row in wage_by_captain.items():
            item=operation_by_captain.get(captain_id,{
                "captain_id":captain_id,"captain_name":wage_row["captain_name"],
                "kayak_operations":0,"kayak_payments":0,"kayak_paid":0.0})
            item["kayak_paid"]=round(float(wage_row.get("paid_amount",0) or 0),2)
            item["kayak_payments"]=int(item.get("kayak_operations",0) or 0)+int(wage_row.get("standalone_payments",0) or 0)
            kayak_details.append(item)
        # Keep legacy 5101 cash expenses visible as an unallocated detail line;
        # they remain separately classified by the payroll reconciliation.
        for wage_row in wage_summary["kayak"]:
            if wage_row.get("captain_id") is None and float(wage_row.get("paid_amount",0) or 0)>0:
                kayak_details.append({"captain_id":None,"captain_name":wage_row["captain_name"],
                    "kayak_operations":0,"kayak_payments":0,
                    "kayak_paid":round(float(wage_row["paid_amount"] or 0),2)})
        return {"customers":[dict(x) for x in customers],
                "rowing_captains":[dict(x) for x in rowing if x["rowing_sessions"]],
                "kayak_captains":sorted(kayak_details,key=lambda x:(x.get("captain_name") or "").casefold()),
                "activities":[dict(x) for x in activities if x["operations"]]}


def _access_odbc_driver(drivers):
    """Choose the installed Access ODBC driver for either ACCDB or MDB."""
    return next((x for x in drivers if "Microsoft Access Driver" in x and
                 ("accdb" in x.lower() or "mdb" in x.lower())), None)


def _load_pyodbc():
    try:
        import pyodbc
        return pyodbc
    except ImportError as exc:
        raise RuntimeError(
            "مكوّن قراءة Access (pyodbc) غير موجود في نسخة البرنامج. "
            "شغّل run_windows.bat لتثبيت متطلبات التشغيل، أو أعد بناء نسخة التثبيت بعد تحديثها."
        ) from exc


def inspect_access_tables(source_path):
    """List user tables and row/column counts in an Access file, read-only."""
    pyodbc = _load_pyodbc()
    source=Path(source_path)
    if not source.exists(): raise FileNotFoundError(source)
    drivers=pyodbc.drivers()
    driver=_access_odbc_driver(drivers)
    if not driver:
        raise RuntimeError("لم يتم العثور على تعريف Microsoft Access ODBC ‏64-bit. ثبّت Microsoft Access Database Engine 64-bit، وتأكد من توافقه مع Python.")
    conn=pyodbc.connect(f"DRIVER={{{driver}}};DBQ={source};READONLY=TRUE;",autocommit=True)
    try:
        cur=conn.cursor(); result=[]
        names=sorted({r.table_name for r in cur.tables(tableType="TABLE") if not r.table_name.startswith(("MSys","~"))})
        for name in names:
            cols=list(cur.columns(table=name))
            try: rows=cur.execute('SELECT COUNT(*) FROM "'+name.replace('"','""')+'"').fetchone()[0]
            except Exception: rows=0
            result.append({"table":name,"rows":int(rows or 0),"columns":len(cols)})
        return result
    finally: conn.close()


def import_access_raw(source_path,destination_path,table_names=None):
    """Read-only ACCDB/MDB import into legacy_* tables; preserves source rows without mapping them."""
    pyodbc = _load_pyodbc()
    source=Path(source_path); dest=Path(destination_path)
    if not source.exists(): raise FileNotFoundError(source)
    if dest.exists(): raise FileExistsError("Destination exists; choose a new file.")
    drivers=pyodbc.drivers()
    driver=_access_odbc_driver(drivers)
    if not driver:
        raise RuntimeError("لم يتم العثور على تعريف Microsoft Access ODBC ‏64-bit لملفات ACCDB/MDB. ثبّت Microsoft Access Database Engine 64-bit.")
    src=pyodbc.connect(f"DRIVER={{{driver}}};DBQ={source};READONLY=TRUE;",autocommit=True)
    dst=sqlite3.connect(dest)
    report={"source":str(source),"tables":[],"warnings":["Raw table copy only: operational mapping and balance reconciliation remain required."]}
    try:
        cur=src.cursor()
        tables=sorted({r.table_name for r in cur.tables(tableType="TABLE") if not r.table_name.startswith(("MSys","~"))})
        if table_names is not None:
            requested=set(table_names)
            unknown=requested-set(tables)
            if unknown: raise ValueError("جداول غير موجودة في قاعدة Access: "+", ".join(sorted(unknown)))
            tables=[name for name in tables if name in requested]
        for name in tables:
            cols=list(cur.columns(table=name))
            if not cols: continue
            outname="legacy_"+re.sub(r"\W+","_",name)
            colnames=[x.column_name for x in cols]
            defs=[]
            for col in cols:
                typ=(col.type_name or "").lower()
                st="INTEGER" if any(k in typ for k in ("int","counter","bit","yesno")) else "REAL" if any(k in typ for k in ("double","single","float","decimal","currency","numeric")) else "BLOB" if any(k in typ for k in ("binary","ole")) else "TEXT"
                defs.append('"'+col.column_name.replace('"','""')+'" '+st)
            dst.execute('CREATE TABLE "'+outname+'" ('+",".join(defs)+")")
            sc=src.cursor(); sc.execute('SELECT * FROM "'+name.replace('"','""')+'"')
            count=0; ins='INSERT INTO "'+outname+'" VALUES ('+",".join("?" for _ in colnames)+")"
            while True:
                batch=sc.fetchmany(500)
                if not batch: break
                values=[]
                for row in batch:
                    vals=[]
                    for v in row:
                        if isinstance(v,(datetime,date)): v=v.isoformat()
                        elif v is not None and not isinstance(v,(str,int,float,bytes)): v=str(v)
                        vals.append(v)
                    values.append(vals)
                dst.executemany(ins,values); count+=len(values)
            dst.commit()
            report["tables"].append({"access_table":name,"sqlite_table":outname,"rows":count,"columns":len(colnames)})
        report["table_count"]=len(report["tables"])
        report["row_count"]=sum(x["rows"] for x in report["tables"])
        report["status"]="COPIED_RAW_NOT_YET_MAPPED"
        dest.with_name("access_import_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        return report
    except Exception:
        dst.close()
        try: dest.unlink()
        except: pass
        raise
    finally:
        src.close(); dst.close()


def inspect_excel_workbook(source_path):
    """Return a safe, read-only summary of workbook sheets and dimensions."""
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("مكتبة openpyxl غير مثبتة. أعد تثبيت متطلبات البرنامج.") from exc
    source=Path(source_path)
    if not source.exists(): raise FileNotFoundError(source)
    wb=load_workbook(source, read_only=True, data_only=True)
    try:
        sheets=[]
        for ws in wb.worksheets:
            rows=ws.iter_rows(values_only=True)
            header=next(rows, None)
            if header is None: continue
            nonempty=sum(1 for x in header if x is not None and str(x).strip())
            count=sum(1 for row in rows if any(v is not None for v in row))
            if nonempty or count: sheets.append({"sheet":ws.title,"columns":nonempty,"rows":count,"headers":[str(x or "") for x in header]})
        return {"source":str(source),"sheet_count":len(sheets),"sheets":sheets}
    finally: wb.close()

def analyze_historical_excel(source_path, sheet_names=None):
    """Read-only preflight for historical workbook sheets; never writes live records."""
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("مكتبة openpyxl غير مثبتة. أعد تثبيت متطلبات البرنامج.") from exc
    source=Path(source_path)
    if not source.exists(): raise FileNotFoundError(source)
    wb=load_workbook(source,read_only=True,data_only=True)
    aliases={
        "date": {"date","transactiondate","revenuedate","expensedate","saledate","التاريخ","تاريخ","تاريخ الحركة","تاريخ الايراد","تاريخ الإيراد","تاريخ المصروف","تاريخ الاشتراك"},
        "amount": {"amount","total","totalamount","netamount","value","المبلغ","القيمة","الاجمالي","الإجمالي","صافي المبلغ","قيمة الاشتراك","قيمة الإيراد","قيمة المصروف"},
        "name": {"customer","customername","member","membername","name","اسم العميل","اسم العضو","العميل","العضو","الاسم"},
        "description": {"description","details","item","البيان","الوصف","التفاصيل","النشاط"},
    }
    def norm(v):
        return re.sub(r"[\s_\-]+","",str(v or "").strip().lower())
    def parse_date(v):
        if isinstance(v,(datetime,date)): return v.date().isoformat() if isinstance(v,datetime) else v.isoformat()
        raw=str(v or "").strip()
        for fmt in ("%Y-%m-%d","%d/%m/%Y","%d-%m-%Y","%m/%d/%Y","%Y/%m/%d","%d.%m.%Y"):
            try:return datetime.strptime(raw[:10],fmt).date().isoformat()
            except ValueError:pass
        return None
    def parse_amount(v):
        if isinstance(v,(int,float)): return float(v)
        raw=str(v or "").strip().replace(",","").replace("٬","").replace("جنيه","" ).replace("EGP","").strip()
        try:return float(raw)
        except (TypeError,ValueError):return None
    results=[]
    try:
        selected=set(sheet_names) if sheet_names is not None else None
        for ws in wb.worksheets:
            if selected is not None and ws.title not in selected: continue
            iterator=ws.iter_rows(values_only=True); header=next(iterator,None)
            if not header: continue
            headers=[norm(x) for x in header]
            idx={key:next((i for i,h in enumerate(headers) if h in {norm(a) for a in vals}),None) for key,vals in aliases.items()}
            joined=" ".join([norm(ws.title),*headers])
            if any(x in joined for x in ("اشتراك","subscription","sessionscount","عددالجلسات")): kind="SUBSCRIPTION"
            elif any(x in joined for x in ("مصروف","expense","paymentout")): kind="EXPENSE"
            elif any(x in joined for x in ("ايراد","إيراد","revenue","تحصيل")): kind="REVENUE"
            else: kind="UNKNOWN"
            issues=[]; seen=set(); duplicates=0; invalid_date=0; invalid_amount=0; valid=0; checked=0; total=0.0
            for row_no,row in enumerate(iterator,start=2):
                if not any(v is not None and str(v).strip() for v in row): continue
                checked+=1
                d=parse_date(row[idx["date"]]) if idx["date"] is not None and idx["date"]<len(row) else None
                a=parse_amount(row[idx["amount"]]) if idx["amount"] is not None and idx["amount"]<len(row) else None
                if d is None: invalid_date+=1
                if a is None or a<=0: invalid_amount+=1
                if d and a is not None and a>0:
                    valid+=1; total+=a
                    name=str(row[idx["name"]] or "").strip() if idx["name"] is not None and idx["name"]<len(row) else ""
                    desc=str(row[idx["description"]] or "").strip() if idx["description"] is not None and idx["description"]<len(row) else ""
                    fingerprint=(d,round(a,2),norm(name),norm(desc))
                    if fingerprint in seen: duplicates+=1
                    seen.add(fingerprint)
            if idx["date"] is None: issues.append("لم يتم التعرف على عمود التاريخ")
            if idx["amount"] is None: issues.append("لم يتم التعرف على عمود المبلغ")
            if kind=="UNKNOWN": issues.append("نوع الحركة غير محدد؛ يلزم اختيار نوع الجدول يدويًا")
            if duplicates: issues.append(f"يوجد {duplicates} صف مكرر محتمل داخل الورقة")
            if invalid_date: issues.append(f"يوجد {invalid_date} صف بتاريخ غير مفهوم أو فارغ")
            if invalid_amount: issues.append(f"يوجد {invalid_amount} صف بمبلغ غير صالح أو غير موجب")
            results.append({"sheet":ws.title,"suggested_type":kind,"rows_checked":checked,"valid_rows":valid,"possible_duplicates":duplicates,"invalid_dates":invalid_date,"invalid_amounts":invalid_amount,"valid_amount_total":round(total,2),"columns":{"date":header[idx["date"]] if idx["date"] is not None else None,"amount":header[idx["amount"]] if idx["amount"] is not None else None},"issues":issues,"status":"READY_FOR_MANUAL_MAPPING" if valid and idx["date"] is not None and idx["amount"] is not None and kind!="UNKNOWN" and not duplicates and not invalid_date and not invalid_amount else "REVIEW_REQUIRED"})
        return {"source":str(source),"sheet_count":len(results),"sheets":results,"safe_to_post":False,"notice":"تحليل مبدئي فقط؛ لا يتم إنشاء أو ترحيل أي حركة مالية تلقائيًا."}
    finally: wb.close()

def import_excel_raw(source_path,destination_path,sheet_names=None):
    """Copy workbook sheets into a separate SQLite legacy database; never map to live tables."""
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("مكتبة openpyxl غير مثبتة. أعد تثبيت متطلبات البرنامج.") from exc
    source=Path(source_path); dest=Path(destination_path)
    if not source.exists(): raise FileNotFoundError(source)
    if dest.exists(): raise FileExistsError("Destination exists; choose a new file.")
    wb=load_workbook(source,read_only=True,data_only=True)
    dst=sqlite3.connect(dest)
    report={"source":str(source),"sheets":[],"warnings":["Raw copy only: review columns, duplicates and mappings before operational import. Financial rows are not posted to the journal."]}
    try:
        selected=set(sheet_names) if sheet_names is not None else None
        available={ws.title for ws in wb.worksheets}
        if selected is not None and selected-available:
            raise ValueError("أوراق غير موجودة في ملف Excel: "+", ".join(sorted(selected-available)))
        for ws in wb.worksheets:
            if selected is not None and ws.title not in selected: continue
            iterator=ws.iter_rows(values_only=True)
            header=next(iterator,None)
            if header is None: continue
            raw=[str(v).strip() if v is not None and str(v).strip() else f"column_{i+1}" for i,v in enumerate(header)]
            names=[]; seen={}
            for name in raw:
                base=name[:120]; seen[base]=seen.get(base,0)+1
                names.append(base if seen[base]==1 else f"{base}_{seen[base]}")
            if not any(v is not None for v in header):
                # Preserve a sheet with no header by treating its first row as data columns.
                names=[f"column_{i+1}" for i in range(len(header))]
            safe=re.sub(r"\W+","_",ws.title,flags=re.UNICODE).strip("_") or "sheet"
            out="legacy_"+safe[:80]
            suffix=2; base=out
            while dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(out,)).fetchone():
                out=f"{base}_{suffix}"; suffix+=1
            defs=",".join('"'+n.replace('"','""')+'" TEXT' for n in names)
            dst.execute(f'CREATE TABLE "{out}" ({defs})')
            count=0; batch=[]
            for row in iterator:
                vals=list(row[:len(names)])+[None]*max(0,len(names)-len(row))
                if not any(v is not None for v in vals): continue
                batch.append([v.isoformat() if isinstance(v,(datetime,date)) else (str(v) if v is not None else None) for v in vals])
                if len(batch)>=500:
                    dst.executemany(f'INSERT INTO "{out}" VALUES ({",".join("?" for _ in names)})',batch); count+=len(batch); batch=[]
            if batch:
                dst.executemany(f'INSERT INTO "{out}" VALUES ({",".join("?" for _ in names)})',batch); count+=len(batch)
            report["sheets"].append({"sheet":ws.title,"sqlite_table":out,"rows":count,"columns":len(names)})
        dst.commit()
        report["sheet_count"]=len(report["sheets"]); report["row_count"]=sum(x["rows"] for x in report["sheets"]); report["status"]="COPIED_RAW_NOT_YET_MAPPED"
        dest.with_name(dest.stem+"_import_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        return report
    except Exception:
        dst.close()
        try: dest.unlink()
        except OSError: pass
        raise
    finally:
        wb.close(); dst.close()


def close_accounting_period_checked(date_from, date_to, user_id, note="", path=DB_PATH):
    """Stage 60: close only after daily captain controls and accounting integrity pass."""
    try:
        start=date.fromisoformat(str(date_from)); end=date.fromisoformat(str(date_to))
    except (TypeError,ValueError):
        raise ValueError("تواريخ الفترة غير صحيحة؛ استخدم YYYY-MM-DD.")
    if start>end:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    if start.isoformat()<ACCOUNTING_START_DATE:
        raise ValueError(f"بداية الفترة لا تسبق بداية النظام {ACCOUNTING_START_DATE}.")
    from datetime import timedelta
    day=start
    blockers=[]
    while day<=end:
        readiness=get_day_close_readiness(day.isoformat(),path)
        if not readiness["ready"]:
            if readiness["missing_kayak_rates"]:
                blockers.append(f"{day.day:02d}-{day.month:02d}-{day.year:04d}: إيرادات كاياك بلا أجور كباتن ({', '.join(str(x['revenue_id']) for x in readiness['missing_kayak_rates'])})")
        day += timedelta(days=1)
    control=posted_period_control(start.isoformat(),end.isoformat(),path)
    if control["unposted_entries"] or control["unbalanced_posted_entries"] or abs(control["difference"])>0.009:
        blockers.append("دفتر اليومية يحتوي قيودًا غير مرحلة أو غير متوازنة أو فرقًا بين المدين والدائن")
    integrity=accounting_integrity_review(start.isoformat(),end.isoformat(),path)
    if not integrity["ok"]:
        blockers.append("فشل فحص سلامة قاعدة البيانات أو العلاقات أو تصنيف الحسابات أو القيود")
    reconciliation=collection_account_reconciliation(start.isoformat(),end.isoformat(),path)
    mismatches=[x for x in reconciliation if x["status"]!="مطابق"]
    if mismatches:
        blockers.append("توجد فروق بين حركات التحصيل/الصرف ودفتر اليومية: "+", ".join(f"{x['account_code']} ({x['difference']:,.2f} ج.م)" for x in mismatches))
    if blockers:
        raise ValueError("تعذر الإقفال. عالج الملاحظات التالية أولًا:\n- "+"\n- ".join(blockers))
    return close_accounting_period(start.isoformat(),end.isoformat(),user_id,note,path)


def accounting_period_status(target_date, path=DB_PATH):
    """Return the covering accounting-period state; dates are ISO YYYY-MM-DD."""
    date.fromisoformat(target_date)
    with get_connection(path) as c:
        row=c.execute("SELECT * FROM accounting_periods WHERE date_from<=? AND date_to>=? ORDER BY date_from DESC LIMIT 1",(target_date,target_date)).fetchone()
        return dict(row) if row else {"status":"OPEN","date_from":None,"date_to":None}


def close_accounting_period(date_from, date_to, user_id, note="", path=DB_PATH):
    """Close a date range only when no posted unbalanced journal exists in it."""
    start=date.fromisoformat(date_from); end=date.fromisoformat(date_to)
    if start>end: raise ValueError("تاريخ بداية الفترة يجب ألا يتجاوز تاريخ نهايتها.")
    with get_connection(path) as c:
        overlap=c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND NOT(date_to<? OR date_from>?) LIMIT 1",(date_from,date_to)).fetchone()
        if overlap: raise ValueError("توجد فترة مغلقة تتداخل مع النطاق المحدد.")
        bad=c.execute("""SELECT j.journal_id FROM journal_entries j LEFT JOIN journal_lines l ON l.journal_id=j.journal_id
          WHERE j.is_posted=1 AND j.journal_date BETWEEN ? AND ? GROUP BY j.journal_id
          HAVING COUNT(l.line_id)=0 OR ABS(COALESCE(SUM(l.debit),0)-COALESCE(SUM(l.credit),0))>0.005 LIMIT 1""",(date_from,date_to)).fetchone()
        if bad: raise ValueError(f"لا يمكن الإغلاق: يوجد قيد مرحّل غير متوازن أو بلا تفاصيل (رقم {bad[0]}).")
        c.execute("INSERT INTO accounting_periods(date_from,date_to,status,closed_by,closed_at,note) VALUES(?,?,'CLOSED',?,CURRENT_TIMESTAMP,?)",(date_from,date_to,user_id,note))
        pid=c.execute("SELECT last_insert_rowid()").fetchone()[0]
        audit(c,user_id,"CLOSE_ACCOUNTING_PERIOD","accounting_periods",pid,f"{date_from} إلى {date_to}; {note}")
        return pid


def reopen_accounting_period(period_id, user_id, reason, path=DB_PATH):
    if not reason or not reason.strip(): raise ValueError("سبب إعادة فتح الفترة مطلوب.")
    with get_connection(path) as c:
        row=c.execute("SELECT status FROM accounting_periods WHERE period_id=?",(period_id,)).fetchone()
        if not row: raise ValueError("الفترة غير موجودة.")
        if row[0] != 'CLOSED': raise ValueError("الفترة ليست مغلقة.")
        c.execute("UPDATE accounting_periods SET status='OPEN',reopened_by=?,reopened_at=CURRENT_TIMESTAMP,note=COALESCE(note,'') || ? WHERE period_id=?",(user_id," | إعادة فتح: "+reason.strip(),period_id))
        audit(c,user_id,"REOPEN_ACCOUNTING_PERIOD","accounting_periods",period_id,reason.strip())


def list_accounting_periods(path=DB_PATH):
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("SELECT * FROM accounting_periods ORDER BY date_from DESC")]


def log_whatsapp_message(recipient_type, recipient_id, phone, message_text, send_mode, user_id, status="PREPARED", provider_message_id=None, error_text=None, path=DB_PATH):
    if recipient_type not in ("CUSTOMER", "CAPTAIN"): raise ValueError("نوع المستلم غير صحيح.")
    if send_mode not in ("MANUAL", "CLOUD_API"): raise ValueError("طريقة الإرسال غير صحيحة.")
    with get_connection(path) as c:
        cur=c.execute("INSERT INTO whatsapp_messages(recipient_type,recipient_id,phone,message_text,send_mode,status,provider_message_id,error_text,created_by,sent_at) VALUES(?,?,?,?,?,?,?,?,?,CASE WHEN ?='SENT' THEN CURRENT_TIMESTAMP END)",
            (recipient_type,int(recipient_id),phone,message_text,send_mode,status,provider_message_id,error_text,user_id,status))
        mid=cur.lastrowid
        audit(c,user_id,"WHATSAPP_MESSAGE_"+status,"whatsapp_messages",mid,f"{recipient_type}:{recipient_id}; mode={send_mode}; phone={phone}")
        return mid


def whatsapp_message_history(limit=500, path=DB_PATH):
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("SELECT * FROM whatsapp_messages ORDER BY message_id DESC LIMIT ?",(int(limit),))]


# Stage 49: audited corrections for captain wage payments (kayak and rowing).
CAPTAIN_PAYMENT_CORRECTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS captain_payment_corrections(
 correction_id INTEGER PRIMARY KEY AUTOINCREMENT,
 payment_id INTEGER NOT NULL UNIQUE REFERENCES captain_payments(payment_id),
 correction_date TEXT NOT NULL, reason TEXT NOT NULL,
 old_values TEXT NOT NULL, new_values TEXT NOT NULL,
 reversal_journal_ids TEXT NOT NULL, replacement_journal_ids TEXT NOT NULL,
 created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

def _ensure_stage49_schema(c):
    c.executescript(CAPTAIN_PAYMENT_CORRECTION_SCHEMA)

def correct_captain_payment(payment_id, changes, correction_date, reason, user_id, path=DB_PATH):
    """Atomically correct a captain payout, its linked expense (kayak), and journal."""
    import json
    allowed={'payment_date','amount','payment_account_code','notes'}
    if not isinstance(changes,dict) or not changes or set(changes)-allowed:
        raise ValueError('حدد حقول تصحيح أجر مسموح بها فقط: التاريخ أو المبلغ أو حساب الصرف أو الملاحظات.')
    reason=str(reason or '').strip() or 'تعديل إداري دون طلب سبب من المستخدم.'
    try: correction_day=date.fromisoformat(str(correction_date))
    except (TypeError,ValueError): raise ValueError('تاريخ التصحيح غير صحيح؛ استخدم YYYY-MM-DD.')
    if correction_day.isoformat()!=str(correction_date): raise ValueError('تاريخ التصحيح غير صحيح؛ استخدم YYYY-MM-DD.')
    with get_connection(path) as c:
        c.execute('BEGIN IMMEDIATE')
        _ensure_stage49_schema(c)
        _stage47_check_date(c,str(correction_date),'تاريخ التصحيح')
        row=c.execute('SELECT p.*,cp.captain_name FROM captain_payments p JOIN captains cp USING(captain_id) WHERE payment_id=?',(int(payment_id),)).fetchone()
        if not row: raise ValueError('سجل أجر الكابتن غير موجود.')
        if c.execute('SELECT 1 FROM captain_payment_corrections WHERE payment_id=?',(int(payment_id),)).fetchone():
            raise ValueError('سبق تصحيح سجل أجر الكابتن؛ يلزم إجراء مراجعة مستقلة.')
        old=dict(row); new=dict(old); new.update(changes)
        _stage47_check_date(c,str(old['payment_date']),'تاريخ الصرف الأصلي')
        _stage47_check_date(c,str(new['payment_date']),'تاريخ الصرف بعد التصحيح')
        amount=round(float(new['amount']),2)
        if amount<=0: raise ValueError('مبلغ الأجر يجب أن يكون أكبر من صفر.')
        account=str(new['payment_account_code'])
        if account != '101':
            raise ValueError('وفق القاعدة الثابتة للأكاديمية، جميع أجور الكباتن تُصرف نقدًا من الصندوق 101 فقط؛ لا يمكن حفظ تصحيح على حساب دفع آخر.')
        if not c.execute("SELECT 1 FROM accounts WHERE account_code='101' AND is_active=1").fetchone():
            raise ValueError('حساب النقدية بالصندوق 101 غير موجود أو غير نشط؛ أوقفنا التصحيح دون تغيير السجل.')
        if row['wage_type']=='ROWING_MONTHLY':
            pay_day=date.fromisoformat(str(new['payment_date']))
            month_start=pay_day.replace(day=1).isoformat()
            next_month=date(pay_day.year+1,1,1) if pay_day.month==12 else date(pay_day.year,pay_day.month+1,1)
            month_end=date.fromordinal(next_month.toordinal()-1).isoformat()
            if 'payment_date' in changes and pay_day.isoformat()!=month_end:
                raise ValueError(f'تاريخ صرف التجديف الشهري يجب أن يكون آخر يوم في الشهر ({month_end}).')
            # Monthly amount is an explicitly approved amount already paid in full.
            # Do not cap it by session-rate accrual or create a pending liability.
            journal_type='ROWING_WAGE_SETTLEMENT'
            expected_debit='5102'
            expense=None
        elif row['wage_type']=='KAYAK_DAILY':
            if row['expense_id']:
                # Historical direct-expense payout. Preserve its source link for audit.
                expense=c.execute('SELECT * FROM expenses WHERE expense_id=?',(row['expense_id'],)).fetchone()
                if not expense: raise ValueError('سجل مصروف أجر الكاياك المرتبط غير موجود.')
                if abs(float(expense['amount'])-float(row['amount']))>0.009 or expense['expense_date']!=row['payment_date'] or expense['expense_account_code']!='5101':
                    raise ValueError('بيانات مصروف أجر الكاياك لا تطابق سجل الصرف؛ يلزم فحص يدوي قبل التصحيح.')
                linked_count=c.execute('SELECT COUNT(*) FROM captain_payments WHERE expense_id=?',(row['expense_id'],)).fetchone()[0]
                if linked_count!=1: raise ValueError('مصروف الأجر مرتبط بأكثر من سجل؛ يلزم فحص يدوي قبل التصحيح.')
                journal_type='CAPTAIN_WAGE'
                expected_debit='5101'
            else:
                # Current daily payout: it must match the accrued rate on the same operation date.
                expense=None
                accrued=float(c.execute("""SELECT COALESCE(SUM(k.rate),0) FROM kayak_operation_captains k
                    JOIN revenues r ON r.revenue_id=k.revenue_id
                    WHERE k.captain_id=? AND date(r.revenue_date)=date(?)""",
                    (row['captain_id'],new['payment_date'])).fetchone()[0] or 0)
                other_paid=float(c.execute("""SELECT COALESCE(SUM(amount),0) FROM captain_payments
                    WHERE captain_id=? AND wage_type='KAYAK_DAILY' AND payment_date=? AND payment_id<>? AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=captain_payments.payment_id)""",
                    (row['captain_id'],new['payment_date'],int(payment_id))).fetchone()[0] or 0)
                full_due=round(accrued-other_paid,2)
                if full_due<=0 or abs(amount-full_due)>0.009:
                    raise ValueError(f'يجب أن يطابق أجر الكاياك ريت التشغيل في نفس اليوم بالكامل ({max(0,full_due):.2f} جنيه).')
                journal_type='KAYAK_WAGE_SETTLEMENT'
                expected_debit='5101'
        else:
            raise ValueError('نوع أجر الكابتن غير معروف؛ لا يمكن تصحيحه آليًا.')
        journals=c.execute('SELECT journal_id FROM journal_entries WHERE transaction_type=? AND reference_id=? AND is_posted=1 ORDER BY journal_id',(journal_type,int(payment_id))).fetchall()
        if len(journals)!=1: raise ValueError('يجب وجود قيد مرحّل واحد فقط مرتبط بسجل الأجر؛ أوقفنا التصحيح للمراجعة.')
        original_journal=c.execute('SELECT journal_date FROM journal_entries WHERE journal_id=?',(int(journals[0]['journal_id']),)).fetchone()
        if original_journal['journal_date']!=row['payment_date']:
            raise ValueError('تاريخ القيد لا يطابق تاريخ سجل الأجر؛ يلزم فحص يدوي قبل التصحيح.')
        journal_lines=c.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?',(int(journals[0]['journal_id']),)).fetchall()
        total_debit=round(sum(float(x['debit']) for x in journal_lines),2)
        total_credit=round(sum(float(x['credit']) for x in journal_lines),2)
        if len(journal_lines)<2 or total_debit<=0 or abs(total_debit-total_credit)>0.009:
            raise ValueError('القيد الأصلي غير متوازن؛ يجب معالجة سلامته أولاً.')
        debit_map={x['account_code']:round(float(x['debit']),2) for x in journal_lines if float(x['debit'])>0.009}
        credit_map={x['account_code']:round(float(x['credit']),2) for x in journal_lines if float(x['credit'])>0.009}
        if debit_map!={expected_debit:round(float(row['amount']),2)} or credit_map!={str(row['payment_account_code']):round(float(row['amount']),2)}:
            raise ValueError('القيد الأصلي لا يطابق مبلغ وحساب سجل الأجر؛ أوقفنا التصحيح للمراجعة.')
        journal_id=int(journals[0]['journal_id'])
        c.execute('UPDATE captain_payments SET payment_date=?,amount=?,payment_account_code=?,notes=? WHERE payment_id=?',
                  (new['payment_date'],amount,account,new.get('notes',''),int(payment_id)))
        if row['wage_type']=='KAYAK_DAILY':
            if row['expense_id']:
                split={'101':(amount,0,0,0),'102':(0,amount,0,0),'103':(0,0,0,amount),'104':(0,0,amount,0)}[account]
                c.execute('UPDATE expenses SET expense_date=?,amount=?,cash_amount=?,bank_amount=?,vodafone_amount=?,other_bank_amount=?,description=? WHERE expense_id=?',
                          (new['payment_date'],amount,*split,'أجر كابتن كاياك',int(row['expense_id'])))
                description='أجر كابتن كاياك'
            else:
                description='صرف ريت كابتن كاياك اليومي نقدًا'
            lines=[(expected_debit,amount,0),(account,0,amount)]
        else:
            lines=[(expected_debit,amount,0),(account,0,amount)]
            description='صرف مستحقات ريت التجديف الشهرية نقدًا'
        # User-approved policy: edit the original journal in place; never create reversal/replacement entries.
        update_original_journal_in_transaction(c,journal_id,new['payment_date'],description,lines,user_id)
        reversal_journal_ids=[]
        replacement_journal_ids=[]
        old_values={'payment':{k:old.get(k) for k in ('payment_date','amount','payment_account_code','notes','wage_type','captain_id')}}
        new_values={'payment':{k:new.get(k) for k in ('payment_date','amount','payment_account_code','notes','wage_type','captain_id')}}
        if row['wage_type']=='KAYAK_DAILY' and row['expense_id']:
            old_values['expense']={k:expense[k] for k in ('expense_date','amount','cash_amount','bank_amount','vodafone_amount','other_bank_amount','expense_account_code')}
            split={'101':(amount,0,0,0),'102':(0,amount,0,0),'103':(0,0,0,amount),'104':(0,0,amount,0)}[account]
            new_values['expense']={'expense_date':new['payment_date'],'amount':amount,'cash_amount':split[0],
                'bank_amount':split[1],'vodafone_amount':split[2],'other_bank_amount':split[3],'expense_account_code':'5101'}
        c.execute('INSERT INTO captain_payment_corrections(payment_id,correction_date,reason,old_values,new_values,reversal_journal_ids,replacement_journal_ids,created_by) VALUES(?,?,?,?,?,?,?,?)',
                  (int(payment_id),str(correction_date),reason,json.dumps(old_values,ensure_ascii=False,default=str),json.dumps(new_values,ensure_ascii=False,default=str),json.dumps(reversal_journal_ids),json.dumps(replacement_journal_ids),user_id))
        audit(c,user_id,'CORRECT_CAPTAIN_PAYMENT_IN_PLACE','captain_payments',int(payment_id),f'{reason}; reversals={reversal_journal_ids}; replacements={replacement_journal_ids}')
        return {'payment_id':int(payment_id),'updated_journal_ids':[journal_id],'reversal_journal_ids':[],'replacement_journal_ids':[], 'old_values':old_values,'new_values':new_values}

def captain_payment_correction_history(payment_id=None,path=DB_PATH):
    with get_connection(path) as c:
        _ensure_stage49_schema(c)
        sql='SELECT * FROM captain_payment_corrections'; params=[]
        if payment_id is not None: sql+=' WHERE payment_id=?'; params.append(int(payment_id))
        sql+=' ORDER BY correction_id DESC'
        return [dict(r) for r in c.execute(sql,params).fetchall()]

def cancel_captain_payment(payment_id, cancellation_date=None, reason=None, user_id=None, path=DB_PATH):
    """Cancel a captain payout without deleting history: zero the active paid amount and post an exact reversal."""
    cancellation_date = str(cancellation_date or date.today().isoformat())
    try:
        parsed = date.fromisoformat(cancellation_date)
    except (TypeError, ValueError):
        raise ValueError("تاريخ إلغاء الصرف غير صحيح؛ استخدم YYYY-MM-DD.")
    if parsed.isoformat() != cancellation_date:
        raise ValueError("تاريخ إلغاء الصرف غير صحيح؛ استخدم YYYY-MM-DD.")
    reason = str(reason or "إلغاء صرف أجر كابتن بواسطة المدير").strip()
    if not reason:
        raise ValueError("يجب تسجيل سبب إلغاء الصرف.")
    # A verified backup is mandatory before any financial mutation.
    backup_path = create_backup(path)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        _stage47_check_date(c, cancellation_date, "تاريخ إلغاء صرف أجر الكابتن")
        row = c.execute("SELECT * FROM captain_payments WHERE payment_id=?", (int(payment_id),)).fetchone()
        if not row:
            raise ValueError("سجل صرف الكابتن غير موجود.")
        if c.execute("SELECT 1 FROM captain_payment_cancellations WHERE payment_id=?", (int(payment_id),)).fetchone():
            raise ValueError("سبق إلغاء عملية الصرف هذه؛ لا يسمح بإلغائها مرة أخرى.")
        if row["expense_id"] is not None:
            raise ValueError("هذا سجل تاريخي مرتبط بمصروف مباشر؛ لا يمكن إلغاؤه آليًا. يلزم فحصه محاسبيًا أولًا.")
        if c.execute("SELECT 1 FROM captain_payment_corrections WHERE payment_id=?", (int(payment_id),)).fetchone():
            raise ValueError("سبق تصحيح سجل الصرف؛ لا يمكن إلغاؤه آليًا بعد التصحيح.")
        expected_type = "KAYAK_WAGE_SETTLEMENT" if row["wage_type"] == "KAYAK_DAILY" else "ROWING_WAGE_SETTLEMENT" if row["wage_type"] == "ROWING_MONTHLY" else None
        if not expected_type:
            raise ValueError("نوع أجر الكابتن غير معروف.")
        journals = c.execute("SELECT * FROM journal_entries WHERE transaction_type=? AND reference_id=? AND is_posted=1", (expected_type, int(payment_id))).fetchall()
        if len(journals) != 1:
            raise ValueError("يجب وجود قيد صرف مرحّل واحد فقط؛ أوقفنا الإلغاء حفاظًا على سلامة الدفاتر.")
        original = journals[0]
        if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(str(original["journal_date"]),str(original["journal_date"]))).fetchone():
            raise ValueError("لا يمكن إلغاء صرف يقع قيده الأصلي داخل فترة محاسبية مغلقة.")
        if str(original["journal_date"]) != str(row["payment_date"]):
            raise ValueError("تاريخ القيد لا يطابق تاريخ الصرف؛ يلزم فحص يدوي.")
        lines = c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id", (int(original["journal_id"]),)).fetchall()
        debit = round(sum(float(x["debit"]) for x in lines), 2)
        credit = round(sum(float(x["credit"]) for x in lines), 2)
        amount = round(float(row["amount"]), 2)
        if len(lines) != 2 or debit <= 0 or abs(debit-credit) > 0.009 or abs(debit-amount) > 0.009:
            raise ValueError("قيد الصرف غير متوازن أو لا يطابق مبلغ السجل؛ أوقفنا الإلغاء.")
        # Cancellation deactivates the original journal; no reversal entry is posted.
        original_journal_id=int(original["journal_id"])
        c.execute("UPDATE journal_entries SET is_posted=0 WHERE journal_id=?",(original_journal_id,))
        # The legacy column is NOT NULL/UNIQUE. Store the original id as a compatibility pointer,
        # not as a reversal journal; the audit details explicitly record the in-place cancellation.
        c.execute("INSERT INTO captain_payment_cancellations(payment_id,cancellation_date,reason,original_amount,original_journal_id,reversal_journal_id,created_by) VALUES(?,?,?,?,?,?,?)",
            (int(payment_id), cancellation_date, reason, amount, original_journal_id, original_journal_id, user_id))
        c.execute("UPDATE captain_payments SET notes=CASE WHEN COALESCE(notes,'')='' THEN ? ELSE notes || ' | ' || ? END WHERE payment_id=?",
            (f"ملغي محاسبيًا بتاريخ {cancellation_date}", f"ملغي محاسبيًا بتاريخ {cancellation_date}", int(payment_id)))
        audit(c, user_id, "CANCEL_CAPTAIN_PAYMENT_IN_PLACE", "captain_payments", int(payment_id),
            f"original_amount={amount}; original_journal={original_journal_id}; no_reversal=true; backup={backup_path}; reason={reason}")
        return {"payment_id": int(payment_id), "original_amount": amount, "original_journal_id": original_journal_id,
                "reversal_journal_id": None, "backup_path": str(backup_path)}

# Stage 50: atomic subscription sale correction linked to the journal.
SUBSCRIPTION_CORRECTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS subscription_sale_corrections(
 correction_id INTEGER PRIMARY KEY AUTOINCREMENT,
 sale_id INTEGER NOT NULL UNIQUE REFERENCES subscription_sales(sale_id),
 correction_date TEXT NOT NULL, reason TEXT NOT NULL,
 old_values TEXT NOT NULL, new_values TEXT NOT NULL,
 reversal_journal_ids TEXT NOT NULL, replacement_journal_ids TEXT NOT NULL,
 created_by INTEGER REFERENCES users(user_id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
"""

def _ensure_stage50_schema(c):
    c.executescript(SUBSCRIPTION_CORRECTION_SCHEMA)

def correct_subscription_sale(sale_id, changes, correction_date, reason, user_id, path=DB_PATH):
    """Correct a posted subscription sale atomically with its reversal/replacement journal."""
    import json
    allowed={'sale_date','amount','payment_method','payment_account_code','customer_name','expiry_date'}
    if not isinstance(changes,dict) or not changes or set(changes)-allowed:
        raise ValueError('حقول تصحيح الاشتراك غير مسموح بها.')
    reason=str(reason or '').strip() or 'تعديل إداري دون طلب سبب من المستخدم.'
    try: d=date.fromisoformat(str(correction_date))
    except (TypeError,ValueError): raise ValueError('تاريخ التصحيح غير صحيح؛ استخدم YYYY-MM-DD.')
    if d.isoformat()!=str(correction_date): raise ValueError('تاريخ التصحيح غير صحيح؛ استخدم YYYY-MM-DD.')
    with get_connection(path) as c:
        c.execute('BEGIN IMMEDIATE')
        _ensure_stage47_schema(c); _ensure_stage50_schema(c)
        _stage47_check_date(c,str(correction_date),'تاريخ التصحيح')
        row=c.execute('SELECT * FROM subscription_sales WHERE sale_id=?',(int(sale_id),)).fetchone()
        if not row: raise ValueError('سجل الاشتراك غير موجود.')
        plan=c.execute('SELECT * FROM subscription_plans WHERE plan_id=?',(int(row['plan_id']),)).fetchone()
        if not plan: raise ValueError('خطة الاشتراك الأصلية غير موجودة؛ أوقفنا التصحيح لحماية التصنيف المحاسبي.')
        revenue_kind,revenue_account,revenue_label=_subscription_revenue_classification(plan)
        if c.execute('SELECT 1 FROM subscription_sale_corrections WHERE sale_id=?',(int(sale_id),)).fetchone():
            raise ValueError('سبق تصحيح هذا الاشتراك؛ يلزم فحص مستقل.')
        old=dict(row); new=dict(old); new.update(changes)
        _stage47_check_date(c,str(old['sale_date']),'تاريخ الاشتراك الأصلي')
        _stage47_check_date(c,str(new['sale_date']),'تاريخ الاشتراك بعد التصحيح')
        amount=round(float(new['amount']),2)
        if amount<=0: raise ValueError('قيمة الاشتراك يجب أن تكون أكبر من صفر.')
        method=str(new['payment_method']); account=str(new['payment_account_code'])
        if method not in {'Cash','Bank'}: raise ValueError('وسيلة سداد الاشتراك يجب أن تكون نقدي أو تحويل بنكي.')
        expected={'Cash':'101','Bank':'102'}[method]
        if account!=expected: raise ValueError('حساب التحصيل لا يطابق وسيلة السداد المختارة.')
        if not c.execute('SELECT 1 FROM accounts WHERE account_code=? AND is_active=1',(account,)).fetchone():
            raise ValueError('حساب التحصيل غير موجود أو غير نشط.')
        refunded=float(c.execute("SELECT COALESCE(SUM(amount),0) FROM refunds WHERE source_type='SUBSCRIPTION' AND source_id=?",(int(sale_id),)).fetchone()[0])
        if amount+0.009<refunded: raise ValueError(f'قيمة الاشتراك بعد التصحيح أقل من المردودات المسجلة ({refunded:.2f} جنيه).')
        linked=c.execute("SELECT journal_id,journal_date FROM journal_entries WHERE transaction_type='SUBSCRIPTION' AND reference_id=? AND is_posted=1 ORDER BY journal_id",(int(sale_id),)).fetchall()
        if len(linked)!=1: raise ValueError('يجب وجود قيد اشتراك مرحّل واحد فقط؛ أوقفنا التصحيح للمراجعة.')
        jid=int(linked[0]['journal_id'])
        if linked[0]['journal_date']!=row['sale_date']: raise ValueError('تاريخ القيد لا يطابق تاريخ الاشتراك.')
        lines=c.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?',(jid,)).fetchall()
        debit=round(sum(float(x['debit']) for x in lines),2); credit=round(sum(float(x['credit']) for x in lines),2)
        dmap={x['account_code']:round(float(x['debit']),2) for x in lines if float(x['debit'])>0.009}
        cmap={x['account_code']:round(float(x['credit']),2) for x in lines if float(x['credit'])>0.009}
        if len(lines)!=2 or abs(debit-credit)>0.009 or dmap!={row['payment_account_code']:round(float(row['amount']),2)} or cmap!={revenue_account:round(float(row['amount']),2)}:
            raise ValueError('القيد الأصلي لا يطابق تصنيف خطة الاشتراك أو غير متوازن؛ يلزم فحص يدوي.')
        update_fields={k:new[k] for k in changes}
        c.execute('UPDATE subscription_sales SET '+','.join(f'{k}=?' for k in update_fields)+' WHERE sale_id=?',tuple(update_fields.values())+(int(sale_id),))
        # Update the original journal in place; correction history remains separate from the journal.
        update_original_journal_in_transaction(c,jid,new['sale_date'],f'{revenue_label} – اشتراك رقم {sale_id}',
            [(account,amount,0),(revenue_account,0,amount)],user_id)
        c.execute("INSERT INTO subscription_sale_corrections(sale_id,correction_date,reason,old_values,new_values,reversal_journal_ids,replacement_journal_ids,created_by) VALUES(?,?,?,?,?,?,?,?)",
            (int(sale_id),str(correction_date),reason,json.dumps({k:old[k] for k in changes},ensure_ascii=False,default=str),json.dumps({k:new[k] for k in changes},ensure_ascii=False,default=str),'[]','[]',user_id))
        audit(c,user_id,'CORRECT_SUBSCRIPTION_SALE_IN_PLACE','subscription_sales',int(sale_id),f'{reason}; original_journal={jid}')
        return {'sale_id':int(sale_id),'updated_journal_ids':[jid],'reversal_journal_ids':[],'replacement_journal_ids':[]}

def subscription_sale_correction_history(sale_id=None,path=DB_PATH):
    with get_connection(path) as c:
        _ensure_stage50_schema(c)
        sql='SELECT * FROM subscription_sale_corrections'; params=[]
        if sale_id is not None: sql+=' WHERE sale_id=?'; params.append(int(sale_id))
        sql+=' ORDER BY correction_id DESC'
        return [dict(r) for r in c.execute(sql,params).fetchall()]


# Stage 77: daily operation opening and closing controls.
def open_daily_operation(activity_code, operation_date, user_id=None, opening_notes=None, path=DB_PATH):
    """Open one Kayak or Rowing operating day; never silently reopen a closed day."""
    from datetime import date as _date
    code=str(activity_code or '').strip().upper()
    if code not in {'KAYAKING','ROWING'}:
        raise ValueError('النشاط يجب أن يكون KAYAKING أو ROWING.')
    try:
        parsed=_date.fromisoformat(str(operation_date))
    except (TypeError,ValueError):
        raise ValueError('تاريخ التشغيل غير صحيح؛ استخدم YYYY-MM-DD.')
    if parsed.isoformat()!=str(operation_date):
        raise ValueError('تاريخ التشغيل غير صحيح؛ استخدم YYYY-MM-DD.')
    with get_connection(path) as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT * FROM daily_operations WHERE activity_code=? AND operation_date=?',(code,parsed.isoformat())).fetchone()
        if row:
            if row['status']=='CLOSED':
                raise ValueError('تم إغلاق تشغيل هذا النشاط في هذا التاريخ؛ لا يمكن إعادة فتحه إلا بإجراء إداري موثق.')
            return dict(row)
        cur=c.execute('INSERT INTO daily_operations(activity_code,operation_date,opened_by,opening_notes) VALUES(?,?,?,?)',
                      (code,parsed.isoformat(),user_id,str(opening_notes or '').strip() or None))
        operation_id=cur.lastrowid
        audit(c,user_id,'OPEN_DAILY_OPERATION','daily_operations',operation_id,f'{code} {parsed.isoformat()}')
        return dict(c.execute('SELECT * FROM daily_operations WHERE operation_day_id=?',(operation_id,)).fetchone())

def close_daily_operation(operation_day_id, user_id=None, closing_notes=None, path=DB_PATH):
    """Close a daily operation only after checking outstanding Kayak permits."""
    with get_connection(path) as c:
        c.execute('BEGIN IMMEDIATE')
        day=c.execute('SELECT * FROM daily_operations WHERE operation_day_id=?',(int(operation_day_id),)).fetchone()
        if not day: raise ValueError('يوم التشغيل غير موجود.')
        if day['status']=='CLOSED': raise ValueError('يوم التشغيل مغلق بالفعل.')
        if day['activity_code']=='KAYAKING':
            outstanding=c.execute("SELECT COUNT(*) FROM operation_permits WHERE operation_date=? AND status='OPEN'",(day['operation_date'],)).fetchone()[0]
            if outstanding:
                raise ValueError(f'لا يمكن إغلاق يوم الكاياك: توجد {outstanding} أذون تشغيل مفتوحة.')
        c.execute("UPDATE daily_operations SET status='CLOSED',closed_at=CURRENT_TIMESTAMP,closed_by=?,closing_notes=? WHERE operation_day_id=? AND status='OPEN'",
                  (user_id,str(closing_notes or '').strip() or None,int(operation_day_id)))
        audit(c,user_id,'CLOSE_DAILY_OPERATION','daily_operations',int(operation_day_id),f"{day['activity_code']} {day['operation_date']}")
        return dict(c.execute('SELECT * FROM daily_operations WHERE operation_day_id=?',(int(operation_day_id),)).fetchone())

def get_daily_operation(activity_code, operation_date, path=DB_PATH):
    code=str(activity_code or '').strip().upper()
    with get_connection(path) as c:
        row=c.execute('SELECT * FROM daily_operations WHERE activity_code=? AND operation_date=?',(code,str(operation_date))).fetchone()
        return dict(row) if row else None

def list_daily_operations(date_from=None,date_to=None,path=DB_PATH):
    sql='SELECT * FROM daily_operations WHERE 1=1'; params=[]
    if date_from: sql+=' AND operation_date>=?'; params.append(str(date_from))
    if date_to: sql+=' AND operation_date<=?'; params.append(str(date_to))
    sql+=' ORDER BY operation_date DESC,activity_code'
    with get_connection(path) as c: return [dict(r) for r in c.execute(sql,params).fetchall()]


def delete_subscription_sale(sale_id, user_id=None, path=DB_PATH, reason="إلغاء بناءً على طلب الإدارة"):
    """Legacy delete API retained for UI compatibility; now performs a soft cancellation.

    The sale, attendance, original journal and journal lines are never physically deleted.
    The original journal is marked unposted and a separate cancellation record is retained.
    """
    sale_id=int(sale_id)
    reason=str(reason or '').strip()
    if not reason: raise ValueError("سبب إلغاء الاشتراك إلزامي.")
    day=date.today().isoformat()
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        sale=c.execute("SELECT * FROM subscription_sales WHERE sale_id=?",(sale_id,)).fetchone()
        if not sale: raise ValueError("اشتراك التجديف المطلوب غير موجود.")
        if str(sale["status"] or "").upper()=="CANCELLED" or c.execute("SELECT 1 FROM subscription_sale_cancellations WHERE sale_id=?",(sale_id,)).fetchone():
            raise ValueError("الاشتراك ملغى بالفعل.")
        sale_date=str(sale["sale_date"])
        if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(sale_date,sale_date)).fetchone():
            raise ValueError("لا يمكن إلغاء اشتراك داخل فترة محاسبية مقفلة.")
        if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(day,day)).fetchone():
            raise ValueError("تاريخ الإلغاء يقع داخل فترة محاسبية مقفلة.")
        journals=[int(r[0]) for r in c.execute("SELECT journal_id FROM journal_entries WHERE reference_id=? AND transaction_type IN ('SUBSCRIPTION','SUBSCRIPTION_SALE') AND is_posted=1 ORDER BY journal_id",(sale_id,)).fetchall()]
        if not journals: raise ValueError("لم يتم العثور على قيد أصلي نشط للاشتراك؛ أوقفنا الإلغاء حفاظاً على سلامة الدفاتر.")
        marks=','.join('?' for _ in journals)
        if c.execute(f"SELECT 1 FROM journal_corrections WHERE original_journal_id IN ({marks}) OR reversal_journal_id IN ({marks}) LIMIT 1",journals+journals).fetchone():
            raise ValueError("الاشتراك مرتبط بتصحيح محاسبي سابق؛ يلزم فحصه قبل الإلغاء.")
        for jid in journals:
            c.execute("UPDATE journal_entries SET is_posted=0 WHERE journal_id=?",(jid,))
            audit(c,user_id,"CANCEL_ORIGINAL_JOURNAL","journal_entries",jid,f"source=SUBSCRIPTION:{sale_id}; cancellation_date={day}; reason={reason}; no_reversal=true")
        c.execute("UPDATE subscription_sales SET status='CANCELLED' WHERE sale_id=?",(sale_id,))
        c.execute("INSERT INTO subscription_sale_cancellations(sale_id,cancellation_date,reason,original_journal_ids,created_by) VALUES(?,?,?,?,?)",(sale_id,day,reason,','.join(map(str,journals)),user_id))
        audit(c,user_id,"CANCEL_IN_PLACE","subscription_sales",sale_id,f"original_journals={journals}; attendance_retained=true; no_reversal=true; reason={reason}")
        return {"source_type":"SUBSCRIPTION","source_id":sale_id,"journal_count":len(journals),"attendance_count":int(c.execute("SELECT COUNT(*) FROM subscription_attendance WHERE sale_id=?",(sale_id,)).fetchone()[0]),"original_journal_ids":journals,"cancelled":True}


def delete_financial_source(source_type, source_id, user_id=None, path=DB_PATH, reason="إلغاء بناءً على طلب الإدارة"):
    """Legacy delete API retained for UI compatibility; never physically deletes financial data.

    Cancels the source in place after a verified SQLite backup. For kayak operations,
    operational assignments and already-paid captain wages remain historical records;
    only the original revenue journal is deactivated. No reversal journal is created.
    """
    source_type=str(source_type or '').strip().upper()
    if source_type not in {"REVENUE","EXPENSE"}: raise ValueError("نوع العملية غير مدعوم للإلغاء.")
    sid=int(source_id); reason=str(reason or '').strip()
    if not reason: raise ValueError("سبب إلغاء العملية إلزامي.")
    day=date.today().isoformat()
    backup_path=create_backup(path)
    table,pk,date_col,types=("revenues","revenue_id","revenue_date",("REVENUE","WAFFARHA_RECEIVABLE")) if source_type=="REVENUE" else ("expenses","expense_id","expense_date",("EXPENSE",))
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        source=c.execute(f"SELECT * FROM {table} WHERE {pk}=?",(sid,)).fetchone()
        if not source: raise ValueError("السجل المالي المطلوب غير موجود.")
        if source_type=="REVENUE" and int(source["is_cancelled"] or 0): raise ValueError("الإيراد ملغى بالفعل.")
        if source_type=="EXPENSE" and int(source["is_cancelled"] or 0): raise ValueError("المصروف ملغى بالفعل.")
        source_day=str(source[date_col])
        if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(source_day,source_day)).fetchone():
            raise ValueError("لا يمكن إلغاء عملية داخل فترة محاسبية مقفلة.")
        if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(day,day)).fetchone():
            raise ValueError("تاريخ الإلغاء يقع داخل فترة محاسبية مقفلة.")
        if c.execute("SELECT 1 FROM financial_source_cancellations WHERE source_type=? AND source_id=?",(source_type,sid)).fetchone():
            raise ValueError("هذه العملية ملغاة بالفعل.")
        if source_type=="REVENUE":
            linked=[]
            if c.execute("SELECT 1 FROM refunds WHERE source_type='REVENUE' AND source_id=? LIMIT 1",(sid,)).fetchone(): linked.append("مردودات")
            if c.execute("SELECT 1 FROM waffarha_collections WHERE revenue_id=? LIMIT 1",(sid,)).fetchone(): linked.append("تحصيلات وافرها")
            if c.execute("SELECT 1 FROM operation_permits WHERE reservation_id=? LIMIT 1",(source["reservation_id"],)).fetchone() if source["reservation_id"] is not None else False: linked.append("أذون تشغيل")
            if source["reservation_id"] is not None:
                reservation=c.execute("SELECT notes FROM reservations WHERE reservation_id=?",(int(source["reservation_id"]),)).fetchone()
                direct=bool(reservation and str(reservation["notes"] or "").startswith("نوع العملية:"))
                if not direct: linked.append("حجز مسبق")
            if linked: raise ValueError("لا يمكن إلغاء الإيراد قبل معالجة ارتباطاته التابعة: "+"، ".join(linked)+". لم يتم حذف أو تعديل أي سجل.")
        else:
            if c.execute("SELECT 1 FROM captain_payments WHERE expense_id=? LIMIT 1",(sid,)).fetchone():
                raise ValueError("لا يمكن إلغاء مصروف مرتبط بأجور أو مدفوعات كباتن. لم يتم تعديل أي سجل.")
        journals=[]
        for ttype in types:
            journals.extend(int(r[0]) for r in c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type=? AND reference_id=? AND is_posted=1 ORDER BY journal_id",(ttype,sid)).fetchall())
        journals=list(dict.fromkeys(journals))
        if not journals: raise ValueError("لم يتم العثور على قيد أصلي نشط للعملية؛ لم يتم تعديل أي سجل.")
        marks=','.join('?' for _ in journals)
        if c.execute(f"SELECT 1 FROM journal_corrections WHERE original_journal_id IN ({marks}) OR reversal_journal_id IN ({marks}) LIMIT 1",journals+journals).fetchone():
            raise ValueError("القيد مرتبط بتصحيح محاسبي سابق؛ يلزم فحصه قبل الإلغاء.")
        for jid in journals:
            jr=c.execute("SELECT journal_date FROM journal_entries WHERE journal_id=?",(jid,)).fetchone()
            if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(str(jr["journal_date"]),str(jr["journal_date"]))).fetchone():
                raise ValueError("لا يمكن إلغاء قيد أصلي داخل فترة محاسبية مقفلة.")
        for jid in journals:
            c.execute("UPDATE journal_entries SET is_posted=0 WHERE journal_id=?",(jid,))
            audit(c,user_id,"CANCEL_ORIGINAL_JOURNAL","journal_entries",jid,f"source={source_type}:{sid}; cancellation_date={day}; reason={reason}; no_reversal=true")
        c.execute(f"UPDATE {table} SET is_cancelled=1,cancelled_at=CURRENT_TIMESTAMP,cancellation_reason=?,cancelled_by=? WHERE {pk}=?",(reason,user_id,sid))
        c.execute("INSERT INTO financial_source_cancellations(source_type,source_id,reversal_date,reason,reversal_journals,created_by) VALUES(?,?,?,?,?,?)",(source_type,sid,day,reason,'',user_id))
        audit(c,user_id,"CANCEL_IN_PLACE",table,sid,f"original_journals={journals}; no_reversal=true; reason={reason}")
        return {"source_type":source_type,"source_id":sid,"journal_count":len(journals),"original_journal_ids":journals,"cancelled":True,"backup_path":str(backup_path)}


def list_expense_taxonomy(path=DB_PATH, include_inactive=True):
    """Return expense main/subcategories with their accounting bridge and generated IDs."""
    where = "" if include_inactive else "WHERE m.is_active=1 AND s.is_active=1"
    with get_connection(path) as c:
        rows = c.execute(f"""SELECT m.main_category_id,m.main_category_name,m.is_active AS main_active,
            s.sub_category_id,s.sub_category_name,s.account_code,s.classification,s.is_active AS sub_active,
            a.account_name,ec.category_id
            FROM expense_main_categories m
            LEFT JOIN expense_subcategories s ON s.main_category_id=m.main_category_id
            LEFT JOIN accounts a ON a.account_code=s.account_code
            LEFT JOIN expense_categories ec ON ec.main_category_id=s.main_category_id
                AND ec.sub_category_id=s.sub_category_id
            {where}
            ORDER BY m.main_category_id,s.sub_category_id""").fetchall()
    return [dict(r) for r in rows]


def save_expense_main_category(name, main_category_id=None, path=DB_PATH):
    """Create or rename a main expense category. IDs are generated by the database."""
    name = str(name or "").strip()
    if not name:
        raise ValueError("اسم البند الرئيسي مطلوب.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        duplicate = c.execute("SELECT main_category_id FROM expense_main_categories WHERE main_category_name=? AND (? IS NULL OR main_category_id<>?)",(name,main_category_id,main_category_id)).fetchone()
        if duplicate:
            raise ValueError("هذا البند الرئيسي موجود بالفعل.")
        if main_category_id is None:
            cur = c.execute("INSERT INTO expense_main_categories(main_category_name) VALUES(?)", (name,))
            return int(cur.lastrowid)
        cur = c.execute("UPDATE expense_main_categories SET main_category_name=? WHERE main_category_id=?",
                        (name, int(main_category_id)))
        if cur.rowcount != 1:
            raise ValueError("البند الرئيسي غير موجود.")
        return int(main_category_id)


def save_expense_subcategory(main_category_id, name, account_code, classification="EXPENSE",
                             sub_category_id=None, path=DB_PATH):
    """Create or edit a subcategory; ordinary expenses receive a legacy posting bridge."""
    name = str(name or "").strip()
    classification = str(classification or "EXPENSE").strip().upper()
    account_code = str(account_code or "").strip() or None
    if not name:
        raise ValueError("اسم البند الفرعي مطلوب.")
    if classification not in {"EXPENSE","CAPTAIN_WAGE","ASSET","ADVANCE","TRANSFER"}:
        raise ValueError("نوع التصنيف المحاسبي غير صحيح.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM expense_main_categories WHERE main_category_id=? AND is_active=1",
                         (int(main_category_id),)).fetchone():
            raise ValueError("اختر بندًا رئيسيًا نشطًا.")
        if classification == "EXPENSE":
            if not account_code or not c.execute(
                "SELECT 1 FROM accounts WHERE account_code=? AND account_type='EXPENSE' AND is_active=1",
                (account_code,)).fetchone():
                raise ValueError("يجب اختيار حساب مصروفات نشط.")
        elif classification == "ASSET":
            if not account_code or not c.execute(
                "SELECT 1 FROM accounts WHERE account_code=? AND account_type='ASSET' AND is_active=1",
                (account_code,)).fetchone():
                raise ValueError("يجب اختيار حساب أصول نشط.")
        elif classification == "ADVANCE":
            if account_code and not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND account_type='ASSET' AND is_active=1",
                                               (account_code,)).fetchone():
                raise ValueError("حساب السلفة يجب أن يكون حساب أصول.")
        elif classification in {"CAPTAIN_WAGE","TRANSFER"}:
            account_code = None
        if sub_category_id is None:
            # Stage381: prevent active duplicate expense labels across different
            # main categories, including Arabic variants with/without the article.
            import re, unicodedata
            def _expense_name_key(value):
                text=unicodedata.normalize("NFKD",str(value or ""))
                text="".join(ch for ch in text if not unicodedata.combining(ch))
                text=text.replace("أ","ا").replace("إ","ا").replace("آ","ا").replace("ى","ي").replace("ة","ه")
                text=text.replace("ال","")
                text=re.sub(r"\s+","",text).casefold()
                return text
            wanted=_expense_name_key(name)
            # The known duplicated crew allowance label is one logical item even
            # when legacy spelling used the Arabic definite article.
            duplicates=[]
            if wanted == "بدلبحاره":
                existing_rows=c.execute("SELECT sub_category_id,main_category_id,sub_category_name,is_active FROM expense_subcategories ORDER BY sub_category_id").fetchall()
                duplicates=[r for r in existing_rows if _expense_name_key(r["sub_category_name"])=="بدلبحاره"]
            if duplicates:
                # Reuse the original ID so old expenses and journal links remain intact.
                chosen=next((r for r in duplicates if int(r["is_active"] or 0)==1),duplicates[0])
                sid=int(chosen["sub_category_id"])
                c.execute("UPDATE expense_subcategories SET is_active=1 WHERE sub_category_id=?",(sid,))
                for duplicate in duplicates:
                    if int(duplicate["sub_category_id"])!=sid:
                        c.execute("UPDATE expense_subcategories SET is_active=0 WHERE sub_category_id=?",(int(duplicate["sub_category_id"]),))
                return sid
            cur = c.execute("""INSERT INTO expense_subcategories
                (main_category_id,sub_category_name,account_code,classification)
                VALUES(?,?,?,?)""", (int(main_category_id),name,account_code,classification))
            sid = int(cur.lastrowid)
        else:
            sid = int(sub_category_id)
            cur = c.execute("""UPDATE expense_subcategories SET main_category_id=?,sub_category_name=?,
                account_code=?,classification=? WHERE sub_category_id=?""",
                (int(main_category_id),name,account_code,classification,sid))
            if cur.rowcount != 1:
                raise ValueError("البند الفرعي غير موجود.")
        if classification == "EXPENSE":
            c.execute("""INSERT INTO expense_categories(category_name,expense_account_code,main_category_id,sub_category_id,is_transfer)
                VALUES(?,?,?,?,0)
                ON CONFLICT(category_name) DO UPDATE SET expense_account_code=excluded.expense_account_code,
                main_category_id=excluded.main_category_id,sub_category_id=excluded.sub_category_id,is_transfer=0""",
                (name,account_code,int(main_category_id),sid))
        else:
            c.execute("UPDATE expense_categories SET main_category_id=?,sub_category_id=? WHERE sub_category_id=?",
                      (int(main_category_id),sid,sid))
        return sid


def set_expense_taxonomy_active(kind, record_id, active, path=DB_PATH):
    """Deactivate/reactivate without deleting historical category references."""
    table, key = (("expense_main_categories","main_category_id") if kind == "MAIN"
                  else ("expense_subcategories","sub_category_id") if kind == "SUB" else (None,None))
    if table is None:
        raise ValueError("نوع البند غير صحيح.")
    with get_connection(path) as c:
        if kind == "SUB" and active:
            row=c.execute("SELECT sub_category_name FROM expense_subcategories WHERE sub_category_id=?",(int(record_id),)).fetchone()
            if row is None: raise ValueError("البند غير موجود.")
            import re, unicodedata
            def _expense_name_key(value):
                text=unicodedata.normalize("NFKD",str(value or ""))
                text="".join(ch for ch in text if not unicodedata.combining(ch))
                text=text.replace("أ","ا").replace("إ","ا").replace("آ","ا").replace("ى","ي").replace("ة","ه")
                text=text.replace("ال","")
                text=re.sub(r"\s+","",text).casefold()
                return text
            target=_expense_name_key(row["sub_category_name"])
            if target == "بدلبحاره":
                all_rows=c.execute("SELECT sub_category_id,sub_category_name FROM expense_subcategories WHERE sub_category_id<>?",(int(record_id),)).fetchall()
                for other in all_rows:
                    if _expense_name_key(other["sub_category_name"])=="بدلبحاره":
                        c.execute("UPDATE expense_subcategories SET is_active=0 WHERE sub_category_id=?",(int(other["sub_category_id"]),))
        c.execute(f"UPDATE {table} SET is_active=? WHERE {key}=?", (1 if active else 0,int(record_id)))
        if c.total_changes < 1:
            raise ValueError("البند غير موجود.")
        return True


def list_configurable_options(option_group=None, include_inactive=True, path=DB_PATH):
    """List user-maintained dropdown values without touching historical transactions."""
    with get_connection(path) as c:
        sql="SELECT o.*,a.account_name FROM configurable_options o LEFT JOIN accounts a ON a.account_code=o.linked_account_code"
        params=[]; where=[]
        if option_group is not None: where.append("o.option_group=?"); params.append(option_group)
        if not include_inactive: where.append("o.is_active=1")
        if where: sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY o.option_group,o.option_value"
        return [dict(r) for r in c.execute(sql,params)]

def save_configurable_option(option_group, option_value, linked_account_code=None, option_id=None, path=DB_PATH, user_id=None):
    """Create or rename a configurable list item with duplicate checks and audit history."""
    group=str(option_group or '').strip(); value=str(option_value or '').strip()
    if not group or not value: raise ValueError('حدد مجموعة القائمة واسم البند.')
    if len(group)>100 or len(value)>150: raise ValueError('اسم المجموعة أو البند أطول من الحد المسموح.')
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if linked_account_code and not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND is_active=1",(linked_account_code,)).fetchone():
            raise ValueError('الحساب المرتبط غير موجود أو غير نشط.')
        duplicate=c.execute("SELECT option_id FROM configurable_options WHERE option_group=? AND option_value=? AND option_id<>COALESCE(?, -1)",(group,value,option_id)).fetchone()
        if duplicate:
            raise ValueError('هذا البند موجود بالفعل في المجموعة المحددة.')
        if option_id:
            existing=c.execute("SELECT option_group,option_value,is_active FROM configurable_options WHERE option_id=?",(int(option_id),)).fetchone()
            if not existing: raise ValueError('البند المطلوب تعديله غير موجود.')
            c.execute("UPDATE configurable_options SET option_group=?,option_value=?,linked_account_code=? WHERE option_id=?",(group,value,linked_account_code,int(option_id)))
            audit(c,user_id,'UPDATE','configurable_options',int(option_id),f"{existing['option_group']}/{existing['option_value']} -> {group}/{value}; account={linked_account_code}")
            return int(option_id)
        cur=c.execute("INSERT INTO configurable_options(option_group,option_value,linked_account_code) VALUES(?,?,?)",(group,value,linked_account_code))
        option_id=int(cur.lastrowid)
        audit(c,user_id,'CREATE','configurable_options',option_id,f'{group}/{value}; account={linked_account_code}')
        return option_id

def deactivate_configurable_option(option_id, path=DB_PATH, user_id=None):
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT option_group,option_value,is_active FROM configurable_options WHERE option_id=?",(int(option_id),)).fetchone()
        if not row: raise ValueError('البند غير موجود.')
        if row['is_active']:
            c.execute("UPDATE configurable_options SET is_active=0 WHERE option_id=?",(int(option_id),))
            audit(c,user_id,'DEACTIVATE','configurable_options',int(option_id),f"{row['option_group']}/{row['option_value']}")
        return True

def reactivate_configurable_option(option_id, path=DB_PATH, user_id=None):
    """Restore a previously deactivated item without recreating or losing its identity."""
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT option_group,option_value,is_active FROM configurable_options WHERE option_id=?",(int(option_id),)).fetchone()
        if not row: raise ValueError('البند غير موجود.')
        if c.execute("SELECT 1 FROM configurable_options WHERE option_group=? AND option_value=? AND option_id<>? AND is_active=1 LIMIT 1",(row['option_group'],row['option_value'],int(option_id))).fetchone():
            raise ValueError('يوجد بند نشط بالاسم نفسه؛ لا يمكن استعادة نسخة مكررة.')
        if not row['is_active']:
            c.execute("UPDATE configurable_options SET is_active=1 WHERE option_id=?",(int(option_id),))
            audit(c,user_id,'REACTIVATE','configurable_options',int(option_id),f"{row['option_group']}/{row['option_value']}")
        return True


def create_party_account(data, user_id=None, path=DB_PATH):
    """Create an explicit party ledger link and optional opening journal, atomically.

    This does not create credit terms, invoices, or settlements; it only establishes
    a named subledger account and its opening balance when explicitly supplied.
    """
    party_type=str(data.get("party_type", "")).upper().strip()
    if party_type not in {"SUPPLIER", "CUSTOMER", "BOARD_MEMBER", "OTHER"}:
        raise ValueError("نوع الطرف غير صحيح.")
    party_name=str(data.get("party_name", "")).strip()
    account_code=str(data.get("account_code", "")).strip()
    account_name=str(data.get("account_name", party_name)).strip()
    account_type=str(data.get("account_type", "LIABILITY")).upper().strip()
    if not party_name or not account_code or not account_name:
        raise ValueError("اسم الطرف وكود الحساب واسمه مطلوبة.")
    if account_type not in {"ASSET", "LIABILITY", "EQUITY"}:
        raise ValueError("حساب الطرف يجب أن يكون أصلًا أو التزامًا أو حقوق ملكية.")
    if party_type == "CUSTOMER" and account_type != "ASSET":
        raise ValueError("حساب العميل المدين يجب أن يكون من طبيعة الأصول.")
    if party_type in {"SUPPLIER", "BOARD_MEMBER"} and account_type not in {"LIABILITY", "EQUITY"}:
        raise ValueError("حساب المورد أو عضو مجلس الإدارة يجب أن يكون التزامًا أو حقوق ملكية.")
    party_id=data.get("party_id")
    if party_id is not None:
        party_id=int(party_id)
        if party_id<=0: raise ValueError("معرّف الطرف غير صحيح.")
    opening=round(float(data.get("opening_balance", 0) or 0),2)
    side=str(data.get("opening_side", "دائن")).strip()
    if opening<0: raise ValueError("الرصيد الافتتاحي لا يمكن أن يكون سالبًا.")
    if side not in {"مدين", "دائن"}: raise ValueError("حدد طبيعة الرصيد الافتتاحي.")
    offset=str(data.get("offset_account_code", "")).strip()
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if party_type == "SUPPLIER" and party_id is not None and not c.execute("SELECT 1 FROM suppliers WHERE supplier_id=?",(party_id,)).fetchone():
            raise ValueError("المورد المرتبط غير موجود.")
        if party_type == "CUSTOMER" and party_id is not None and not c.execute("SELECT 1 FROM customers WHERE customer_id=?",(party_id,)).fetchone():
            raise ValueError("العميل المرتبط غير موجود.")
        if c.execute("SELECT 1 FROM accounts WHERE account_code=?",(account_code,)).fetchone():
            raise ValueError("كود الحساب مستخدم بالفعل.")
        if opening and (not offset or not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND is_active=1",(offset,)).fetchone()):
            raise ValueError("حدد حسابًا مقابلًا نشطًا للرصيد الافتتاحي.")
        c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES(?,?,?)",(account_code,account_name,account_type))
        cur=c.execute("INSERT INTO party_accounts(party_type,party_id,party_name,account_code,created_by) VALUES(?,?,?,?,?)",
                      (party_type,party_id,party_name,account_code,user_id))
        if opening:
            lines=[(account_code,opening,0),(offset,0,opening)] if side=="مدين" else [(offset,opening,0),(account_code,0,opening)]
            post_journal(c,str(data.get("opening_date") or date.today().isoformat()),"PARTY_OPENING",cur.lastrowid,
                         "رصيد افتتاحي للطرف: "+party_name,lines,user_id)
        audit(c,user_id,"CREATE","party_accounts",cur.lastrowid,details=f"{party_type};{party_name};{account_code};opening={opening};side={side}")
        return cur.lastrowid

def record_party_transaction(data, user_id=None, path=DB_PATH):
    """Record a dated two-sided party transaction and its journal atomically.

    CHARGE: customer owes the academy (Dr party, Cr offset).
    PARTY_CREDIT: academy owes the party (Dr offset, Cr party).
    RECEIPT: academy receives money from party (Dr cash/bank, Cr party).
    PAYMENT: academy pays party (Dr party, Cr cash/bank).
    Every call creates the journal on the transaction's actual date; no advance
    or backdated posting is inferred by this service.
    """
    party_account_id=int(data.get("party_account_id") or 0)
    kind=str(data.get("transaction_kind") or "").upper().strip()
    amount=round(float(data.get("amount") or 0),2)
    jdate=str(data.get("transaction_date") or "").strip()
    offset=str(data.get("offset_account_code") or "").strip()
    if party_account_id<=0: raise ValueError("حدد حساب الطرف.")
    if kind not in {"CHARGE","PARTY_CREDIT","RECEIPT","PAYMENT"}: raise ValueError("نوع معاملة الطرف غير صحيح.")
    if amount<=0: raise ValueError("قيمة المعاملة يجب أن تكون أكبر من صفر.")
    try:
        if date.fromisoformat(jdate).isoformat()!=jdate: raise ValueError
    except (TypeError,ValueError): raise ValueError("تاريخ المعاملة غير صحيح؛ استخدم YYYY-MM-DD.")
    if not offset: raise ValueError("حدد الحساب المقابل للمعاملة.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        party=c.execute("SELECT p.party_account_id,p.party_name,p.account_code,p.party_type,a.is_active party_account_active FROM party_accounts p JOIN accounts a ON a.account_code=p.account_code WHERE p.party_account_id=?",(party_account_id,)).fetchone()
        if not party: raise ValueError("حساب الطرف غير موجود.")
        if not party["party_account_active"]: raise ValueError("حساب الطرف موقوف ولا يقبل حركات جديدة.")
        counterpart=c.execute("SELECT account_name,account_type,is_active FROM accounts WHERE account_code=?",(offset,)).fetchone()
        if not counterpart or not counterpart["is_active"]: raise ValueError("الحساب المقابل غير موجود أو موقوف.")
        if offset==party["account_code"]: raise ValueError("لا يجوز اختيار حساب الطرف نفسه كحساب مقابل.")
        # Actual receipts and payments must move through cash/bank (asset) accounts.
        # Expense/revenue accounts belong to accrual transactions, not settlement.
        if kind in {"RECEIPT","PAYMENT"} and counterpart["account_type"]!="ASSET":
            raise ValueError("التحصيل والسداد يجب أن يكونا مقابل حساب خزينة أو بنك من طبيعة الأصول؛ استخدم حساب المصروف أو الإيراد لإثبات الاستحقاق فقط.")
        if kind in {"CHARGE","PAYMENT"}:
            lines=[(party["account_code"],amount,0),(offset,0,amount)]
        else:
            lines=[(offset,amount,0),(party["account_code"],0,amount)]
        labels={"CHARGE":"إثبات مبلغ مستحق على الطرف","PARTY_CREDIT":"إثبات مبلغ مستحق للطرف","RECEIPT":"تحصيل من الطرف","PAYMENT":"سداد للطرف"}
        desc=(str(data.get("description") or labels[kind])+" - "+party["party_name"])
        jid=post_journal(c,jdate,"PARTY_"+kind,party_account_id,desc,lines,user_id)
        due_date=str(data.get("due_date") or jdate).strip()
        try:
            if date.fromisoformat(due_date).isoformat()!=due_date: raise ValueError
        except (TypeError,ValueError):
            raise ValueError("تاريخ الاستحقاق غير صحيح؛ استخدم YYYY-MM-DD.")
        cur=c.execute("INSERT INTO party_transactions(party_account_id,transaction_date,due_date,transaction_kind,amount,offset_account_code,journal_id,notes,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
                      (party_account_id,jdate,due_date,kind,amount,offset,jid,str(data.get("notes") or ""),user_id))
        audit(c,user_id,"CREATE","party_transactions",cur.lastrowid,details=f"{party['party_name']};{kind};{amount:.2f};{jdate};journal={jid}")
        return {"party_transaction_id":cur.lastrowid,"journal_id":jid,"party_name":party["party_name"],"account_code":party["account_code"],"amount":amount,"transaction_date":jdate,"transaction_kind":kind}


def party_transactions_report(party_account_id, date_from=None, date_to=None, path=DB_PATH):
    if date_from and date_to and date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    with get_connection(path) as c:
        party=c.execute("SELECT party_name,account_code FROM party_accounts WHERE party_account_id=?",(int(party_account_id),)).fetchone()
        if not party: raise ValueError("حساب الطرف غير موجود.")
        rows=[dict(r) for r in c.execute("""SELECT t.party_transaction_id,t.transaction_date,COALESCE(t.due_date,t.transaction_date) due_date,t.transaction_kind,t.amount,
             t.offset_account_code,a.account_name offset_account_name,t.notes,j.journal_id,j.description
             FROM party_transactions t JOIN journal_entries j ON j.journal_id=t.journal_id
             JOIN accounts a ON a.account_code=t.offset_account_code
             WHERE t.party_account_id=? AND j.is_posted=1 AND (? IS NULL OR t.transaction_date>=?)
               AND (? IS NULL OR t.transaction_date<=?) ORDER BY t.transaction_date,t.party_transaction_id""",
             (int(party_account_id),date_from,date_from,date_to,date_to)).fetchall()]
        account_code=party["account_code"]
    statement=account_statement_report(account_code,date_from,date_to,path)
    return {"party_name":party["party_name"],"account_code":account_code,"rows":rows,"statement":statement}


def _kayak_owner_validate_date(value, label="التاريخ"):
    raw=str(value or "").strip()
    try:
        parsed=date.fromisoformat(raw)
        if parsed.isoformat()!=raw: raise ValueError
    except (TypeError,ValueError):
        raise ValueError(f"{label} غير صحيح؛ استخدم YYYY-MM-DD.")
    return raw


def kayak_owners_list(path=DB_PATH, include_inactive=False):
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("""SELECT o.owner_id,o.owner_name,o.owner_type,o.default_share_percent,
            o.party_account_id,p.account_code,COALESCE(a.account_name,p.party_name) ledger_account_name,o.phone,o.email,o.notes,
            o.bank_name,o.bank_account_number,o.bank_account_holder,o.is_active,
            COUNT(DISTINCT b.kayak_boat_id) boat_count,
            COUNT(DISTINCT op.operation_id) operating_days
            FROM kayak_owners o LEFT JOIN party_accounts p ON p.party_account_id=o.party_account_id
            LEFT JOIN accounts a ON a.account_code=p.account_code
            LEFT JOIN kayak_fleet_boats b ON b.owner_id=o.owner_id
            LEFT JOIN kayak_boat_operations op ON op.kayak_boat_id=b.kayak_boat_id
            WHERE (?=1 OR o.is_active=1)
            GROUP BY o.owner_id ORDER BY CASE o.owner_type WHEN 'ACADEMY' THEN 0 ELSE 1 END,o.owner_name""",
            (1 if include_inactive else 0,)).fetchall()]



def list_academy_shareholders(active_only=False, path=DB_PATH):
    """Return the academy's non-posting governance and shareholding register."""
    sql="SELECT * FROM academy_shareholders"
    if active_only: sql += " WHERE is_active=1"
    sql += " ORDER BY is_active DESC,full_name COLLATE NOCASE,shareholder_id"
    with get_connection(path) as c:
        rows=[dict(r) for r in c.execute(sql)]
    for row in rows:
        row["total_value"]=round(float(row.get("share_count") or 0)*float(row.get("share_value") or 0),2)
    return rows


def save_academy_shareholder(data, user_id=None, shareholder_id=None, path=DB_PATH):
    """Create or edit a board/investor register row; intentionally creates no journal."""
    name=" ".join(str(data.get("full_name") or "").split())
    kind=str(data.get("member_type") or "مستثمر").strip()
    if len(name)<3: raise ValueError("اسم عضو مجلس الإدارة أو المستثمر مطلوب.")
    if kind not in {"عضو مجلس إدارة","مستثمر","شريك"}: raise ValueError("نوع العضوية غير صحيح.")
    count=int(data.get("share_count") or 0)
    value=round(float(data.get("share_value") or 0),2)
    if count<0 or value<0 or not math.isfinite(value): raise ValueError("عدد الأسهم وقيمة السهم يجب ألا يكونا سالبين.")
    joined=data.get("joined_date") or None
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if shareholder_id:
            old=c.execute("SELECT shareholder_id,share_count FROM academy_shareholders WHERE shareholder_id=?",(int(shareholder_id),)).fetchone()
            if not old: raise ValueError("سجل المساهم غير موجود.")
            if int(old["share_count"])!=count and c.execute("SELECT 1 FROM shareholder_transfers WHERE from_shareholder_id=? OR to_shareholder_id=? LIMIT 1",(int(shareholder_id),int(shareholder_id))).fetchone():
                raise ValueError("لا يجوز تعديل رصيد الأسهم يدوياً بعد وجود تحويلات؛ استخدم سجل تحويل الملكية للحفاظ على التاريخ.")
            c.execute("""UPDATE academy_shareholders SET full_name=?,member_type=?,phone=?,email=?,address=?,national_id=?,
                share_count=?,share_value=?,joined_date=?,notes=?,updated_at=CURRENT_TIMESTAMP WHERE shareholder_id=?""",
                (name,kind,data.get("phone"),data.get("email"),data.get("address"),str(data.get("national_id") or "").strip() or None,count,value,joined,data.get("notes"),int(shareholder_id)))
            sid=int(shareholder_id); action="EDIT"
        else:
            cur=c.execute("""INSERT INTO academy_shareholders(full_name,member_type,phone,email,address,national_id,share_count,share_value,joined_date,notes,created_by)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(name,kind,data.get("phone"),data.get("email"),data.get("address"),str(data.get("national_id") or "").strip() or None,count,value,joined,data.get("notes"),user_id))
            sid=int(cur.lastrowid); action="CREATE"
        audit(c,user_id,action,"academy_shareholders",sid,f"{name};type={kind};shares={count};share_value={value}")
        return sid


def deactivate_academy_shareholder(shareholder_id, user_id=None, path=DB_PATH):
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT full_name FROM academy_shareholders WHERE shareholder_id=?",(int(shareholder_id),)).fetchone()
        if not row: raise ValueError("سجل المساهم غير موجود.")
        c.execute("UPDATE academy_shareholders SET is_active=0,updated_at=CURRENT_TIMESTAMP WHERE shareholder_id=?",(int(shareholder_id),))
        audit(c,user_id,"DEACTIVATE","academy_shareholders",int(shareholder_id),str(row["full_name"]))



def _governance_iso_date(value, label):
    try: parsed=date.fromisoformat(str(value))
    except (TypeError,ValueError): raise ValueError(f"{label} غير صحيح؛ استخدم YYYY-MM-DD.")
    if parsed.isoformat()!=str(value): raise ValueError(f"{label} غير صحيح؛ استخدم YYYY-MM-DD.")
    return str(value)


def list_shareholder_transfers(date_from=None, date_to=None, path=DB_PATH):
    sql = 'SELECT t.*,s.full_name AS from_name,b.full_name AS to_name FROM shareholder_transfers t JOIN academy_shareholders s ON s.shareholder_id=t.from_shareholder_id JOIN academy_shareholders b ON b.shareholder_id=t.to_shareholder_id WHERE 1=1'
    args=[]
    if date_from: sql+=' AND t.transfer_date>=?'; args.append(date_from)
    if date_to: sql+=' AND t.transfer_date<=?'; args.append(date_to)
    sql+=' ORDER BY t.transfer_date DESC,t.transfer_id DESC'
    with get_connection(path) as c: return [dict(r) for r in c.execute(sql,args)]


def record_shareholder_transfer(data, user_id=None, path=DB_PATH):
    seller=int(data.get('from_shareholder_id') or 0); buyer=int(data.get('to_shareholder_id') or 0); count=int(data.get('share_count') or 0)
    price=round(float(data.get('price_per_share') or 0),2); day=_governance_iso_date(data.get('transfer_date'),'تاريخ تحويل الملكية')
    if seller<=0 or buyer<=0 or seller==buyer: raise ValueError('يجب اختيار بائع ومشترٍ مختلفين.')
    if count<=0 or price<0 or not math.isfinite(price): raise ValueError('عدد الأسهم يجب أن يكون موجباً وسعر السهم غير سالب.')
    with get_connection(path) as c:
        c.execute('BEGIN IMMEDIATE')
        src=c.execute('SELECT * FROM academy_shareholders WHERE shareholder_id=? AND is_active=1',(seller,)).fetchone()
        dst=c.execute('SELECT * FROM academy_shareholders WHERE shareholder_id=? AND is_active=1',(buyer,)).fetchone()
        if not src or not dst: raise ValueError('البائع والمشتري يجب أن يكونا مسجلين ونشطين.')
        if int(src['share_count'])<count: raise ValueError('عدد الأسهم المطلوب تحويلها أكبر من رصيد البائع الحالي.')
        c.execute('UPDATE academy_shareholders SET share_count=share_count-?,updated_at=CURRENT_TIMESTAMP WHERE shareholder_id=?',(count,seller))
        c.execute('UPDATE academy_shareholders SET share_count=share_count+?,updated_at=CURRENT_TIMESTAMP WHERE shareholder_id=?',(count,buyer))
        total=round(count*price,2)
        cur=c.execute('INSERT INTO shareholder_transfers(transfer_date,from_shareholder_id,to_shareholder_id,share_count,price_per_share,total_value,document_no,notes,created_by) VALUES(?,?,?,?,?,?,?,?,?)',(day,seller,buyer,count,price,total,data.get('document_no'),data.get('notes'),user_id))
        tid=int(cur.lastrowid); audit(c,user_id,'TRANSFER','shareholder_transfers',tid,f'from={seller};to={buyer};shares={count};value={total}'); return tid


def list_capital_movements(date_from=None, date_to=None, shareholder_id=None, path=DB_PATH):
    sql='SELECT m.*,s.full_name FROM capital_movements m JOIN academy_shareholders s ON s.shareholder_id=m.shareholder_id WHERE 1=1'; args=[]
    if date_from: sql+=' AND m.movement_date>=?'; args.append(date_from)
    if date_to: sql+=' AND m.movement_date<=?'; args.append(date_to)
    if shareholder_id: sql+=' AND m.shareholder_id=?'; args.append(int(shareholder_id))
    sql+=' ORDER BY m.movement_date DESC,m.movement_id DESC'
    with get_connection(path) as c: return [dict(r) for r in c.execute(sql,args)]


def record_capital_movement(data, user_id=None, path=DB_PATH):
    sid=int(data.get('shareholder_id') or 0); kind=str(data.get('movement_type') or '').upper(); amount=round(float(data.get('amount') or 0),2)
    day=_governance_iso_date(data.get('movement_date'),'تاريخ حركة رأس المال')
    if sid<=0: raise ValueError('اختر المساهم.')
    if kind not in {'CONTRIBUTION','WITHDRAWAL'}: raise ValueError('نوع حركة رأس المال غير صحيح.')
    if amount<=0 or not math.isfinite(amount): raise ValueError('المبلغ يجب أن يكون أكبر من صفر.')
    with get_connection(path) as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM academy_shareholders WHERE shareholder_id=?',(sid,)).fetchone(): raise ValueError('المساهم غير موجود.')
        cur=c.execute('INSERT INTO capital_movements(shareholder_id,movement_type,movement_date,amount,payment_method,reference_no,document_no,approval_status,notes,created_by) VALUES(?,?,?,?,?,?,?,?,?,?)',(sid,kind,day,amount,str(data.get('payment_method') or 'نقدي'),data.get('reference_no'),data.get('document_no'),str(data.get('approval_status') or 'PENDING'),data.get('notes'),user_id))
        mid=int(cur.lastrowid); audit(c,user_id,'CREATE','capital_movements',mid,f'{kind};shareholder={sid};amount={amount}'); return mid


def set_capital_movement_status(movement_id, status, user_id=None, path=DB_PATH):
    status=str(status or '').upper()
    if status not in {'APPROVED','REJECTED','PENDING'}: raise ValueError('حالة الاعتماد غير صحيحة.')
    with get_connection(path) as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM capital_movements WHERE movement_id=?',(int(movement_id),)).fetchone(): raise ValueError('حركة رأس المال غير موجودة.')
        c.execute('UPDATE capital_movements SET approval_status=?,approved_by=?,approved_at=CASE WHEN ?="APPROVED" THEN CURRENT_TIMESTAMP ELSE NULL END WHERE movement_id=?',(status,user_id,status,int(movement_id)))
        audit(c,user_id,'STATUS','capital_movements',int(movement_id),status)


def list_board_meetings(date_from=None, date_to=None, search=None, path=DB_PATH):
    sql='SELECT * FROM board_meetings WHERE 1=1'; args=[]
    if date_from: sql+=' AND meeting_date>=?'; args.append(date_from)
    if date_to: sql+=' AND meeting_date<=?'; args.append(date_to)
    if search: sql+=' AND (meeting_no LIKE ? OR chairperson LIKE ? OR attendees LIKE ? OR resolutions LIKE ?)'; args.extend([f'%{search}%']*4)
    sql+=' ORDER BY meeting_date DESC,meeting_id DESC'
    with get_connection(path) as c: return [dict(r) for r in c.execute(sql,args)]


def save_board_meeting(data, user_id=None, meeting_id=None, path=DB_PATH):
    no=' '.join(str(data.get('meeting_no') or '').split()); day=_governance_iso_date(data.get('meeting_date'),'تاريخ الاجتماع'); status=str(data.get('status') or 'مفتوح')
    if not no: raise ValueError('رقم أو كود الاجتماع مطلوب.')
    if status not in {'مفتوح','قيد التنفيذ','منفذ','مؤجل','ملغي'}: raise ValueError('حالة الاجتماع غير صحيحة.')
    vals=(no,day,data.get('meeting_time'),data.get('location'),data.get('meeting_type') or 'عادي',data.get('chairperson'),data.get('attendees') or '',data.get('agenda') or '',data.get('resolutions') or '',data.get('responsible_person'),data.get('due_date') or None,status,data.get('notes'))
    with get_connection(path) as c:
        c.execute('BEGIN IMMEDIATE')
        if meeting_id:
            if not c.execute('SELECT 1 FROM board_meetings WHERE meeting_id=?',(int(meeting_id),)).fetchone(): raise ValueError('محضر الاجتماع غير موجود.')
            c.execute('UPDATE board_meetings SET meeting_no=?,meeting_date=?,meeting_time=?,location=?,meeting_type=?,chairperson=?,attendees=?,agenda=?,resolutions=?,responsible_person=?,due_date=?,status=?,notes=?,updated_at=CURRENT_TIMESTAMP WHERE meeting_id=?',(*vals,int(meeting_id))); mid=int(meeting_id); action='EDIT'
        else:
            cur=c.execute('INSERT INTO board_meetings(meeting_no,meeting_date,meeting_time,location,meeting_type,chairperson,attendees,agenda,resolutions,responsible_person,due_date,status,notes,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*vals,user_id)); mid=int(cur.lastrowid); action='CREATE'
        audit(c,user_id,action,'board_meetings',mid,no); return mid


def delete_board_meeting(meeting_id, user_id=None, path=DB_PATH):
    with get_connection(path) as c:
        c.execute('BEGIN IMMEDIATE'); row=c.execute('SELECT meeting_no FROM board_meetings WHERE meeting_id=?',(int(meeting_id),)).fetchone()
        if not row: raise ValueError('محضر الاجتماع غير موجود.')
        c.execute('DELETE FROM board_meetings WHERE meeting_id=?',(int(meeting_id),)); audit(c,user_id,'DELETE','board_meetings',int(meeting_id),str(row['meeting_no']))


def add_kayak_owner(data, user_id=None, path=DB_PATH):
    name=" ".join(str(data.get("owner_name") or "").split())
    owner_type=str(data.get("owner_type") or "EXTERNAL").upper().strip()
    pct=round(float(data.get("share_percent",17) or 0),4)
    if len(name)<2: raise ValueError("اكتب اسم الشركة أو صاحب المراكب.")
    if owner_type not in {"EXTERNAL","ACADEMY"}: raise ValueError("نوع المالك غير صحيح.")
    if not math.isfinite(pct) or pct<0 or pct>100: raise ValueError("النسبة يجب أن تكون من صفر إلى 100.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM kayak_owners WHERE lower(trim(owner_name))=lower(?)",(name,)).fetchone():
            raise ValueError("اسم المالك مسجل بالفعل؛ اختره من القائمة لتعديله.")
        party_account_id=None
        account_code=None
        if owner_type=="EXTERNAL":
            # Every external owner gets an independent liability subledger under control account 207.
            next_code=14000000
            while c.execute("SELECT 1 FROM accounts WHERE account_code=?",(str(next_code),)).fetchone(): next_code+=1
            account_code=str(next_code)
            c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type) VALUES('207','مستحقات أصحاب مراكب الكاياك','LIABILITY')")
            c.execute("INSERT INTO accounts(account_code,account_name,account_type,parent_code,system_managed) VALUES(?,?, 'LIABILITY','207',1)",
                      (account_code,"حساب مالك كاياك - "+name))
            pa=c.execute("INSERT INTO party_accounts(party_type,party_id,party_name,account_code,created_by) VALUES('OTHER',NULL,?,?,?)",
                         (name,account_code,user_id))
            party_account_id=int(pa.lastrowid)
        cur=c.execute("INSERT INTO kayak_owners(owner_name,owner_type,default_share_percent,party_account_id,phone,email,notes,bank_name,bank_account_number,bank_account_holder,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      (name,owner_type,pct,party_account_id,data.get("phone"),data.get("email"),data.get("notes"),
                       data.get("bank_name"),data.get("bank_account_number"),data.get("bank_account_holder"),user_id))
        owner_id=int(cur.lastrowid)
        audit(c,user_id,"CREATE","kayak_owners",owner_id,f"{name};type={owner_type};share={pct};account={account_code or 'INTERNAL'}")
        return {"owner_id":owner_id,"owner_name":name,"owner_type":owner_type,"share_percent":pct,
                "party_account_id":party_account_id,"account_code":account_code}


def update_kayak_owner(owner_id, data, user_id=None, path=DB_PATH):
    owner_id=int(owner_id)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT * FROM kayak_owners WHERE owner_id=?",(owner_id,)).fetchone()
        if not old: raise ValueError("المالك غير موجود.")
        name=" ".join(str(data.get("owner_name",old["owner_name"]) or "").split())
        pct=round(float(data.get("share_percent",old["default_share_percent"]) or 0),4)
        if len(name)<2 or not math.isfinite(pct) or pct<0 or pct>100: raise ValueError("راجع الاسم والنسبة.")
        duplicate=c.execute("SELECT owner_id FROM kayak_owners WHERE lower(trim(owner_name))=lower(?) AND owner_id<>?",(name,owner_id)).fetchone()
        if duplicate: raise ValueError("اسم المالك مستخدم بالفعل.")
        owner_type=old["owner_type"]
        # Owner classification is immutable after creation to prevent an internal entity from becoming a creditor silently.
        c.execute("UPDATE kayak_owners SET owner_name=?,default_share_percent=?,phone=?,email=?,notes=?,bank_name=?,bank_account_number=?,bank_account_holder=?,is_active=?,updated_at=CURRENT_TIMESTAMP WHERE owner_id=?",
                  (name,pct,data.get("phone",old["phone"]),data.get("email",old["email"]),data.get("notes",old["notes"]),
                   data.get("bank_name",old["bank_name"]),data.get("bank_account_number",old["bank_account_number"]),
                   data.get("bank_account_holder",old["bank_account_holder"]),
                   1 if data.get("is_active",old["is_active"]) else 0,owner_id))
        if old["party_account_id"]:
            c.execute("UPDATE party_accounts SET party_name=? WHERE party_account_id=?",(name,int(old["party_account_id"])))
            c.execute("UPDATE accounts SET account_name=? WHERE account_code=(SELECT account_code FROM party_accounts WHERE party_account_id=?)",
                      ("حساب مالك كاياك - "+name,int(old["party_account_id"])))
        audit(c,user_id,"EDIT","kayak_owners",owner_id,f"name={old['owner_name']}->{name};share={old['default_share_percent']}->{pct}")
        return {"owner_id":owner_id,"owner_name":name,"share_percent":pct}


def add_kayak_fleet_boat(data, user_id=None, path=DB_PATH):
    name=" ".join(str(data.get("boat_name") or "").split())
    owner_id=int(data.get("owner_id") or 0)
    if len(name)<2 or owner_id<=0: raise ValueError("اسم المركب والمالك مطلوبان.")
    active_from=data.get("active_from")
    active_to=data.get("active_to")
    if active_from: _kayak_owner_validate_date(active_from,"تاريخ بداية الملكية")
    if active_to: _kayak_owner_validate_date(active_to,"تاريخ نهاية الملكية")
    if active_from and active_to and active_to<active_from: raise ValueError("تاريخ نهاية الملكية يسبق بدايتها.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        owner=c.execute("SELECT owner_name,is_active FROM kayak_owners WHERE owner_id=?",(owner_id,)).fetchone()
        if not owner or not owner["is_active"]: raise ValueError("المالك غير موجود أو موقوف.")
        cur=c.execute("INSERT INTO kayak_fleet_boats(boat_code,boat_name,owner_id,active_from,active_to,notes,created_by) VALUES(?,?,?,?,?,?,?)",
                      ("PENDING-"+secrets.token_hex(5),name,owner_id,active_from,active_to,data.get("notes"),user_id))
        boat_id=int(cur.lastrowid); code=str(data.get("boat_code") or f"KAY-{boat_id:05d}").strip()
        try:
            c.execute("UPDATE kayak_fleet_boats SET boat_code=? WHERE kayak_boat_id=?",(code,boat_id))
        except sqlite3.IntegrityError as exc: raise ValueError("كود المركب مستخدم بالفعل.") from exc
        audit(c,user_id,"CREATE","kayak_fleet_boats",boat_id,f"{code};{name};owner={owner_id}")
        return boat_id


def update_kayak_fleet_boat(boat_id, data, user_id=None, path=DB_PATH):
    boat_id=int(boat_id)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT * FROM kayak_fleet_boats WHERE kayak_boat_id=?",(boat_id,)).fetchone()
        if not old: raise ValueError("المركب غير موجود.")
        name=" ".join(str(data.get("boat_name",old["boat_name"]) or "").split())
        code=str(data.get("boat_code",old["boat_code"]) or "").strip()
        owner_id=int(data.get("owner_id",old["owner_id"]))
        if len(name)<2 or not code: raise ValueError("اسم المركب وكوده مطلوبان.")
        if not c.execute("SELECT 1 FROM kayak_owners WHERE owner_id=?",(owner_id,)).fetchone(): raise ValueError("المالك غير موجود.")
        active_from=data.get("active_from",old["active_from"]); active_to=data.get("active_to",old["active_to"])
        if active_from: _kayak_owner_validate_date(active_from,"تاريخ بداية الملكية")
        if active_to: _kayak_owner_validate_date(active_to,"تاريخ نهاية الملكية")
        if active_from and active_to and active_to<active_from: raise ValueError("تاريخ نهاية الملكية يسبق بدايتها.")
        try:
            c.execute("UPDATE kayak_fleet_boats SET boat_code=?,boat_name=?,owner_id=?,active_from=?,active_to=?,notes=?,is_active=? WHERE kayak_boat_id=?",
                      (code,name,owner_id,active_from,active_to,data.get("notes",old["notes"]),1 if data.get("is_active",old["is_active"]) else 0,boat_id))
        except sqlite3.IntegrityError as exc: raise ValueError("كود المركب مستخدم بالفعل.") from exc
        audit(c,user_id,"EDIT","kayak_fleet_boats",boat_id,f"{old['boat_code']}->{code};owner={old['owner_id']}->{owner_id}")
        return boat_id


def kayak_fleet_boats_list(owner_id=None, include_inactive=False, path=DB_PATH):
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("""SELECT b.kayak_boat_id,b.boat_code,b.boat_name,b.owner_id,o.owner_name,
            o.owner_type,b.active_from,b.active_to,b.is_active,b.notes,
            COUNT(op.operation_id) operating_days
            FROM kayak_fleet_boats b JOIN kayak_owners o ON o.owner_id=b.owner_id
            LEFT JOIN kayak_boat_operations op ON op.kayak_boat_id=b.kayak_boat_id
            WHERE (? IS NULL OR b.owner_id=?) AND (?=1 OR b.is_active=1)
            GROUP BY b.kayak_boat_id ORDER BY o.owner_name,b.boat_code""",
            (owner_id,owner_id,1 if include_inactive else 0)).fetchall()]


def kayak_fleet_monthly_days(month, owner_id=None, include_inactive=True, path=DB_PATH):
    """Actual boat use, counted only on calendar days that have positive kayak revenue."""
    raw=str(month or "").strip()
    try:
        month_date=datetime.strptime(raw,"%Y-%m").date()
    except (TypeError,ValueError):
        raise ValueError("أدخل شهرًا صحيحًا بالصيغة YYYY-MM.")
    start=month_date.replace(day=1).isoformat()
    end=month_date.replace(day=calendar.monthrange(month_date.year,month_date.month)[1]).isoformat()
    with get_connection(path) as c:
        activity=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' ORDER BY activity_id LIMIT 1").fetchone()
        aid=int(activity["activity_id"]) if activity else -1
        rows=[dict(r) for r in c.execute("""SELECT b.kayak_boat_id,b.boat_code,b.boat_name,b.owner_id,o.owner_name,
            b.is_active,b.active_from,b.active_to,COUNT(op.operation_id) operating_days
            FROM kayak_fleet_boats b JOIN kayak_owners o USING(owner_id)
            LEFT JOIN kayak_boat_operations op ON op.kayak_boat_id=b.kayak_boat_id
                AND op.operation_date BETWEEN ? AND ?
                AND EXISTS(SELECT 1 FROM revenues r WHERE r.activity_id=?
                    AND date(COALESCE(r.operation_date,r.revenue_date))=date(op.operation_date)
                    AND COALESCE(r.total_amount,0)>0)
            WHERE (? IS NULL OR b.owner_id=?) AND (?=1 OR b.is_active=1)
              AND (b.active_from IS NULL OR b.active_from<=?)
              AND (b.active_to IS NULL OR b.active_to>=?)
            GROUP BY b.kayak_boat_id ORDER BY o.owner_name,b.boat_code""",
            (start,end,aid,owner_id,owner_id,1 if include_inactive else 0,end,start)).fetchall()]
        revenue_days=int(c.execute("""SELECT COUNT(DISTINCT date(COALESCE(operation_date,revenue_date)))
            FROM revenues WHERE activity_id=? AND COALESCE(is_cancelled,0)=0 AND date(COALESCE(operation_date,revenue_date)) BETWEEN date(?) AND date(?)
              AND COALESCE(total_amount,0)>0""",(aid,start,end)).fetchone()[0] or 0)
    total=sum(int(r["operating_days"] or 0) for r in rows)
    used=sum(1 for r in rows if int(r["operating_days"] or 0)>0)
    return {"month":raw,"period_start":start,"period_end":end,"boats":rows,
            "boat_count":len(rows),"boats_used_count":used,"kayak_revenue_days":revenue_days,
            "total_operating_boat_days":total}


def record_kayak_boat_operation(data, user_id=None, path=DB_PATH):
    boat_id=int(data.get("kayak_boat_id") or 0)
    op_date=_kayak_owner_validate_date(data.get("operation_date"),"تاريخ التشغيل")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        boat=c.execute("SELECT boat_code,boat_name,is_active,active_from,active_to FROM kayak_fleet_boats WHERE kayak_boat_id=?",(boat_id,)).fetchone()
        if not boat or not boat["is_active"]: raise ValueError("المركب غير موجود أو غير نشط.")
        if boat["active_from"] and op_date<boat["active_from"]: raise ValueError("تاريخ التشغيل يسبق بداية ملكية المركب.")
        if boat["active_to"] and op_date>boat["active_to"]: raise ValueError("تاريخ التشغيل بعد نهاية ملكية المركب.")
        cur=c.execute("INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date,notes,created_by) VALUES(?,?,?,?)",
                      (boat_id,op_date,str(data.get("notes") or "").strip(),user_id))
        op_id=int(cur.lastrowid)
        audit(c,user_id,"CREATE","kayak_boat_operations",op_id,f"boat={boat['boat_code']};date={op_date}")
        return op_id


def update_kayak_boat_operation(operation_id, data, user_id=None, path=DB_PATH):
    operation_id=int(operation_id)
    op_date=_kayak_owner_validate_date(data.get("operation_date"),"تاريخ التشغيل")
    boat_id=int(data.get("kayak_boat_id") or 0)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT * FROM kayak_boat_operations WHERE operation_id=?",(operation_id,)).fetchone()
        boat=c.execute("SELECT * FROM kayak_fleet_boats WHERE kayak_boat_id=? AND is_active=1",(boat_id,)).fetchone()
        if not old or not boat: raise ValueError("سجل التشغيل أو المركب غير موجود.")
        if boat["active_from"] and op_date<boat["active_from"]: raise ValueError("تاريخ التشغيل يسبق بداية ملكية المركب.")
        if boat["active_to"] and op_date>boat["active_to"]: raise ValueError("تاريخ التشغيل بعد نهاية ملكية المركب.")
        try:
            c.execute("UPDATE kayak_boat_operations SET kayak_boat_id=?,operation_date=?,notes=? WHERE operation_id=?",
                      (boat_id,op_date,str(data.get("notes") or "").strip(),operation_id))
        except sqlite3.IntegrityError as exc: raise ValueError("يوجد تشغيل مسجل لهذا المركب في التاريخ نفسه.") from exc
        audit(c,user_id,"EDIT","kayak_boat_operations",operation_id,f"boat={old['kayak_boat_id']}->{boat_id};date={old['operation_date']}->{op_date}")
        return operation_id


def delete_kayak_boat_operation(operation_id, user_id=None, path=DB_PATH):
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT op.operation_id,op.operation_date,b.boat_code FROM kayak_boat_operations op JOIN kayak_fleet_boats b USING(kayak_boat_id) WHERE op.operation_id=?",(int(operation_id),)).fetchone()
        if not row: raise ValueError("سجل التشغيل غير موجود.")
        c.execute("DELETE FROM kayak_boat_operations WHERE operation_id=?",(int(operation_id),))
        audit(c,user_id,"DELETE","kayak_boat_operations",int(operation_id),f"{row['boat_code']};{row['operation_date']}; snapshots of approved settlements remain unchanged")
        return True


def kayak_boat_operations_list(date_from=None, date_to=None, owner_id=None, path=DB_PATH):
    for val in (date_from,date_to):
        if val: _kayak_owner_validate_date(val)
    if date_from and date_to and date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("""SELECT op.operation_id,op.operation_date,op.notes,
            b.kayak_boat_id,b.boat_code,b.boat_name,o.owner_id,o.owner_name
            FROM kayak_boat_operations op JOIN kayak_fleet_boats b USING(kayak_boat_id)
            JOIN kayak_owners o USING(owner_id)
            WHERE (? IS NULL OR op.operation_date>=?) AND (? IS NULL OR op.operation_date<=?)
              AND (? IS NULL OR o.owner_id=?)
            ORDER BY op.operation_date DESC,o.owner_name,b.boat_code""",
            (date_from,date_from,date_to,date_to,owner_id,owner_id)).fetchall()]


def _kayak_owner_month_context(date_from, date_to, path=DB_PATH):
    start=_kayak_owner_validate_date(date_from,"بداية الشهر")
    end=_kayak_owner_validate_date(date_to,"نهاية الشهر")
    d1=date.fromisoformat(start); d2=date.fromisoformat(end)
    if d1.year!=d2.year or d1.month!=d2.month or d1.day!=1 or d2.day!=calendar.monthrange(d2.year,d2.month)[1]:
        raise ValueError("التسوية يجب أن تغطي شهرًا كاملًا من اليوم الأول إلى آخر يوم.")
    with get_connection(path) as c:
        activity=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' ORDER BY activity_id LIMIT 1").fetchone()
        aid=int(activity["activity_id"]) if activity else -1
        gross=float(c.execute("SELECT COALESCE(SUM(total_amount),0) FROM revenues WHERE activity_id=? AND COALESCE(is_cancelled,0)=0 AND date(COALESCE(operation_date,revenue_date)) BETWEEN date(?) AND date(?)",
                              (aid,start,end)).fetchone()[0] or 0)
        refunds=float(c.execute("""SELECT COALESCE(SUM(f.amount),0) FROM refunds f JOIN revenues r ON r.revenue_id=f.source_id
            WHERE f.source_type='REVENUE' AND r.activity_id=? AND date(f.refund_date) BETWEEN date(?) AND date(?)""",
            (aid,start,end)).fetchone()[0] or 0)
        # Keep the owner settlement on exactly the same paid-wage total used by
        # the captain wage period report. This includes unmatched historical cash
        # payments but excludes a voucher already represented by an operation rate.
        wage_summary=captain_wage_period_summary(start,end,path)
        paid_kayak_wages=float(wage_summary["totals"]["kayak_paid"])
        legacy_wage_breakdown=_kayak_legacy_paid_wage_expenses(start,end,path)
        legacy_wages=float(legacy_wage_breakdown["included_total"])
        direct_costs=float(c.execute("""SELECT COALESCE(SUM(e.amount),0) FROM expenses e
            WHERE e.activity_id=? AND date(e.expense_date) BETWEEN date(?) AND date(?)
              AND COALESCE(e.expense_account_code,'') NOT IN ('5101','5102','5117')""",
            (aid,start,end)).fetchone()[0] or 0)
        ops=c.execute("""SELECT b.kayak_boat_id,b.boat_code,b.boat_name,b.owner_id,o.owner_name,
            COUNT(op.operation_id) operating_days
            FROM kayak_fleet_boats b JOIN kayak_owners o USING(owner_id)
            LEFT JOIN kayak_boat_operations op ON op.kayak_boat_id=b.kayak_boat_id
              AND op.operation_date BETWEEN ? AND ?
              AND EXISTS(SELECT 1 FROM revenues r WHERE r.activity_id=?
                AND date(COALESCE(r.operation_date,r.revenue_date))=date(op.operation_date)
                AND COALESCE(r.total_amount,0)>0)
            WHERE (b.active_from IS NULL OR b.active_from<=?) AND (b.active_to IS NULL OR b.active_to>=?)
            GROUP BY b.kayak_boat_id ORDER BY o.owner_name,b.boat_code""",(start,end,aid,end,start)).fetchall()
        revenue_days=int(c.execute("""SELECT COUNT(DISTINCT date(COALESCE(operation_date,revenue_date)))
            FROM revenues WHERE activity_id=? AND COALESCE(is_cancelled,0)=0 AND date(COALESCE(operation_date,revenue_date)) BETWEEN date(?) AND date(?)
              AND COALESCE(total_amount,0)>0""",(aid,start,end)).fetchone()[0] or 0)
    total_days=sum(int(r["operating_days"] or 0) for r in ops)
    boats_used=sum(1 for r in ops if int(r["operating_days"] or 0)>0)
    wages=round(paid_kayak_wages,2)
    net=round(gross-refunds-wages-direct_costs,2)
    return {"period_start":start,"period_end":end,"total_kayak_revenue":round(gross,2),
            "refunds_amount":round(refunds,2),"captain_wages_amount":wages,"captain_wages_accrued":0.0,
            "captain_wages_paid":wages,"captain_wages_legacy_review_only":round(legacy_wage_breakdown["excluded_total"],2),
            "captain_wages_legacy":round(legacy_wages,2),"direct_operating_costs_amount":round(direct_costs,2),
            "net_revenue":net,"total_operating_boat_days":total_days,
            "fleet_boats_used_count":boats_used,"kayak_operating_days":revenue_days,
            "boats":[dict(r) for r in ops]}


def kayak_owner_month_summary(date_from, date_to, path=DB_PATH):
    """Monthly settlement metrics; boat use is restricted to days with positive kayak revenue."""
    context=_kayak_owner_month_context(date_from,date_to,path)
    context["kayak_operating_days"]=int(context.get("kayak_operating_days") or 0)
    return context


def create_kayak_owner_settlement(owner_id, date_from, date_to, share_percent=None, user_id=None,
                                  path=DB_PATH, total_boat_count=None, owner_boat_count=None,
                                  operating_days=None):
    """Create a monthly settlement from actual boats operated on positive kayak-revenue days.

    Net revenue is divided by actual fleet boat-days on revenue days, then multiplied
    by the beneficiary's actual boat-days on those same dates and the agreed percent.
    Optional count/day arguments are validation snapshots only; they cannot override
    the source operation/revenue records.
    """
    owner_id=int(owner_id)
    context=_kayak_owner_month_context(date_from,date_to,path)
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        owner=c.execute("SELECT * FROM kayak_owners WHERE owner_id=? AND is_active=1",(owner_id,)).fetchone()
        if not owner: raise ValueError("المالك أو المستفيد غير موجود أو موقوف.")
        if owner["owner_type"]!="EXTERNAL" or not owner["party_account_id"]: raise ValueError("لا تُنشأ مستحقات مالية للمالك الداخلي (الأكاديمية).")
        pct=round(float(owner["default_share_percent"] if share_percent is None else share_percent),4)
        if not math.isfinite(pct) or pct<0 or pct>100: raise ValueError("النسبة يجب أن تكون بين صفر و100.")
        # Count only fleet boats actually operated on dates with positive kayak revenue.
        owner_boats=[b for b in context["boats"] if int(b["owner_id"])==owner_id and int(b["operating_days"] or 0)>0]
        used_boats=[b for b in context["boats"] if int(b["operating_days"] or 0)>0]
        total_count=len(used_boats)
        owner_count=len(owner_boats)
        days=int(context.get("kayak_operating_days") or 0)
        total_days=int(context["total_operating_boat_days"] or 0)
        owner_days=sum(int(x["operating_days"] or 0) for x in owner_boats)
        if days<=0:
            raise ValueError("لا توجد أيام حققت إيراد كاياك موجبًا خلال الشهر المحدد.")
        if total_count<=0 or total_days<=0:
            raise ValueError("لا توجد سجلات تشغيل فعلية للمراكب في أيام إيراد الكاياك. سجّل المراكب المستخدمة في تلك الأيام أولاً.")
        if owner_count<=0 or owner_days<=0:
            raise ValueError("لا توجد مراكب تابعة لهذا المستفيد مسجلة كمستخدمة في أيام إيراد الكاياك خلال الشهر.")
        if total_boat_count is not None and int(total_boat_count)!=total_count:
            raise ValueError(f"عدد المراكب المستخدمة فعليًا هو {total_count} وليس {int(total_boat_count)}؛ حدّث المعاينة.")
        if owner_boat_count is not None and int(owner_boat_count)!=owner_count:
            raise ValueError(f"عدد مراكب المستفيد المستخدمة فعليًا هو {owner_count} وليس {int(owner_boat_count)}؛ حدّث المعاينة.")
        if operating_days is not None and int(operating_days)!=days:
            raise ValueError(f"عدد أيام وجود إيراد كاياك هو {days} وليس {int(operating_days)}؛ حدّث المعاينة.")
        day_rate=context["net_revenue"]/total_days
        if context["net_revenue"]<=0:
            raise ValueError("صافي إيراد الكاياك بعد خصم المردودات وأجور الكباتن والتكاليف التشغيلية المباشرة ليس موجباً؛ راجع البيانات.")
        due=round(day_rate*owner_days*pct/100,2)
        old=c.execute("SELECT * FROM kayak_owner_settlements WHERE owner_id=? AND period_start=? AND period_end=?",
                      (owner_id,context["period_start"],context["period_end"])).fetchone()
        if old and old["status"] not in {"DRAFT", "REVERSED"}:
            raise ValueError("التسوية معتمدة؛ يجب عكس قيدها أولاً قبل التعديل.")
        if old and old["status"] == "REVERSED":
            paid=float(c.execute("SELECT COALESCE(SUM(amount),0) FROM kayak_owner_payments WHERE settlement_id=?",(int(old["settlement_id"]),)).fetchone()[0] or 0)
            if paid > 0.009:
                raise ValueError("لا يمكن تعديل تسوية سبق سدادها؛ يجب معالجة قيود السداد أولاً.")
            c.execute("UPDATE kayak_owner_settlements SET status='DRAFT',journal_id=NULL,approved_by=NULL,approved_at=NULL WHERE settlement_id=?",(int(old["settlement_id"]),))
            old=c.execute("SELECT * FROM kayak_owner_settlements WHERE settlement_id=?",(int(old["settlement_id"]),)).fetchone()
        snapshot=(context["direct_operating_costs_amount"],total_count,owner_count,days,0)
        if old:
            sid=int(old["settlement_id"])
            c.execute("DELETE FROM kayak_owner_settlement_details WHERE settlement_id=?",(sid,))
            c.execute("""UPDATE kayak_owner_settlements SET owner_name_snapshot=?,total_kayak_revenue=?,refunds_amount=?,
                captain_wages_amount=?,net_revenue=?,total_operating_boat_days=?,owner_operating_boat_days=?,boat_day_rate=?,
                share_percent=?,due_amount=?,direct_operating_costs_amount=?,total_boat_count_snapshot=?,
                owner_boat_count_snapshot=?,operating_days_snapshot=?,manual_formula_snapshot=?,
                bank_name_snapshot=?,bank_account_number_snapshot=?,bank_account_holder_snapshot=?,updated_at=CURRENT_TIMESTAMP
                WHERE settlement_id=?""",
                (owner["owner_name"],context["total_kayak_revenue"],context["refunds_amount"],context["captain_wages_amount"],
                 context["net_revenue"],total_days,owner_days,day_rate,pct,due,*snapshot,owner["bank_name"],
                 owner["bank_account_number"],owner["bank_account_holder"],sid))
        else:
            cur=c.execute("""INSERT INTO kayak_owner_settlements(owner_id,owner_name_snapshot,period_start,period_end,
                total_kayak_revenue,refunds_amount,captain_wages_amount,net_revenue,total_operating_boat_days,
                owner_operating_boat_days,boat_day_rate,share_percent,due_amount,created_by,
                direct_operating_costs_amount,total_boat_count_snapshot,owner_boat_count_snapshot,operating_days_snapshot,manual_formula_snapshot,
                bank_name_snapshot,bank_account_number_snapshot,bank_account_holder_snapshot)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (owner_id,owner["owner_name"],context["period_start"],context["period_end"],context["total_kayak_revenue"],
                 context["refunds_amount"],context["captain_wages_amount"],context["net_revenue"],total_days,owner_days,
                 day_rate,pct,due,user_id,*snapshot,owner["bank_name"],owner["bank_account_number"],owner["bank_account_holder"]))
            sid=int(cur.lastrowid)
        detail_total=0.0
        for index,b in enumerate(owner_boats):
            boat_days=int(b["operating_days"] or 0)
            if index==len(owner_boats)-1:
                boat_due=round(due-detail_total,2)
            else:
                boat_due=round(day_rate*boat_days*pct/100,2)
                detail_total+=boat_due
            c.execute("INSERT INTO kayak_owner_settlement_details(settlement_id,kayak_boat_id,boat_code_snapshot,boat_name_snapshot,operating_days,share_percent,due_amount) VALUES(?,?,?,?,?,?,?)",
                      (sid,int(b["kayak_boat_id"]),b["boat_code"],b["boat_name"],boat_days,pct,boat_due))
        audit(c,user_id,"CREATE" if not old else "RECALCULATE","kayak_owner_settlements",sid,
              f"owner={owner['owner_name']};period={context['period_start']}..{context['period_end']};rate={pct};owner_days={owner_days};all_days={total_days};boats={total_count}/{owner_count};operating_days={days};direct_costs={context['direct_operating_costs_amount']:.2f};due={due:.2f}")
    return kayak_owner_settlement_report(sid,path)


def kayak_owner_settlements_list(owner_id=None, date_from=None, date_to=None, path=DB_PATH):
    for val in (date_from,date_to):
        if val: _kayak_owner_validate_date(val)
    if date_from and date_to and date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    with get_connection(path) as c:
        return [dict(r) for r in c.execute("""SELECT s.*,o.owner_name,o.owner_type,p.account_code,
            COALESCE((SELECT SUM(amount) FROM kayak_owner_payments pay WHERE pay.settlement_id=s.settlement_id),0) paid_amount,
            ROUND(s.due_amount-COALESCE((SELECT SUM(amount) FROM kayak_owner_payments pay WHERE pay.settlement_id=s.settlement_id),0),2) remaining_amount
            FROM kayak_owner_settlements s JOIN kayak_owners o USING(owner_id)
            LEFT JOIN party_accounts p ON p.party_account_id=o.party_account_id
            WHERE (? IS NULL OR s.owner_id=?) AND (? IS NULL OR s.period_end>=?) AND (? IS NULL OR s.period_start<=?)
            ORDER BY s.period_start DESC,o.owner_name""",(owner_id,owner_id,date_from,date_from,date_to,date_to)).fetchall()]


def kayak_owner_settlement_report(settlement_id, path=DB_PATH):
    with get_connection(path) as c:
        s=c.execute("""SELECT x.*,o.owner_type,o.party_account_id,p.account_code
            FROM kayak_owner_settlements x JOIN kayak_owners o USING(owner_id)
            LEFT JOIN party_accounts p ON p.party_account_id=o.party_account_id
            WHERE x.settlement_id=?""",(int(settlement_id),)).fetchone()
        if not s: raise ValueError("التسوية غير موجودة.")
        settlement=dict(s)
        settlement["details"]=[dict(r) for r in c.execute("SELECT * FROM kayak_owner_settlement_details WHERE settlement_id=? ORDER BY boat_code_snapshot",(int(settlement_id),))]
        settlement["payments"]=[dict(r) for r in c.execute("""SELECT pay.*,a.account_name payment_account_name
            FROM kayak_owner_payments pay JOIN accounts a ON a.account_code=pay.payment_account_code
            WHERE pay.settlement_id=? ORDER BY pay.payment_date,pay.payment_id""",(int(settlement_id),))]
        settlement["paid_amount"]=round(sum(float(x["amount"]) for x in settlement["payments"]),2)
        settlement["remaining_amount"]=round(float(settlement["due_amount"])-settlement["paid_amount"],2)
        return settlement


def approve_kayak_owner_settlement(settlement_id, user_id, path=DB_PATH):
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        user=c.execute("SELECT role,is_active FROM users WHERE user_id=?",(int(user_id),)).fetchone()
        if not user or not user["is_active"] or user["role"]!="admin": raise PermissionError("اعتماد تسويات أصحاب المراكب متاح للمدير فقط.")
        s=c.execute("""SELECT x.*,o.owner_name,o.party_account_id,p.account_code
            FROM kayak_owner_settlements x JOIN kayak_owners o USING(owner_id)
            JOIN party_accounts p ON p.party_account_id=o.party_account_id
            WHERE x.settlement_id=?""",(int(settlement_id),)).fetchone()
        if not s: raise ValueError("التسوية أو حساب المالك غير موجود.")
        if s["status"]!="DRAFT": raise ValueError("التسوية ليست مسودة قابلة للاعتماد.")
        if float(s["due_amount"])<=0: raise ValueError("قيمة التسوية صفر؛ لا يوجد قيد لترحيله.")
        jid=post_journal(c,s["period_end"],"KAYAK_OWNER_ACCRUAL",int(settlement_id),
            f"استحقاق حصة {s['owner_name']} من تشغيل الكاياك عن {s['period_start'][:7]}",
            [("5117",float(s["due_amount"]),0),(s["account_code"],0,float(s["due_amount"]))],user_id)
        tx=c.execute("INSERT INTO party_transactions(party_account_id,transaction_date,transaction_kind,amount,offset_account_code,journal_id,notes,created_by) VALUES(?,?, 'PARTY_CREDIT',?,'5117',?,?,?)",
            (int(s["party_account_id"]),s["period_end"],float(s["due_amount"]),jid,f"تسوية شهر {s['period_start'][:7]} رقم {settlement_id}",user_id))
        c.execute("UPDATE kayak_owner_settlements SET status='APPROVED',journal_id=?,approved_by=?,approved_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE settlement_id=?",
                  (jid,user_id,int(settlement_id)))
        audit(c,user_id,"APPROVE","kayak_owner_settlements",int(settlement_id),f"journal={jid};party_transaction={tx.lastrowid};amount={s['due_amount']}")
        return {"settlement_id":int(settlement_id),"journal_id":jid,"due_amount":float(s["due_amount"])}



def approve_and_pay_kayak_owner_settlement(settlement_id, payment_date, user_id, path=DB_PATH, payment_account_code="101"):
    """Approve a month-end owner settlement and pay it from the selected active cash/bank account atomically."""
    sid=int(settlement_id)
    pay_date=_kayak_owner_validate_date(payment_date,"تاريخ الصرف")
    payment_account_code=str(payment_account_code or "101").strip()
    if payment_account_code not in {"101","102","103","104"}:
        raise ValueError("اختر النقدية أو أحد الحسابات البنكية / فودافون كاش المتاحة.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        user=c.execute("SELECT role,is_active FROM users WHERE user_id=?",(int(user_id),)).fetchone()
        if not user or not user["is_active"] or user["role"]!="admin":
            raise PermissionError("اعتماد وصرف تسويات أصحاب المراكب متاح للمدير فقط.")
        s=c.execute("""SELECT x.*,o.owner_name,o.party_account_id,p.account_code
            FROM kayak_owner_settlements x JOIN kayak_owners o USING(owner_id)
            JOIN party_accounts p ON p.party_account_id=o.party_account_id
            WHERE x.settlement_id=?""",(sid,)).fetchone()
        if not s or s["status"]!="DRAFT":
            raise ValueError("لا يمكن اعتماد وصرف إلا مسودة تسوية.")
        amount=round(float(s["due_amount"] or 0),2)
        if amount<=0:
            raise ValueError("قيمة التسوية صفر أو سالبة؛ لا يوجد مبلغ للصرف.")
        payment_account=c.execute("SELECT account_type,is_active,account_name FROM accounts WHERE account_code=?",(payment_account_code,)).fetchone()
        if not payment_account or payment_account["account_type"]!="ASSET" or not payment_account["is_active"]:
            raise ValueError("حساب السداد المحدد غير نشط أو غير متاح.")
        accrual_jid=post_journal(c,s["period_end"],"KAYAK_OWNER_ACCRUAL",sid,
            f"إثبات حصة {s['owner_name']} من تشغيل الكاياك عن {s['period_start'][:7]}",
            [("5117",amount,0),(s["account_code"],0,amount)],user_id)
        c.execute("INSERT INTO party_transactions(party_account_id,transaction_date,transaction_kind,amount,offset_account_code,journal_id,notes,created_by) VALUES(?,?, 'PARTY_CREDIT',?,'5117',?,?,?)",
            (int(s["party_account_id"]),s["period_end"],amount,accrual_jid,f"استحقاق وتسوية شهر {s['period_start'][:7]} رقم {sid}",user_id))
        payment_jid=post_journal(c,pay_date,"KAYAK_OWNER_PAYMENT",sid,
            f"صرف حصة {s['owner_name']} عن {s['period_start'][:7]} من {payment_account['account_name']}",
            [(s["account_code"],amount,0),(payment_account_code,0,amount)],user_id)
        cur=c.execute("INSERT INTO kayak_owner_payments(settlement_id,payment_date,amount,payment_account_code,journal_id,notes,created_by) VALUES(?,?,?,?,?,?,?)",
            (sid,pay_date,amount,payment_account_code,payment_jid,"صرف كامل عند اعتماد التسوية",user_id))
        c.execute("INSERT INTO party_transactions(party_account_id,transaction_date,transaction_kind,amount,offset_account_code,journal_id,notes,created_by) VALUES(?,?, 'PAYMENT',?,?,?, ?,?)",
            (int(s["party_account_id"]),pay_date,amount,payment_account_code,payment_jid,"سداد تسوية رقم " + str(sid),user_id))
        c.execute("UPDATE kayak_owner_settlements SET status='APPROVED',journal_id=?,approved_by=?,approved_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE settlement_id=?",
                  (accrual_jid,user_id,sid))
        audit(c,user_id,"APPROVE_AND_PAY","kayak_owner_settlements",sid,
              f"accrual_journal={accrual_jid};payment_journal={payment_jid};payment_id={cur.lastrowid};payment_account={payment_account_code};amount={amount:.2f};date={pay_date}")
        return {"settlement_id":sid,"journal_id":accrual_jid,"payment_journal_id":payment_jid,
                "payment_id":int(cur.lastrowid),"due_amount":amount,"paid_amount":amount,"remaining_amount":0.0,
                "payment_account_code":payment_account_code,"payment_date":pay_date}


def pay_kayak_owner_settlement(data, user_id, path=DB_PATH):
    sid=int(data.get("settlement_id") or 0); amount=round(float(data.get("amount") or 0),2)
    pay_date=_kayak_owner_validate_date(data.get("payment_date"),"تاريخ السداد")
    cash_code=str(data.get("payment_account_code") or "101").strip()
    if amount<=0: raise ValueError("مبلغ السداد يجب أن يكون أكبر من صفر.")
    if cash_code not in {"101","102","103","104"}:
        raise ValueError("سداد حصة المالك يكون من الصندوق أو البنك أو فودافون كاش فقط (101 أو 102 أو 103 أو 104).")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        s=c.execute("""SELECT x.*,o.owner_name,o.party_account_id,p.account_code
            FROM kayak_owner_settlements x JOIN kayak_owners o USING(owner_id)
            JOIN party_accounts p ON p.party_account_id=o.party_account_id WHERE x.settlement_id=?""",(sid,)).fetchone()
        if not s or s["status"]!="APPROVED": raise ValueError("لا يمكن السداد إلا لتسوية معتمدة.")
        paid=float(c.execute("SELECT COALESCE(SUM(amount),0) FROM kayak_owner_payments WHERE settlement_id=?",(sid,)).fetchone()[0] or 0)
        remaining=round(float(s["due_amount"])-paid,2)
        if amount>remaining+0.009: raise ValueError(f"السداد يتجاوز المتبقي {remaining:.2f} جنيه.")
        bank=c.execute("SELECT account_type,is_active FROM accounts WHERE account_code=?",(cash_code,)).fetchone()
        if not bank or bank["account_type"]!="ASSET" or not bank["is_active"]: raise ValueError("اختر حساب صندوق أو بنك نشط.")
        jid=post_journal(c,pay_date,"KAYAK_OWNER_PAYMENT",sid,f"سداد حصة {s['owner_name']} من تشغيل الكاياك",
                         [(s["account_code"],amount,0),(cash_code,0,amount)],user_id)
        cur=c.execute("INSERT INTO kayak_owner_payments(settlement_id,payment_date,amount,payment_account_code,journal_id,notes,created_by) VALUES(?,?,?,?,?,?,?)",
                      (sid,pay_date,amount,cash_code,jid,str(data.get("notes") or ""),user_id))
        c.execute("INSERT INTO party_transactions(party_account_id,transaction_date,transaction_kind,amount,offset_account_code,journal_id,notes,created_by) VALUES(?,?, 'PAYMENT',?,?,?,?,?)",
                  (int(s["party_account_id"]),pay_date,amount,cash_code,jid,str(data.get("notes") or ""),user_id))
        audit(c,user_id,"PAY","kayak_owner_payments",int(cur.lastrowid),f"settlement={sid};amount={amount};journal={jid};account={cash_code}")
        return {"payment_id":int(cur.lastrowid),"journal_id":jid,"amount":amount,"remaining_amount":round(remaining-amount,2)}


def delete_kayak_owner_settlement_draft(settlement_id, user_id=None, path=DB_PATH):
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT status,owner_name_snapshot,period_start FROM kayak_owner_settlements WHERE settlement_id=?",(int(settlement_id),)).fetchone()
        if not row: raise ValueError("التسوية غير موجودة.")
        if row["status"]!="DRAFT": raise ValueError("لا يجوز حذف تسوية معتمدة أو معكوسة؛ استخدم إجراء العكس المحاسبي.")
        c.execute("DELETE FROM kayak_owner_settlements WHERE settlement_id=?",(int(settlement_id),))
        audit(c,user_id,"DELETE","kayak_owner_settlements",int(settlement_id),f"draft;owner={row['owner_name_snapshot']};period={row['period_start']}")
        return True


def reverse_kayak_owner_settlement(settlement_id, reversal_date, reason, user_id, path=DB_PATH):
    # Check first without holding a write lock; reverse_journal_entry owns the journal transaction.
    with get_connection(path) as c:
        row=c.execute("SELECT * FROM kayak_owner_settlements WHERE settlement_id=?",(int(settlement_id),)).fetchone()
        if not row or row["status"]!="APPROVED" or not row["journal_id"]: raise ValueError("لا توجد تسوية معتمدة قابلة للعكس.")
        paid=float(c.execute("SELECT COALESCE(SUM(amount),0) FROM kayak_owner_payments WHERE settlement_id=?",(int(settlement_id),)).fetchone()[0] or 0)
        if paid>0.009: raise ValueError("لا يمكن عكس التسوية بعد تسجيل سداد؛ اعكس مدفوعات المالك أولاً.")
        original_journal_id=int(row["journal_id"])
    cancel_day=_kayak_owner_validate_date(reversal_date,"تاريخ الإلغاء")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        original=c.execute("SELECT journal_date,is_posted FROM journal_entries WHERE journal_id=?",(original_journal_id,)).fetchone()
        if not original or not int(original['is_posted']): raise ValueError("القيد الأصلي غير موجود أو غير نشط.")
        if c.execute("SELECT 1 FROM accounting_periods WHERE status='CLOSED' AND date_from<=? AND date_to>=? LIMIT 1",(str(original['journal_date']),str(original['journal_date']))).fetchone():
            raise ValueError("لا يمكن إلغاء تسوية يقع قيدها الأصلي داخل فترة محاسبية مغلقة.")
        c.execute("UPDATE journal_entries SET is_posted=0 WHERE journal_id=?",(original_journal_id,))
        c.execute("UPDATE kayak_owner_settlements SET status='REVERSED',updated_at=CURRENT_TIMESTAMP WHERE settlement_id=? AND status='APPROVED'",(int(settlement_id),))
        audit(c,user_id,"CANCEL_IN_PLACE","kayak_owner_settlements",int(settlement_id),f"original_journal={original_journal_id}; cancellation_date={cancel_day}; no_reversal=true; reason={reason}")
    return {"settlement_id":int(settlement_id),"original_journal_id":original_journal_id,"reversal_journal_id":None,"cancellation_date":cancel_day}


def kayak_owner_period_report(owner_id=None, date_from=None, date_to=None, path=DB_PATH):
    for val in (date_from,date_to):
        if val: _kayak_owner_validate_date(val)
    if date_from and date_to and date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    settlements=kayak_owner_settlements_list(owner_id,date_from,date_to,path)
    owners={x["owner_id"]:x for x in kayak_owners_list(path,include_inactive=True)}
    for row in settlements:
        full=kayak_owner_settlement_report(row["settlement_id"],path)
        row["details"]=full["details"]; row["payments"]=full["payments"]
    # Only approved settlements create a posted payable. Drafts remain visible in
    # the detail list but must not be presented as recognized liabilities or due totals.
    approved=[x for x in settlements if x["status"]=="APPROVED"]
    return {"settlements":settlements,"owners":list(owners.values()),
            "total_due":round(sum(float(x["due_amount"] or 0) for x in approved),2),
            "total_paid":round(sum(float(x["paid_amount"] or 0) for x in approved),2),
            "total_remaining":round(sum(float(x["remaining_amount"] or 0) for x in approved),2),
            "date_from":date_from,"date_to":date_to}


def kayak_owner_account_statement(owner_id, date_from=None, date_to=None, path=DB_PATH):
    with get_connection(path) as c:
        row=c.execute("SELECT party_account_id,owner_name,owner_type FROM kayak_owners WHERE owner_id=?",(int(owner_id),)).fetchone()
    if not row: raise ValueError("المالك غير موجود.")
    if row["owner_type"]!="EXTERNAL" or not row["party_account_id"]:
        raise ValueError("الأكاديمية مالك داخلي ولا تملك كشف دائنين.")
    return party_transactions_report(int(row["party_account_id"]),date_from,date_to,path)


def cash_flow_statement(date_from, date_to, path=DB_PATH):
    """Posted-only direct cash-flow summary. Transfers among cash accounts are excluded from net flow."""
    _kayak_owner_validate_date(date_from,"تاريخ البداية"); _kayak_owner_validate_date(date_to,"تاريخ النهاية")
    if date_from>date_to: raise ValueError("تاريخ البداية يجب ألا يتجاوز النهاية.")
    cash_codes={"101","102","103","104"}
    with get_connection(path) as c:
        journals=c.execute("""SELECT j.journal_id,j.journal_date,j.description,l.account_code,l.debit,l.credit,
            a.account_type,a.account_name
            FROM journal_entries j JOIN journal_lines l USING(journal_id)
            JOIN accounts a ON a.account_code=l.account_code
            WHERE j.is_posted=1 AND j.journal_date BETWEEN ? AND ? ORDER BY j.journal_date,j.journal_id,l.line_id""",
            (date_from,date_to)).fetchall()
    grouped={}
    for r in journals:
        grouped.setdefault(r["journal_id"],{"date":r["journal_date"],"description":r["description"],"lines":[]})["lines"].append(dict(r))
    categories={"operating_inflows":0.0,"operating_outflows":0.0,"investing_inflows":0.0,"investing_outflows":0.0,"financing_inflows":0.0,"financing_outflows":0.0}
    detail=[]
    for jid,g in grouped.items():
        cash_debit=sum(float(x["debit"] or 0) for x in g["lines"] if x["account_code"] in cash_codes)
        cash_credit=sum(float(x["credit"] or 0) for x in g["lines"] if x["account_code"] in cash_codes)
        inflow=round(cash_debit,2); outflow=round(cash_credit,2)
        if inflow<=0 and outflow<=0: continue
        counterpart=[x for x in g["lines"] if x["account_code"] not in cash_codes]
        if not counterpart: continue
        # One journal may contain multiple counterpart accounts; classify cash by the strongest substantive line.
        has_investing=any(str(x["account_code"]).startswith(("15","16")) for x in counterpart)
        has_financing=any(x["account_type"]=="EQUITY" or str(x["account_code"]).startswith(("30","31","32")) for x in counterpart)
        if has_investing: group="investing"
        elif has_financing: group="financing"
        else: group="operating"
        if inflow:
            categories[group+"_inflows"]+=inflow
        if outflow:
            categories[group+"_outflows"]+=outflow
        detail.append({"journal_id":jid,"date":g["date"],"description":g["description"],"inflow":inflow,"outflow":outflow,"classification":group})
    for k in categories: categories[k]=round(categories[k],2)
    op=round(categories["operating_inflows"]-categories["operating_outflows"],2)
    inv=round(categories["investing_inflows"]-categories["investing_outflows"],2)
    fin=round(categories["financing_inflows"]-categories["financing_outflows"],2)
    net=round(op+inv+fin,2)
    return {"date_from":date_from,"date_to":date_to,**categories,"net_operating":op,"net_investing":inv,
            "net_financing":fin,"net_change":net,"details":detail,
            "method_note":"تقرير حركة نقدية مباشر مبني على القيود المرحلة وحسابات 101 و102 و103 و104؛ تصنيف الحسابات المقابلة تشغيلي/استثماري/تمويلي مبدئي ويحتاج استكمال تصنيف أي حسابات تمويلية خاصة بالأكاديمية."}


def supplier_subledger_reconciliation(date_from=None, date_to=None, path=DB_PATH):
    """Reconcile supplier master records under the academy's pay-at-purchase rule.

    Supplier accounts remain available for identity and statement controls, but ordinary
    supplier purchases are paid in full at entry. Therefore no payable balance or supplier-
    account journal movement is expected from those purchases.
    """
    if date_from and date_to and date_from > date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    for value in (date_from, date_to):
        if value:
            try:
                if datetime.strptime(str(value), "%Y-%m-%d").date().isoformat() != str(value):
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise ValueError("صيغة التاريخ يجب أن تكون YYYY-MM-DD.") from exc
    with get_connection(path) as c:
        suppliers = c.execute("""SELECT s.supplier_id,s.supplier_name,s.is_active,
            p.party_account_id,p.party_name,p.account_code,a.account_name,a.account_type,a.is_active account_active
            FROM suppliers s
            LEFT JOIN party_accounts p ON p.party_type='SUPPLIER' AND p.party_id=s.supplier_id
            LEFT JOIN accounts a ON a.account_code=p.account_code
            ORDER BY s.supplier_name COLLATE NOCASE""").fetchall()
        rows=[]
        for supplier in suppliers:
            r=dict(supplier); issues=[]
            if not r["party_account_id"]:
                issues.append("لا يوجد حساب أستاذ مساعد مستقل مربوط بالمورد")
                debit=credit=balance=0.0
            else:
                if r["account_type"] not in {"LIABILITY", "EQUITY"}:
                    issues.append("طبيعة حساب المورد ليست التزامًا أو حقوق ملكية")
                if not r["account_active"]:
                    issues.append("حساب المورد موقوف")
                params=[r["account_code"]]
                date_sql=""
                if date_from:
                    date_sql += " AND j.journal_date>=?"; params.append(date_from)
                if date_to:
                    date_sql += " AND j.journal_date<=?"; params.append(date_to)
                totals=c.execute("""SELECT COALESCE(SUM(l.debit),0) debit,
                    COALESCE(SUM(l.credit),0) credit FROM journal_lines l
                    JOIN journal_entries j ON j.journal_id=l.journal_id
                    WHERE l.account_code=? AND j.is_posted=1"""+date_sql,params).fetchone()
                debit=round(float(totals["debit"]),2); credit=round(float(totals["credit"]),2)
                # Purchases are settled in full at purchase; supplier liability ledgers
                # must not accumulate invoice or payment balances under this policy.
                balance=round(credit-debit,2)
                if debit > 0.009 or credit > 0.009:
                    issues.append("حركة على حساب المورد رغم اعتماد السداد الكامل عند الشراء")
            r.update({"debit":debit,"credit":credit,"credit_balance":max(0.0,balance),
                      "debit_balance":max(0.0,-balance),"status":"مطابق" if not issues else "يتطلب مراجعة",
                      "issues":"؛ ".join(issues)})
            rows.append(r)
        orphaned=c.execute("""SELECT p.party_account_id,p.party_id,p.party_name,p.account_code
            FROM party_accounts p LEFT JOIN suppliers s ON s.supplier_id=p.party_id
            WHERE p.party_type='SUPPLIER' AND (p.party_id IS NULL OR s.supplier_id IS NULL)
            ORDER BY p.party_account_id""").fetchall()
    return {"rows":rows,"total":len(rows),"matched":sum(x["status"]=="مطابق" for x in rows),
            "mismatched":sum(x["status"]!="مطابق" for x in rows),"orphaned_party_accounts":[dict(x) for x in orphaned],
            "total_debit":round(sum(x["debit"] for x in rows),2),
            "total_credit":round(sum(x["credit"] for x in rows),2),
            "total_credit_balance":round(sum(x["credit_balance"] for x in rows),2),
            "total_debit_balance":round(sum(x["debit_balance"] for x in rows),2),
            "date_from":date_from,"date_to":date_to}


def party_account_balances_report(date_from=None, date_to=None, party_type=None, path=DB_PATH):
    """Posted-only subledger balances by linked party with opening and period movement."""
    if date_from and date_to and date_from>date_to:
        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
    for value in (date_from,date_to):
        if value:
            try: datetime.strptime(str(value),"%Y-%m-%d")
            except ValueError as exc: raise ValueError("صيغة التاريخ يجب أن تكون YYYY-MM-DD.") from exc
    allowed={"SUPPLIER","CUSTOMER","BOARD_MEMBER","OTHER"}
    if party_type and party_type not in allowed: raise ValueError("نوع الطرف غير صحيح.")
    where="WHERE (? IS NULL OR p.party_type=?)"
    params=[party_type,party_type]
    with get_connection(path) as c:
        parties=c.execute(f"""SELECT p.party_account_id,p.party_type,p.party_id,p.party_name,
            p.account_code,a.account_name,a.account_type,
            COALESCE(SUM(CASE WHEN j.is_posted=1 AND ? IS NOT NULL AND j.journal_date<? THEN l.debit ELSE 0 END),0) opening_debit,
            COALESCE(SUM(CASE WHEN j.is_posted=1 AND ? IS NOT NULL AND j.journal_date<? THEN l.credit ELSE 0 END),0) opening_credit,
            COALESCE(SUM(CASE WHEN j.is_posted=1 AND (? IS NULL OR j.journal_date>=?) AND (? IS NULL OR j.journal_date<=?) THEN l.debit ELSE 0 END),0) period_debit,
            COALESCE(SUM(CASE WHEN j.is_posted=1 AND (? IS NULL OR j.journal_date>=?) AND (? IS NULL OR j.journal_date<=?) THEN l.credit ELSE 0 END),0) period_credit
            FROM party_accounts p JOIN accounts a ON a.account_code=p.account_code
            LEFT JOIN journal_lines l ON l.account_code=p.account_code
            LEFT JOIN journal_entries j ON j.journal_id=l.journal_id
            {where}
            GROUP BY p.party_account_id
            ORDER BY CASE p.party_type WHEN 'SUPPLIER' THEN 0 WHEN 'BOARD_MEMBER' THEN 1 WHEN 'OTHER' THEN 2 WHEN 'CUSTOMER' THEN 3 ELSE 4 END,
                     p.party_name""",
            [date_from,date_from,date_from,date_from,
             date_from,date_from,date_to,date_to,
             date_from,date_from,date_to,date_to,party_type,party_type]).fetchall()
    rows=[]
    for r in parties:
        x=dict(r); debit_normal=x["account_type"]=="ASSET"
        opening_raw=float(x["opening_debit"])-float(x["opening_credit"])
        period_raw=float(x["period_debit"])-float(x["period_credit"])
        x["normal_side"]="مدين" if debit_normal else "دائن"
        x["opening_balance"]=round(opening_raw if debit_normal else -opening_raw,2)
        x["period_debit"]=round(float(x["period_debit"]),2); x["period_credit"]=round(float(x["period_credit"]),2)
        x["closing_balance"]=round(x["opening_balance"]+(period_raw if debit_normal else -period_raw),2)
        if abs(x["opening_balance"])<0.005: x["opening_balance"]=0.0
        if abs(x["closing_balance"])<0.005: x["closing_balance"]=0.0
        x["closing_side_actual"]=(x["normal_side"] if x["closing_balance"]>=0 else ("دائن" if debit_normal else "مدين"))
        x["opening_debit_balance"]=round(max(0,x["opening_balance"]) if debit_normal else max(0,-x["opening_balance"]),2)
        x["opening_credit_balance"]=round(max(0,-x["opening_balance"]) if debit_normal else max(0,x["opening_balance"]),2)
        x["closing_debit_balance"]=round(max(0,x["closing_balance"]) if debit_normal else max(0,-x["closing_balance"]),2)
        x["closing_credit_balance"]=round(max(0,-x["closing_balance"]) if debit_normal else max(0,x["closing_balance"]),2)
        rows.append(x)
    return {"rows":rows,"total_parties":len(rows),
        "total_period_debit":round(sum(r["period_debit"] for r in rows),2),
        "total_period_credit":round(sum(r["period_credit"] for r in rows),2),
        "total_opening_debit_balance":round(sum(r["opening_debit_balance"] for r in rows),2),
        "total_opening_credit_balance":round(sum(r["opening_credit_balance"] for r in rows),2),
        "total_closing_debit_balance":round(sum(r["closing_debit_balance"] for r in rows),2),
        "total_closing_credit_balance":round(sum(r["closing_credit_balance"] for r in rows),2),
        "date_from":date_from,"date_to":date_to}


def get_staff_advance_balance(staff_id,path=DB_PATH):
    with get_connection(path) as c:
        row=c.execute("""SELECT COALESCE(SUM(a.amount),0) total,
          COALESCE((SELECT SUM(r.amount) FROM staff_advance_repayments r JOIN staff_advances x USING(advance_id) WHERE x.staff_id=?),0) repaid,
          COALESCE((SELECT SUM(o.amount) FROM staff_advance_offsets o JOIN staff_advances x USING(advance_id) WHERE x.staff_id=?),0) offset_amount
          FROM staff_advances a WHERE a.staff_id=?""",(int(staff_id),int(staff_id),int(staff_id))).fetchone()
        total,repaid,offset_amount=map(float,row)
        return {"total":round(total,2),"repaid":round(repaid,2),"offset":round(offset_amount,2),"remaining":round(total-repaid-offset_amount,2)}

def create_staff_final_settlement(data,user_id,path=DB_PATH):
    sid=int(data["staff_id"]); day=str(data["settlement_date"]); reason=str(data.get("reason") or "").strip()
    date.fromisoformat(day)
    benefits=round(float(data.get("benefits_amount",0)),2); deductions=round(float(data.get("deductions_amount",0)),2)
    offset=round(float(data.get("advance_offset",0)),2)
    if not reason: raise ValueError("يجب إدخال سبب/نوع المخالصة.")
    if min(benefits,deductions,offset)<0 or deductions>benefits: raise ValueError("تحقق من قيمة المستحقات والخصومات.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        staff=c.execute("SELECT * FROM staff_members WHERE staff_id=?",(sid,)).fetchone()
        if not staff: raise ValueError("العامل غير موجود.")
        adv=c.execute("SELECT COALESCE(SUM(a.amount),0)-COALESCE((SELECT SUM(r.amount) FROM staff_advance_repayments r JOIN staff_advances x USING(advance_id) WHERE x.staff_id=?),0)-COALESCE((SELECT SUM(o.amount) FROM staff_advance_offsets o JOIN staff_advances x USING(advance_id) WHERE x.staff_id=?),0) FROM staff_advances a WHERE a.staff_id=?",(sid,sid,sid)).fetchone()[0]
        if offset>float(adv)+0.009: raise ValueError(f"خصم السلف يتجاوز الرصيد المفتوح {float(adv):.2f}.")
        existing=c.execute("""SELECT settlement_no FROM staff_final_settlements
            WHERE staff_id=? AND status<>'ملغي' LIMIT 1""",(sid,)).fetchone()
        if existing:
            raise ValueError(f"توجد مخالصة سابقة للعامل ({existing['settlement_no']})؛ راجعها قبل إنشاء مخالصة أخرى.")
        net=round(benefits-deductions-offset,2)
        if net<0: raise ValueError("لا يجوز أن ينتج عن المخالصة مبلغ سالب.")
        no=f"SET-{day[:4]}-{c.execute('SELECT COUNT(*) FROM staff_final_settlements WHERE settlement_date LIKE ?', (day[:4]+'%',)).fetchone()[0]+1:05d}"
        cur=c.execute("INSERT INTO staff_final_settlements(settlement_no,staff_id,settlement_date,reason,benefits_amount,deductions_amount,advance_offset,net_amount,created_by) VALUES(?,?,?,?,?,?,?,?,?)",(no,sid,day,reason,benefits,deductions,offset,net,user_id))
        settlement_id=cur.lastrowid
        if offset>0:
            open_advances=c.execute("""SELECT a.advance_id,a.amount-COALESCE((SELECT SUM(r.amount) FROM staff_advance_repayments r WHERE r.advance_id=a.advance_id),0)-COALESCE((SELECT SUM(o.amount) FROM staff_advance_offsets o WHERE o.advance_id=a.advance_id),0) remaining
                FROM staff_advances a WHERE a.staff_id=? ORDER BY a.advance_date,a.advance_id""",(sid,)).fetchall()
            left=offset
            for advance in open_advances:
                take=min(left,max(0.0,float(advance["remaining"])))
                if take>0:
                    c.execute("INSERT INTO staff_advance_offsets(advance_id,settlement_id,amount,created_by) VALUES(?,?,?,?)",(advance["advance_id"],settlement_id,take,user_id))
                    left=round(left-take,2)
                if left<=0.009: break
            if left>0.009: raise ValueError("تعذر توزيع تسوية السلف على أرصدتها المفتوحة.")
        expense="5105" if staff["staff_type"]=="موظف" else "5106"
        c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type) VALUES('5105','رواتب الموظفين والإداريين','EXPENSE')")
        c.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type) VALUES('5106','أجور العمال والفنيين والعمالة اليومية','EXPENSE')")
        if benefits>0:
            jid=post_journal(c,day,"STAFF_FINAL_SETTLEMENT_ACCRUAL",settlement_id,f"استحقاق مخالصة نهائية - {staff['full_name']} - {no}",[(expense,benefits,0),("208",0,benefits)],user_id)
            c.execute("UPDATE staff_final_settlements SET accrual_journal_id=? WHERE settlement_id=?",(jid,settlement_id))
        if deductions>0:
            post_journal(c,day,"STAFF_FINAL_SETTLEMENT_DEDUCTION",settlement_id,f"خصومات مخالصة نهائية - {staff['full_name']} - {no}",[("208",deductions,0),(expense,0,deductions)],user_id)
        if offset>0:
            jid=post_journal(c,day,"STAFF_FINAL_SETTLEMENT_ADVANCE",settlement_id,f"تسوية سلف من مخالصة - {staff['full_name']} - {no}",[("208",offset,0),("220",0,offset)],user_id)
            c.execute("UPDATE staff_final_settlements SET advance_journal_id=? WHERE settlement_id=?",(jid,settlement_id))
        audit(c,user_id,"CREATE","staff_final_settlements",settlement_id,no)
        return settlement_id

def approve_staff_final_settlement(settlement_id,user_id,path=DB_PATH):
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        user=c.execute("SELECT role,is_active FROM users WHERE user_id=?",(int(user_id),)).fetchone()
        if not user or not user["is_active"] or str(user["role"]).lower()!="admin":
            raise PermissionError("اعتماد مخالصة نهاية الخدمة متاح لمدير النظام فقط.")
        row=c.execute("SELECT * FROM staff_final_settlements WHERE settlement_id=?",(int(settlement_id),)).fetchone()
        if not row or row["status"]=="ملغي": raise ValueError("المخالصة غير متاحة للاعتماد.")
        if row["approval_status"]=="معتمدة": raise ValueError("المخالصة معتمدة بالفعل.")
        if float(row["net_amount"])<=0: raise ValueError("صافي المخالصة صفر؛ لا يلزم اعتماد للصرف.")
        c.execute("UPDATE staff_final_settlements SET approval_status='معتمدة',approved_by=?,approved_at=CURRENT_TIMESTAMP WHERE settlement_id=?",(user_id,int(settlement_id)))
        audit(c,user_id,"APPROVE","staff_final_settlements",int(settlement_id),row["settlement_no"])
        return {"settlement_id":int(settlement_id),"approval_status":"معتمدة"}


def pay_staff_final_settlement(data,user_id,path=DB_PATH):
    sid=int(data["settlement_id"]); amount=round(float(data["amount"]),2); day=str(data["payment_date"]); date.fromisoformat(day)
    if amount<=0: raise ValueError("مبلغ الصرف يجب أن يكون أكبر من صفر.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT s.*,m.full_name FROM staff_final_settlements s JOIN staff_members m USING(staff_id) WHERE settlement_id=?",(sid,)).fetchone()
        if not row or row["status"]=="ملغي": raise ValueError("المخالصة غير متاحة للصرف.")
        if row["approval_status"]!="معتمدة": raise ValueError("يجب اعتماد المخالصة من مدير النظام قبل الصرف.")
        remaining=round(row["net_amount"]-row["paid_amount"],2)
        if amount>remaining+0.009: raise ValueError(f"مبلغ الصرف يتجاوز المتبقي {remaining:.2f}.")
        account=str(data.get("payment_account_code") or "101")
        if not c.execute("SELECT 1 FROM accounts WHERE account_code=? AND account_type='ASSET' AND is_active=1",(account,)).fetchone(): raise ValueError("حساب الصرف غير صالح أو غير نشط.")
        seq=c.execute("SELECT COUNT(*) FROM staff_final_settlement_payments WHERE settlement_id=?",(sid,)).fetchone()[0]+1
        receipt=f"SET-PAY-{sid}-{seq}"
        jid=post_journal(c,day,"STAFF_FINAL_SETTLEMENT_PAYMENT",sid,f"صرف مخالصة {row['full_name']} - {receipt}",[("208",amount,0),(account,0,amount)],user_id)
        cur=c.execute("INSERT INTO staff_final_settlement_payments(settlement_id,payment_date,amount,payment_account_code,journal_id,receipt_no,created_by) VALUES(?,?,?,?,?,?,?)",(sid,day,amount,account,jid,receipt,user_id))
        paid=round(float(row["paid_amount"])+amount,2); status="مكتمل" if paid>=float(row["net_amount"])-0.009 else "مستحق"
        c.execute("UPDATE staff_final_settlements SET paid_amount=?,status=? WHERE settlement_id=?",(paid,status,sid))
        audit(c,user_id,"CREATE","staff_final_settlement_payments",cur.lastrowid,receipt)
        return {"payment_id":cur.lastrowid,"receipt_no":receipt,"journal_id":jid,"remaining":round(float(row["net_amount"])-paid,2)}


def get_staff_final_settlement_report(settlement_id,path=DB_PATH):
    """Return a complete, read-only settlement dossier with payment and advance detail."""
    sid=int(settlement_id)
    with get_connection(path) as c:
        row=c.execute("""SELECT s.*,m.full_name,m.staff_type,m.job_title,m.phone,
                    creator.full_name created_by_name,approver.full_name approved_by_name
                    FROM staff_final_settlements s
                    JOIN staff_members m USING(staff_id)
                    LEFT JOIN users creator ON creator.user_id=s.created_by
                    LEFT JOIN users approver ON approver.user_id=s.approved_by
                    WHERE s.settlement_id=?""",(sid,)).fetchone()
        if not row: raise ValueError("المخالصة المطلوبة غير موجودة.")
        payments=[dict(x) for x in c.execute("""SELECT p.payment_id,p.payment_date,p.amount,
                    p.payment_account_code,a.account_name,p.journal_id,p.receipt_no,
                    u.full_name created_by_name
                    FROM staff_final_settlement_payments p
                    LEFT JOIN accounts a ON a.account_code=p.payment_account_code
                    LEFT JOIN users u ON u.user_id=p.created_by
                    WHERE p.settlement_id=? ORDER BY p.payment_date,p.payment_id""",(sid,)).fetchall()]
        offsets=[dict(x) for x in c.execute("""SELECT o.offset_id,o.amount,a.advance_id,a.advance_date,
                    a.beneficiary_name,a.notes
                    FROM staff_advance_offsets o JOIN staff_advances a USING(advance_id)
                    WHERE o.settlement_id=? ORDER BY a.advance_date,a.advance_id""",(sid,)).fetchall()]
        result=dict(row)
        result["payments"]=payments
        result["advance_offsets"]=offsets
        result["total_payments"]=round(sum(float(x["amount"]) for x in payments),2)
        result["total_advance_offsets"]=round(sum(float(x["amount"]) for x in offsets),2)
        result["remaining_amount"]=round(float(result["net_amount"])-float(result["paid_amount"]),2)
        return result


def list_staff_final_settlements(staff_id=None,path=DB_PATH):
    with get_connection(path) as c:
        sql="SELECT s.*,m.full_name,m.staff_type FROM staff_final_settlements s JOIN staff_members m USING(staff_id)"
        args=[]
        if staff_id is not None: sql+=" WHERE s.staff_id=?"; args.append(int(staff_id))
        sql+=" ORDER BY s.settlement_date DESC,s.settlement_id DESC"
        return [dict(r) for r in c.execute(sql,args).fetchall()]


def create_equipment_incident(data, user_id=None, path=DB_PATH):
    """Record an equipment loss/damage case without posting or changing stock before approval."""
    day=str(data.get("incident_date") or "").strip()
    try:
        if date.fromisoformat(day).isoformat()!=day: raise ValueError
    except Exception:
        raise ValueError("تاريخ الواقعة غير صحيح.")
    party=str(data.get("party_name") or "").strip()
    desc=str(data.get("description") or "").strip(); qty=float(data.get("quantity") or 0)
    due=round(float(data.get("compensation_due") or 0),2); received=round(float(data.get("compensation_received") or 0),2)
    if not party or not desc: raise ValueError("اسم المسؤول ووصف الواقعة حقول مطلوبة.")
    if qty<=0 or due<0 or received<0 or received>due+0.01: raise ValueError("راجع الكمية وقيمة التعويض والمبلغ المحصل.")
    asset_id=data.get("asset_id") or None; equipment_id=data.get("equipment_id") or None
    if bool(asset_id)==bool(equipment_id): raise ValueError("اختر المعدة من سجل الأصول أو سجل المخزون فقط.")
    with get_connection(path) as c:
        c.execute("BEGIN IMMEDIATE")
        if asset_id:
            row=c.execute("SELECT asset_name,quantity,acquisition_cost,asset_account_code FROM fixed_assets WHERE asset_id=? AND is_active=1",(int(asset_id),)).fetchone()
        else:
            row=c.execute("SELECT equipment_name,quantity,opening_unit_cost,NULL FROM equipment_inventory WHERE equipment_id=?",(int(equipment_id),)).fetchone()
        if not row: raise ValueError("المعدة المحددة غير موجودة أو غير نشطة.")
        if qty>float(row[1] or 0)+0.0001: raise ValueError("الكمية المتأثرة أكبر من الكمية المسجلة حالياً.")
        unit_cost=data.get("unit_cost")
        if unit_cost in (None,""): unit_cost=(float(row[2] or 0)/max(float(row[1] or 1),1) if asset_id else row[2])
        unit_cost=None if unit_cost in (None,"") else round(float(unit_cost),2)
        carrying=data.get("carrying_value")
        carrying=round(float(carrying),2) if carrying not in (None,"") else None
        cur=c.execute("""INSERT INTO equipment_incidents(incident_date,party_name,party_type,activity_name,incident_type,item_type,asset_id,equipment_id,item_name,quantity,unit_cost,carrying_value,compensation_due,compensation_received,receipt_date,receipt_method,description,accounting_status,approval_status,notes,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'PENDING_REVIEW','DRAFT',?,?)""",
          (day,party,data.get("party_type") or "CUSTOMER",data.get("activity_name") or "",data.get("incident_type") or "LOSS",
           "ASSET" if asset_id else "INVENTORY",int(asset_id) if asset_id else None,int(equipment_id) if equipment_id else None,
           str(row[0]),qty,unit_cost,carrying,due,received,data.get("receipt_date") or None,data.get("receipt_method") or None,desc,str(data.get("notes") or ""),user_id))
        incident_id=int(cur.lastrowid)
        audit(c,user_id,"CREATE","equipment_incidents",incident_id,f"item={row[0]};qty={qty};due={due};received={received};status=PENDING_REVIEW")
        return {"incident_id":incident_id,"item_name":str(row[0]),"quantity":qty,"compensation_due":due,"compensation_received":received,"net_uncollected":round(due-received,2),"accounting_status":"PENDING_REVIEW","approval_status":"DRAFT"}

def equipment_incident_report(date_from=None,date_to=None,party_name=None,path=DB_PATH):
    with get_connection(path) as c:
        rows=[dict(r) for r in c.execute("""SELECT * FROM equipment_incidents WHERE (? IS NULL OR incident_date>=?) AND (? IS NULL OR incident_date<=?) AND (? IS NULL OR party_name LIKE ?) ORDER BY incident_date DESC,incident_id DESC""",(date_from,date_from,date_to,date_to,party_name,f"%{party_name}%" if party_name else None))]
    return {"rows":rows,"count":len(rows),"total_due":round(sum(float(r['compensation_due'] or 0) for r in rows),2),"total_received":round(sum(float(r['compensation_received'] or 0) for r in rows),2),"total_outstanding":round(sum(float(r['compensation_due'] or 0)-float(r['compensation_received'] or 0) for r in rows),2)}
