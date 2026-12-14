"""Shared geometry for the coordinated notification and calendar columns."""
WIDTH = 800
HEIGHT = 580
PANE_WIDTH = 320
INSET = 16
TOP_GAP = 10
# SwayNC sizes its content before the panel padding and 1px frame.
NOTIFICATION_WIDTH = WIDTH - 348 - INSET - 2


def calendar_right_margin(monitor_width):
    return max(INSET, (monitor_width - WIDTH) // 2 + INSET)


def bar_anchor():
    """Which edge the top bar is on, so the dropdowns open from it (desktop/bar.py)."""
    try:
        from pathlib import Path
        import sys
        folder = str(Path(__file__).resolve().parents[1] / 'desktop')
        if folder not in sys.path:
            sys.path.insert(0, folder)
        import bar
        return bar.anchor()
    except Exception:
        return dict(edge='top', vertical='top', horizontal='right', offset=58)
