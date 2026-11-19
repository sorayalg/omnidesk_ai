"""Resolve Vite's content-hashed build assets for Django-rendered pages."""
import json

from django.conf import settings
from django.templatetags.static import static


def frontend_assets():
    # Read on each request so watch builds work without restarting Django.
    manifest = json.loads((settings.FRONTEND_BUILD_DIR / ".vite" / "manifest.json").read_text())
    entry = manifest["src/main.jsx"]
    prefix = "accounts/frontend/"
    return {
        "script": static(prefix + entry["file"]),
        "styles": [static(prefix + path) for path in entry.get("css", [])],
    }
