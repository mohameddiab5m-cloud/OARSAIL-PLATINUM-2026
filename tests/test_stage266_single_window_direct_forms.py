from pathlib import Path
APP = Path(__file__).resolve().parents[1] / 'src' / 'app.py'


def test_direct_buttons_open_one_complete_form():
    source = APP.read_text(encoding='utf-8')
    assert '"direct_kayak":lambda:self.open_direct_activity_registration("KAYAKING")' in source
    assert '"direct_rowing":lambda:self.open_direct_activity_registration("ROWING")' in source
    block = source.split('def open_direct_activity_registration', 1)[1].split('def daily_operations_page', 1)[0]
    assert 'OarStandardToplevel(self)' in block
    assert 'win.resizable(True, True)' in block
    assert 'win.overrideredirect(False)' in block
    assert 'self.reception_transaction_dialog(' not in block
    # The approved Rowing screen exposes subscription sale as an explicit shortcut;
    # it is never opened as a pre-selection dialog when the user first opens revenue.
    assert 'def open_rowing_subscription_from_direct():' in block
    assert 'text="بيع اشتراك شهري"' in block


def test_form_has_inline_search_and_free_name_entry():
    source = APP.read_text(encoding='utf-8')
    block = source.split('def open_direct_activity_registration', 1)[1].split('def daily_operations_page', 1)[0]
    assert 'state=("normal" if editable else "readonly")' in block
    assert 'name_suggestions=' in block
    assert 'name_box.configure(state="normal", values=name_suggestions)' in block
    assert 'self.attach_prefix_search(name_box, name_suggestions)' in block
    assert '"customer_name":customer_name' in block
    assert '"customer_id":customer_id' in block


def test_rowing_uses_requested_operation_labels_and_no_people_field():
    source = APP.read_text(encoding='utf-8')
    block = source.split('def open_direct_activity_registration', 1)[1].split('def daily_operations_page', 1)[0]
    assert '["Session","Rowing Session"]' in block
    rowing_branch=block.split('if is_rowing:',1)[1].split('elif is_kayak:',1)[0]
    assert 'عدد الأفراد' not in rowing_branch
    assert 'عدد السيشنات' in rowing_branch


def test_kayak_form_has_participants_input_for_captain_rates_and_preserves_payment_channels():
    source = APP.read_text(encoding='utf-8')
    block = source.split('def open_direct_activity_registration', 1)[1].split('def daily_operations_page', 1)[0]
    assert '["Kayaking Ride","Yacht Drive"]' in block
    kayak_branch=block.split('elif is_kayak:',1)[1].split('else:',1)[0]
    assert 'عدد الأفراد' in kayak_branch
    for key in ('cash_amount','bank_amount','vodafone_amount','waffarha_amount'):
        assert key in block
    assert 'بنك كريدي أجريكول مصر – 11018180253912' in block


def test_single_form_posts_using_the_existing_reception_accounting_path():
    source = APP.read_text(encoding='utf-8')
    block = source.split('def open_direct_activity_registration', 1)[1].split('def daily_operations_page', 1)[0]
    assert 'db.add_reception_revenue({' in block
    assert 'self.refresh_current()' in block
    assert 'win.destroy()' not in block
    assert 'name_var.set("")' in block
    assert 'يمكنك تسجيل عملية أخرى من الشاشة نفسها' in block
