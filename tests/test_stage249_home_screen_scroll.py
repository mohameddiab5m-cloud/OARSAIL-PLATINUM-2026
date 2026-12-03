from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"


def test_home_screen_uses_scrollable_viewport_for_short_displays():
    source = APP.read_text(encoding="utf-8")
    home = source[source.index("    def home_tab("):source.index("    def daily_operations_page(")]
    assert 'canvas=tk.Canvas(viewport,bg="#EAF5FC"' in home
    assert 'canvas.configure(yscrollcommand=scrollbar.set)' in home
    assert 'canvas.configure(scrollregion=canvas.bbox("all"))' in home
    assert 'canvas.itemconfigure(content_window,width=event.width)' in home
    assert 'canvas.bind("<MouseWheel>",wheel_scroll)' in home


def test_home_groups_and_twelve_operation_buttons_are_preserved():
    source = APP.read_text(encoding="utf-8")
    start = source.index('("الحجوزات والعمليات"')
    end = source.index(']),', start)
    group = source[start:end]
    assert sum(1 for line in group.splitlines() if line.lstrip().startswith('("') and 'الحجوزات والعمليات' not in line) == 12
    assert '("كشف ريتات وأجور الكباتن – كاياك وتجديف","wages","captain_rates")' in group
