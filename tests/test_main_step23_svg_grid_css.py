from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_step23_dashboard_svg_strip_explicit_css_grid():
    globals_css = (REPO_ROOT / "frontend" / "src" / "app" / "globals.css").read_text(encoding="utf-8")
    panel_tsx = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"
    ).read_text(encoding="utf-8")

    assert 'data-bot-section="dashboard-svg-strip"' in panel_tsx
    assert '[data-trading-bot="true"] [data-bot-section="dashboard-svg-strip"]' in globals_css
    assert "grid-template-columns: repeat(2, minmax(0, 1fr)) !important;" in globals_css
    assert "grid-template-columns: repeat(4, minmax(0, 1fr)) !important;" in globals_css
    assert "@media (min-width: 1024px)" in globals_css
