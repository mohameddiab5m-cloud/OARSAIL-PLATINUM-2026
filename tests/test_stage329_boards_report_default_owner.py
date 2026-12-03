from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_boards_report_button_opens_report_filtered_to_boards():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert 'self.show_kayak_owner_statement("بوردز",date_from_text,date_to_text)' in source


def test_report_center_passes_selected_period_and_boards_filter():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert 'self.show_kayak_owner_statement("بوردز",date_from_text,date_to_text)' in source
