from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security


class Stage289GeneralLedgerPermissionTests(unittest.TestCase):
    def test_all_general_ledger_views_use_registered_view_action(self):
        app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        for method, next_method in (
            ("def show_general_ledger(", "def show_trial_balance_detailed("),
            ("def show_trial_balance_detailed(", "def show_account_statement("),
            ("def show_account_statement(", "def some_nonexistent_method("),
        ):
            if method not in app:
                continue
            start = app.index(method)
            end = app.index(next_method, start) if next_method in app[start:] else len(app)
            block = app[start:end]
            self.assertIn('self.authorize("journals","view")', block.replace('self.authorize("journals", "view")', 'self.authorize("journals","view")'))
            self.assertNotIn('self.authorize("journals","read")', block)
            self.assertNotIn('self.authorize("journals", "read")', block)

    def test_admin_role_can_view_general_ledger_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "permission.sqlite"
            db.initialize(path)
            with db.get_connection(path) as conn:
                security.create_first_admin(conn, "stage289_admin", "مدير اختبار", "Stage289#SecureAdmin2026")
                user_id = conn.execute("SELECT user_id FROM users WHERE username=?", ("stage289_admin",)).fetchone()[0]
                self.assertTrue(security.allowed(conn, user_id, "journals", "view"))
                self.assertTrue(security.allowed(conn, user_id, "journals", "export"))

    def test_legacy_mixed_case_admin_role_is_migrated_and_can_view_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy-admin.sqlite"
            db.initialize(path)
            salt, digest = db.make_password("LegacyAdmin#Secure2026")
            with db.get_connection(path) as conn:
                cur = conn.execute(
                    "INSERT INTO users(username,full_name,salt,password_hash,role,role_code,is_active) VALUES(?,?,?,?,?,?,1)",
                    ("old_admin", "مدير قديم", salt, digest, "admin", None),
                )
                user_id = cur.lastrowid
                security.initialize(conn)
                migrated = conn.execute("SELECT role_code FROM users WHERE user_id=?", (user_id,)).fetchone()[0]
                self.assertEqual(migrated, "ADMIN")
                self.assertTrue(security.allowed(conn, user_id, "journals", "view"))
                self.assertTrue(security.allowed(conn, user_id, "reports", "view"))

    def test_admin_legacy_fallback_does_not_depend_on_username(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy-admin-fallback.sqlite"
            db.initialize(path)
            salt, digest = db.make_password("AnotherAdmin#Secure2026")
            with db.get_connection(path) as conn:
                cur = conn.execute(
                    "INSERT INTO users(username,full_name,salt,password_hash,role,role_code,is_active) VALUES(?,?,?,?,?,?,1)",
                    ("finance_manager", "مدير مالي", salt, digest, "admin", ""),
                )
                self.assertTrue(security.allowed(conn, cur.lastrowid, "journals", "view"))

    def test_known_lowercase_role_code_is_canonicalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy-role-code.sqlite"
            db.initialize(path)
            salt, digest = db.make_password("CanonicalAdmin#2026")
            with db.get_connection(path) as conn:
                cur = conn.execute(
                    "INSERT INTO users(username,full_name,salt,password_hash,role,role_code,is_active) VALUES(?,?,?,?,?,?,1)",
                    ("canonical_admin", "مدير", salt, digest, "admin", "admin"),
                )
                security.initialize(conn)
                self.assertEqual(conn.execute("SELECT role_code FROM users WHERE user_id=?", (cur.lastrowid,)).fetchone()[0], "ADMIN")
                self.assertTrue(security.allowed(conn, cur.lastrowid, "journals", "view"))


class Stage289StandardFormLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")

    def test_standard_dialog_keeps_action_bar_and_supports_native_window_controls(self):
        block = self.app[self.app.index("class FormDialog("):self.app.index("class AcademyWindow(")]
        for token in (
            'self.resizable(True,True)', 'self.overrideredirect(False)',
            'self.wm_attributes("-toolwindow",False)', 'OarActionButton(controls,text=label,command=callback',
            'for label,callback in (("تصغير",minimize_window)',
            'for label,callback in (("تصغير",minimize_window),("تكبير",maximize_window)',
            'footer.pack(side="bottom",fill="x")', 'canvas.configure(yscrollcommand=scrollbar.set)',
        ):
            self.assertIn(token, block)
        self.assertNotIn("self.transient(parent)", block)

    def test_standard_dialog_uses_compact_aligned_rtl_fields_and_fixed_footer(self):
        block = self.app[self.app.index("class FormDialog("):self.app.index("class AcademyWindow(")]
        self.assertIn('row_width=min(720,max(620,form_w-120))', block)
        self.assertIn('row.grid_columnconfigure(0,minsize=390,weight=0)', block)
        self.assertIn('row.grid_columnconfigure(0,minsize=390,weight=0)', block)
        self.assertIn('row.grid_columnconfigure(1,minsize=label_column,weight=0)', block)
        self.assertIn('field_width=18 if is_date else (22 if is_numeric else 34)', block)
        self.assertIn('ttk.Entry(row,width=field_width', block)
        self.assertIn('w=ttk.Combobox(row,values=opts,state=("normal" if free_name_field else "readonly"),', block)
        self.assertIn('wraplength=max(210,label_column-22)', block)

    def test_fixed_assets_and_party_forms_use_the_same_standard_dialog(self):
        asset = self.app[self.app.index("    def add_asset(self):"):self.app.index("    def edit_selected_fixed_asset_metadata(")]
        party = self.app[self.app.index("    def manage_party_account("):self.app.index("    def record_party_transaction_ui(")]
        transaction = self.app[self.app.index("    def record_party_transaction_ui("):self.app.index("    def show_party_account_statement(")]
        supplier = self.app[self.app.index("    def manage_suppliers("):self.app.index("    def add_platform_service(")]
        self.assertIn('self.dialog("تسجيل أصل ثابت وربطه بدفتر اليومية",fields,save)', asset)
        self.assertIn('FormDialog(self,"إنشاء حساب طرف مستقل"', party)
        self.assertIn('FormDialog(self,"تسجيل معاملة على حساب طرف"', transaction)
        self.assertIn('self.dialog("إضافة مورد جديد",fields,fn)', supplier)

    def test_party_form_choices_are_arabic_but_saved_as_database_codes(self):
        party = self.app[self.app.index("    def manage_party_account("):self.app.index("    def record_party_transaction_ui(")]
        self.assertIn('{"مورد":"SUPPLIER","عميل":"CUSTOMER"', party)
        self.assertIn('{"أصل":"ASSET","التزام":"LIABILITY"', party)
        self.assertIn('data["party_type"]=party_types.get', party)
        self.assertIn('data["account_type"]=account_types.get', party)

    def test_kayak_owner_workspace_is_resizable_and_has_explicit_controls(self):
        block = self.app[self.app.index("    def show_kayak_owner_management("):self.app.index("    def show_kayak_owner_statement(")]
        self.assertIn('win.resizable(True,True)', block)
        self.assertIn('for label,callback in (("تصغير",minimize_owner_window)', block)
        self.assertIn('for label,callback in (("تصغير",minimize_owner_window),("تكبير",maximize_owner_window)', block)
        self.assertIn('for label,callback in (("تصغير",minimize_owner_window),("تكبير",maximize_owner_window),("استعادة",restore_owner_window))', block)
        self.assertNotIn('win.transient(self)', block)


if __name__ == "__main__":
    unittest.main()

    def test_legacy_admin_alias_with_nonempty_placeholder_code_is_migrated_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy-admin-alias.sqlite"
            db.initialize(path)
            salt, digest = db.make_password("LegacyAliasAdmin#2026")
            with db.get_connection(path) as conn:
                cur = conn.execute(
                    "INSERT INTO users(username,full_name,salt,password_hash,role,role_code,is_active) VALUES(?,?,?,?,?,?,1)",
                    ("local_admin", "مدير قديم", salt, digest, "مدير النظام", "SYSTEM_ADMIN"),
                )
                security.initialize(conn)
                self.assertEqual(
                    conn.execute("SELECT role_code FROM users WHERE user_id=?", (cur.lastrowid,)).fetchone()[0],
                    "ADMIN",
                )
                self.assertTrue(security.allowed(conn, cur.lastrowid, "journals", "view"))
                session = security.login(conn, "local_admin", "LegacyAliasAdmin#2026")
                self.assertEqual(session["role_code"], "ADMIN")

    def test_unknown_user_code_does_not_grant_admin_from_username(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unknown-role.sqlite"
            db.initialize(path)
            salt, digest = db.make_password("UnknownRole#2026")
            with db.get_connection(path) as conn:
                cur = conn.execute(
                    "INSERT INTO users(username,full_name,salt,password_hash,role,role_code,is_active) VALUES(?,?,?,?,?,?,1)",
                    ("admin", "مستخدم عادي", salt, digest, "operator", "UNKNOWN_ROLE"),
                )
                security.initialize(conn)
                self.assertEqual(
                    conn.execute("SELECT role_code FROM users WHERE user_id=?", (cur.lastrowid,)).fetchone()[0],
                    "REVENUE",
                )
                self.assertFalse(security.allowed(conn, cur.lastrowid, "journals", "view"))
