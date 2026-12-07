from pathlib import Path
APP = Path(__file__).resolve().parents[1] / 'src' / 'app.py'


def test_home_has_two_direct_registration_buttons():
    source = APP.read_text(encoding='utf-8')
    assert '("تسجيل كاياك مباشر","kayak_revenue","direct_kayak")' in source
    assert '("تسجيل تجديف مباشر","subscriptions","direct_rowing")' in source


def test_direct_registration_filters_customers_by_activity_segment():
    source = APP.read_text(encoding='utf-8')
    assert 'segment="ROWING" if is_rowing else "KAYAK"' in source
    assert 'cs.segment_code=?' in source
    block=source.split('def open_direct_activity_registration',1)[1].split('def daily_operations_page',1)[0]
    assert 'kayak_name_defaults=["عملاء كاياك نقدي","عملاء كاياك وفرها"] if is_kayak else []' in block
    assert 'عملاء كاياك تريبس' not in block
    assert 'remaining_customer_names=(set(recent_customer_names)|set(customer_map))-set(kayak_name_defaults)' in block
    assert 'name_suggestions=(kayak_name_defaults+sorted(remaining_customer_names,key=str.casefold))' in block
    assert 'name_box.configure(state="normal", values=name_suggestions)' in block
    assert 'self.attach_prefix_search(name_box, name_suggestions)' in block


def test_direct_registration_does_not_open_a_preselection_window():
    source = APP.read_text(encoding='utf-8')
    block=source.split('def open_direct_activity_registration',1)[1].split('def daily_operations_page',1)[0]
    assert 'self.reception_transaction_dialog(' not in block
    assert 'def open_rowing_subscription_from_direct():' in block
    assert 'text="بيع اشتراك شهري"' in block
