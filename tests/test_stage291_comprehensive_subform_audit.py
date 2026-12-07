from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

APP = ROOT / "src" / "app.py"
SECURITY = ROOT / "src" / "security_adapter.py"


def test_every_application_child_window_uses_the_shared_resizable_shell():
    source = APP.read_text(encoding="utf-8")
    assert "class OarStandardToplevel(tk.Toplevel):" in source
    assert "class FormDialog(OarStandardToplevel):" in source
    assert "tk.Toplevel(" not in source
    shell = source[source.index("class OarStandardToplevel("):source.index("class FormDialog(")]
    assert 'self.resizable(True, True)' in shell
    assert 'self.overrideredirect(False)' in shell
    assert 'self.wm_attributes("-toolwindow", False)' in shell
    assert 'self.tk.call("wm", "transient", self._w, "")' in shell
    assert 'self.bind("<F11>", self._oar_toggle_maximize, add="+")' in shell


def test_standard_form_has_aligned_labels_visible_footer_and_wider_date_fields():
    source = APP.read_text(encoding="utf-8")
    block = source[source.index("class FormDialog("):source.index("class AcademyWindow(")]
    assert "row.grid_columnconfigure(0,minsize=390,weight=0)" in block
    assert "row.grid_columnconfigure(1,minsize=label_column,weight=0)" in block
    assert 'wraplength=max(210,label_column-22)' in block
    assert 'field_width=18 if is_date else (22 if is_numeric else 34)' in block
    assert 'for widget in (canvas,body)' in block
    assert 'widget.bind("<MouseWheel>",scroll_form,add="+")' in block
    assert 'self.bind("<Control-s>"' in block
    assert 'footer.pack(side="bottom",fill="x")' in block
    assert 'command=guarded_save' in block
    assert 'command=self.destroy' in block


def test_all_register_pages_get_selection_detail_copy_refresh_and_output_controls():
    source = APP.read_text(encoding="utf-8")
    list_block = source[source.index("    def list_tab("):source.index("    def _selected_workspace_record(")]
    assert 'acts.append(("تحديث القائمة"' in list_block
    assert 'acts.extend([("عرض تفاصيل المحدد",self.show_selected_workspace_record)' in list_block
    assert '("نسخ بيانات المحدد",self.copy_selected_workspace_record)' in list_block
    assert 'tree.bind("<Double-1>",lambda e:self.show_selected_workspace_record())' in list_block
    table_block = source[source.index("    def table_page("):source.index("    def copy_selected_workspace_record(")]
    assert 'OarActionButton(frame,text=label' in table_block
    assert 'action_bar.bind("<Configure>",reflow_actions,add="+")' in table_block
    assert '"Excel"' in table_block and '"طباعة / PDF"' in table_block


def test_financial_register_deletion_actions_are_not_offered_for_unsupported_sources():
    source = APP.read_text(encoding="utf-8")
    assert 'acts=[("بيع اشتراك",self.add_subscription),("تسجيل جلسة",self.add_attendance)' in source
    assert 'acts=[("تسجيل تحصيل",self.add_collection),("إلغاء التحصيل المحدد بقيد عكسي",lambda:self.cancel_selected_financial_source("WAFFARHA_COLLECTION")),("عرض تفاصيل التحصيل المحدد",self.show_selected_workspace_record)]' in source
    assert 'acts=[("تحويل جديد",self.add_transfer),("إلغاء التحويل المحدد بقيد عكسي",lambda:self.cancel_selected_financial_source("TRANSFER")),("عرض تفاصيل التحويل المحدد",self.show_selected_workspace_record)]' in source
    assert 'acts=[("مردود جديد",self.add_refund),("إلغاء المردود المحدد بقيد عكسي",lambda:self.cancel_selected_financial_source("REFUND")),("عرض تفاصيل المردود المحدد",self.show_selected_workspace_record)]' in source
    assert 'supported={"REVENUE","EXPENSE"}' in source


def test_reports_screen_defaults_to_current_month_and_keeps_output_table_visible():
    source = APP.read_text(encoding="utf-8")
    block = source[source.index("    def reports_tab("):source.index("    def show_advanced_accounting_report(")]
    assert 'report_default_start=date.today().replace(day=1).strftime("%d-%m-%Y")' in block
    assert 'start=ttk.Entry(bar,width=15,justify="center",font=("Segoe UI",10));start.insert(0,report_default_start)' in block
    assert 'out=ttk.Treeview(report_wrap,columns=("serial","item","value"),show="headings",height=12,style="OarReport.Treeview")' in block
    assert 'table_card.pack(fill="both",expand=True' in block
    assert 'out.heading("serial",text="م",command=lambda:sort_report_column("serial"))' in block
    assert 'out.heading("item",text="البيان",command=lambda:sort_report_column("item"))' in block
    assert 'out.heading("value",text="القيمة",command=lambda:sort_report_column("value"))' in block


def test_arabic_legacy_admin_role_is_migrated_and_can_open_general_ledger():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "arabic-admin.sqlite"
        db.initialize(path)
        salt, digest = db.make_password("ArabicLegacyAdmin#2026")
        with db.get_connection(path) as conn:
            cur = conn.execute(
                "INSERT INTO users(username,full_name,salt,password_hash,role,role_code,is_active) VALUES(?,?,?,?,?,?,1)",
                ("arabic_admin", "مدير قديم", salt, digest, "admin", None),
            )
            user_id = cur.lastrowid
            security.initialize(conn)
            role_code = conn.execute("SELECT role_code FROM users WHERE user_id=?", (user_id,)).fetchone()[0]
            assert role_code == "ADMIN"
            assert security.allowed(conn, user_id, "journals", "view")
            assert security.allowed(conn, user_id, "journals", "export")


def test_arabic_role_aliases_do_not_grant_admin_to_non_admin_roles():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "arabic-finance.sqlite"
        db.initialize(path)
        salt, digest = db.make_password("ArabicFinanceUser#2026")
        with db.get_connection(path) as conn:
            cur = conn.execute(
                "INSERT INTO users(username,full_name,salt,password_hash,role,role_code,is_active) VALUES(?,?,?,?,?,?,1)",
                ("finance_ar", "مستخدم مالي", salt, digest, "viewer", "FINANCE"),
            )
            user_id = cur.lastrowid
            security.initialize(conn)
            role_code = conn.execute("SELECT role_code FROM users WHERE user_id=?", (user_id,)).fetchone()[0]
            assert role_code == "FINANCE"
            assert security.allowed(conn, user_id, "journals", "view")
            assert security.allowed(conn, user_id, "journals", "create")
            assert not security.allowed(conn, user_id, "users", "view")


def test_owner_management_is_directly_reachable_from_dashboard_action_map():
    source = APP.read_text(encoding="utf-8")
    assert '("أصحاب مراكب الكاياك والتسويات","reports","kayak_owners")' in source
    assert '"kayak_owners":self.show_kayak_owner_management' in source
    owner = source[source.index("    def show_kayak_owner_management("):source.index("    def show_kayak_owner_statement(")]
    for label in ("حفظ / إضافة الشركة أو المالك", "إضافة مركب", "احتساب / تحديث المسودة", "اعتماد وترحيل القيد", "سداد كلي / جزئي"):
        assert label in owner
