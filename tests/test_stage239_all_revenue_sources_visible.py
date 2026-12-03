from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")


def test_all_revenue_activities_have_source_tiles():
    expected = [
        '("الكاياك","KAYAKING"',
        '("التجديف","ROWING"',
        '("الأرجوميتر","ERGOMETER"',
        '("SUP","SUP"',
        '("اليوجا","YOGA"',
        '("اللانش","LANCH"',
        '("تأجير المراكب","BOAT_RENTAL"',
        '("إيجار الجيم","GYM_RENT"',
        '("إيرادات أخرى","OTHER"',
    ]
    start = APP.index("source_buttons = [")
    end = APP.index("source_grid =", start)
    block = APP[start:end]
    for item in expected:
        assert item in block


def test_revenue_tiles_are_sized_from_the_complete_list():
    assert 'source_row_count=(len(source_buttons)+1)//2' in APP


def test_each_revenue_source_uses_the_shared_save_handler():
    assert 'active_revenue_save["callback"] = save_revenue' in APP
    assert 'OarActionButton(actionbar,text="حفظ الإيراد",command=save_revenue' in APP


def test_kayak_designer_protection_does_not_change_other_revenue_forms():
    assert 'self._active_revenue_code = code' in APP
    assert 'protect_revenue_layout = (getattr(self, "current_workspace_kind", None) == "revenues")' in APP
    assert 'if cfg.get("hidden") and not protect_revenue_layout:' in APP
