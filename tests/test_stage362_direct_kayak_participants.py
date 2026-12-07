from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')


def test_direct_kayak_revenue_collects_real_participant_count():
    start = APP.index('    def open_direct_activity_registration(')
    end = APP.index('    def daily_operations_page(', start)
    form = APP[start:end]
    assert 'participants_var=tk.StringVar(value="1")' in form
    assert 'field(content,"عدد الأفراد",participants_var' in form
    assert 'elif is_kayak:' in form and 'participants=int(participants_var.get() or 0)' in form
    assert 'participants_var.set("1")' in form


def test_kayak_participant_count_is_validated_before_save():
    start = APP.index('    def open_direct_activity_registration(')
    end = APP.index('    def daily_operations_page(', start)
    form = APP[start:end]
    assert 'if participants < 1:' in form
    assert 'أدخل عدد الأفراد بصورة صحيحة.' in form
