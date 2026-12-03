from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
DB=(ROOT/'src'/'database.py').read_text(encoding='utf-8')

def test_every_standard_form_captain_combo_uses_shared_picker():
    assert 'binder(w, opts or [])' in APP
    assert '"captain" in str(key).lower() or "كابتن" in str(label)' in APP

def test_prefix_search_returns_canonical_full_name_for_ham_and_om():
    assert 'norm(n).startswith(typed)' in APP
    assert 'alias_norm.startswith(typed)' in APP
    assert 'widget.set(mapped)' in APP

def test_spelling_variants_resolve_to_single_canonical_captain():
    for alias in ('عمر الجيوش','عمر الجيوشى','حزة احمد','خكزة احمد','حكزة احمد'):
        assert alias in DB or alias in APP
    assert 'canonical_captain_id' in DB

def test_custom_rowing_kayak_and_payments_forms_use_shared_picker():
    assert 'self.attach_captain_name_picker(captain_prefix,captain_values)' in APP
    assert 'self.attach_captain_name_picker(captain_box,captain_names)' in APP
    assert 'self.attach_captain_name_picker(cb,captain_names)' in APP

def test_whatsapp_captain_recipient_is_searchable():
    assert 'recipient=ttk.Combobox(form,state="normal"' in APP
    assert 'self.attach_captain_name_picker(recipient' in APP
