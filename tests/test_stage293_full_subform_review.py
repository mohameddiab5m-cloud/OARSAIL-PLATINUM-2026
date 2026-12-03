from pathlib import Path
import ast
import sys

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "src" / "app.py"
APP = APP_PATH.read_text(encoding="utf-8")
TREE = ast.parse(APP)


def _method(name):
    for node in TREE.body:
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, ast.FunctionDef) and child.name == name:
                    return child
    raise AssertionError(f"method not found: {name}")


def _source(node):
    lines = APP.splitlines()
    return "\n".join(lines[node.lineno - 1:node.end_lineno])


def test_all_main_menu_tiles_have_a_live_direct_or_workspace_route():
    home = _method("home_tab")
    groups = next(
        node.value for node in home.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "groups" for t in node.targets)
    )
    menu_kinds = set()
    for node in ast.walk(groups):
        if isinstance(node, ast.Tuple) and len(node.elts) == 3:
            if all(isinstance(x, ast.Constant) and isinstance(x.value, str) for x in node.elts):
                menu_kinds.add(node.elts[2].value)
    assert menu_kinds, "main menu route inventory must not be empty"
    src = _source(home)
    assert 'command=(action_map[kind] if kind in action_map else' in src
    assert 'self.open_workspace_page(t,k)' in src
    for route in ("general_ledger", "kayak_owners", "boards_report", "party_new", "party_transaction", "party_statement"):
        assert route in menu_kinds
        assert f'"{route}"' in src


def test_every_list_workspace_kind_has_a_refresh_details_or_specific_action_bar():
    block = _source(_method("list_tab"))
    for kind in (
        "reservations", "permits", "suppliers", "platform_services", "accounts", "activities",
        "categories", "plans", "customers", "kayak_customers", "rowing_trainees", "captains",
        "equipment", "attendance", "rowing_sessions", "boats", "revenues", "subscriptions",
        "expenses", "collections", "captains_pay", "transfers", "refunds", "assets", "journal",
    ):
        assert f'kind=="{kind}"' in block or f'kind in ("{kind}"' in block or f'"{kind}"' in block
    assert 'acts.append(("تحديث القائمة"' in block
    assert '"عرض تفاصيل المحدد"' in block
    assert '"نسخ بيانات المحدد"' in block
    assert 'tree.bind("<Double-1>"' in block


def test_all_child_windows_use_the_resizable_shared_shell_and_escape_close():
    assert "tk.Toplevel(" not in APP
    shell = APP[APP.index("class OarStandardToplevel("):APP.index("class FormDialog(")]
    for token in (
        "self.resizable(True, True)", 'self.overrideredirect(False)',
        'self.wm_attributes("-toolwindow", False)', 'self.bind("<F11>"',
        'self.bind("<Escape>"', 'self.bind("<Control-w>"',
        'self.tk.call("wm", "transient", self._w, "")',
    ):
        assert token in shell


def test_custom_child_forms_have_at_least_one_real_action_button():
    offenders = []
    for node in ast.walk(TREE):
        if not isinstance(node, ast.FunctionDef):
            continue
        calls = [x for x in ast.walk(node) if isinstance(x, ast.Call)]
        has_window = any(isinstance(x.func, ast.Name) and x.func.id == "OarStandardToplevel" for x in calls)
        if not has_window:
            continue
        has_action = any(
            (isinstance(x.func, ast.Name) and x.func.id in {"OarActionButton", "Button"})
            or (isinstance(x.func, ast.Attribute) and x.func.attr == "Button")
            for x in calls
        )
        if not has_action:
            offenders.append(node.name)
    assert offenders == []


def test_standard_form_has_fixed_save_cancel_footer_and_scroll_on_focused_fields():
    block = APP[APP.index("class FormDialog("):APP.index("class AcademyWindow(")]
    for token in (
        'footer.pack(side="bottom",fill="x")',
        'text="حفظ"', 'text="إلغاء"', 'text="العودة للقائمة الرئيسية"',
        'target.bind("<MouseWheel>",scroll_form,add="+")',
        'target.bind("<Button-4>",scroll_form,add="+")',
        'target.bind("<Button-5>",scroll_form,add="+")',
        'field_width=18 if is_date else (22 if is_numeric else 34)',
    ):
        assert token in block


def test_general_ledger_and_account_statement_are_opened_by_the_main_menu():
    home = _source(_method("home_tab"))
    assert '"general_ledger":self.show_general_ledger' in home
    assert '"party_statement":self.show_party_account_statement' in home
    ledger = _source(_method("show_general_ledger"))
    assert 'self.authorize("journals", "view")' in ledger
    assert 'OarStandardToplevel(self)' in ledger
    assert 'تصدير Excel' in ledger and 'طباعة / PDF' in ledger


def test_high_use_forms_expose_save_and_cancel_or_close_controls():
    checks = {
        "open_direct_activity_registration": ("حفظ", "طباعة", "إغلاق"),
        "add_captain_payment": ("حفظ صرف الكباتن", "إلغاء"),
        "show_unified_journal_detail": ("تصدير Excel", "طباعة / PDF", "إغلاق"),
        "show_customer_activity_history": ("تصدير Excel", "طباعة / PDF", "إغلاق"),
        "audit_center": ("تصدير Excel", "طباعة / PDF", "إغلاق"),
        "show_rowing_monthly_report": ("تصدير Excel", "طباعة / PDF", "إغلاق"),
        "system_monitor": ("تصدير Excel", "طباعة / PDF", "إغلاق"),
        "manage_revenue_items": ("إغلاق",),
        "open_whatsapp_center": ("إغلاق",),
    }
    for name, labels in checks.items():
        body = _source(_method(name))
        for label in labels:
            assert label in body, (name, label)


def test_party_forms_and_assets_share_standard_form_dialog():
    for name in ("manage_party_account", "record_party_transaction_ui", "add_asset", "manage_suppliers"):
        body = _source(_method(name))
        assert "self.dialog(" in body or "FormDialog(" in body, name


def test_every_custom_window_has_an_explicit_exit_or_cancel_action():
    exit_labels = {
        "إغلاق", "إغلاق الآلة الحاسبة", "إلغاء", "خروج",
        "إنهاء وضع التصميم", "معاينة / وضع التشغيل",
    }
    missing = []
    for node in ast.walk(TREE):
        if not isinstance(node, ast.FunctionDef):
            continue
        calls = [x for x in ast.walk(node) if isinstance(x, ast.Call)]
        if not any(isinstance(x.func, ast.Name) and x.func.id == "OarStandardToplevel" for x in calls):
            continue
        labels = set()
        for call in calls:
            f = call.func
            if (isinstance(f, ast.Name) and f.id in {"OarActionButton", "Button"}) or (isinstance(f, ast.Attribute) and f.attr == "Button"):
                for kw in call.keywords:
                    if kw.arg == "text" and isinstance(kw.value, ast.Constant):
                        labels.add(str(kw.value.value))
        if not labels.intersection(exit_labels):
            missing.append(node.name)
    assert missing == []
