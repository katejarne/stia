"""Values available in every template."""

from pathlib import Path

from .views import BLUR_DEFAULTS

STYLE = Path(__file__).parent / "static" / "explorer" / "style.css"


def explorer(request):
    return {
        # Changes whenever style.css changes, so browsers never use a stale cached copy
        # (the development server sends no cache headers, and browsers guess).
        "static_version": int(STYLE.stat().st_mtime),
        "blur_defaults": BLUR_DEFAULTS,
    }
