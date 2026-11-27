"""
{% icon "lock" %} — inline a Lucide icon (https://lucide.dev, ISC licence).

The SVG files live in static/icons/ exactly as published by Lucide. Inlining
them (instead of <img>) lets an icon take the text colour via currentColor.
Each file is read once and cached for the life of the process.
"""

from functools import lru_cache

from django import template
from django.contrib.staticfiles import finders
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()


@lru_cache(maxsize=None)
def _load(name: str) -> str:
    """Read one icon file and strip the parts we don't want inlined (cached per name)."""
    path = finders.find(f"icons/{name}.svg")
    if not path:
        raise template.TemplateSyntaxError(f"Unknown icon: {name!r} (add it to static/icons/)")
    with open(path, encoding="utf-8") as fh:
        svg = fh.read()
    # Drop Lucide's licence comment and fixed size; size comes from CSS (.icon).
    svg = svg[svg.index("<svg"):]
    return svg.replace('width="24"', "").replace('height="24"', "")


@register.simple_tag
def icon(name: str, flip: bool = False):
    """Render the icon. flip=True mirrors it in right-to-left pages (for arrows)."""
    classes = "icon flip" if flip else "icon"
    attrs = format_html('<svg aria-hidden="true" focusable="false" class="{}"', classes)
    return mark_safe(_load(name).replace("<svg", attrs, 1))  # trusted: our own static files
