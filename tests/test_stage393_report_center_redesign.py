from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_report_center_has_professional_hierarchy_and_table_columns():
    app=(ROOT/"src/app.py").read_text(encoding="utf-8")
    assert 'text="مركز التقارير"' in app
    assert 'text="اختيار التقرير"' in app
    assert 'text="جدول نتائج التقرير"' in app
    assert 'columns=("serial","item","value")' in app
    assert 'OarReport.Treeview' in app
    assert 'values=(len(out.get_children())+1,label,value)' in app

def test_report_center_keeps_export_and_print_actions():
    app=(ROOT/"src/app.py").read_text(encoding="utf-8")
    assert 'self.export_tb(date_from, date_to)' in app
    assert 'self.export_full_report_xlsx(date_from, date_to)' in app
    assert 'out.yview_moveto(0)' in app

def test_stage393_version_is_consistent():
    version=(ROOT/"VERSION.txt").read_text(encoding="utf-8").strip()
    app=(ROOT/"src/app.py").read_text(encoding="utf-8")
    installer=(ROOT/"installer/OarSailPro.iss").read_text(encoding="utf-8-sig")
    assert version=="71.9.181"
    assert f'return "{version}"' in app
    assert 'APP_STAGE = 406' in app
    assert f'#define MyAppVersion "{version}"' in installer
    assert f'AppVersion={version}' in installer


def test_report_table_supports_sorting_horizontal_scroll_and_live_count():
    app=(ROOT/"src/app.py").read_text(encoding="utf-8")
    assert 'command=lambda:sort_report_column("item")' in app
    assert 'command=lambda:sort_report_column("value")' in app
    assert 'orient="horizontal",command=out.xview' in app
    assert 'عدد البنود:' in app
    assert 'out.insert=tracked_tree_insert' in app
