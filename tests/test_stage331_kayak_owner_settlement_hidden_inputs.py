from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]

def test_settlement_formula_inputs_and_action_buttons_use_separate_grid_rows():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    inputs = re.search(r'formula_inputs\.grid\(row=(\d+)', source)
    buttons = re.search(r'settlement_buttons=ttk\.Frame\(settlements_tab\); settlement_buttons\.grid\(row=(\d+)', source)
    assert inputs and buttons
    assert inputs.group(1) != buttons.group(1), "Action bar must not cover the formula input fields"

def test_settlement_tables_remain_below_action_bar():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    buttons = re.search(r'settlement_buttons=ttk\.Frame\(settlements_tab\); settlement_buttons\.grid\(row=(\d+)', source)
    table = re.search(r'settlements_tree_frame\.grid\(row=(\d+)', source)
    assert buttons and table
    assert int(table.group(1)) > int(buttons.group(1))
