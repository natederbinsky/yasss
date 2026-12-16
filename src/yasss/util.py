"""
Utility functions for a template
"""

import base64
from collections.abc import Iterable, Mapping
from typing import Any

from markupsafe import Markup
from pygments import highlight
from pygments.formatters.html import HtmlFormatter
from pygments.lexers import get_lexer_by_name


def code(
    source: str, lexer: str | Any, format_opts: Mapping[str, Any] | None = None
) -> Markup:
    """Creates highlighted source code.

    Based upon a lexer name (or instance) and formatter options
    """

    if format_opts is None:
        format_opts = {}

    return Markup(
        highlight(
            source,
            get_lexer_by_name(lexer) if isinstance(lexer, str) else lexer,
            HtmlFormatter(**format_opts),
        )
    )


def inline_img(
    img_type: str,
    b64_data: bytes | None = None,
    img_fname: str | None = None,
    attrs: Mapping[str, str] | None = None,
) -> Markup | None:
    """Creates an image tag for inline representation.

    Requires its type (e.g., png, gif), either base64 data or file name,
    and optional attributes
    """

    if attrs is None:
        attrs = {}

    if (b64_data and img_fname) or (not b64_data and not img_fname):
        return None

    if not b64_data and img_fname:
        with open(img_fname, "rb") as img_f:
            b64_data = base64.b64encode(img_f.read())

    assert b64_data is not None

    attr_str: str = (
        "" if not attrs else (" ".join([f'{k}="{v}"' for k, v in attrs.items()]) + " ")
    )

    return Markup(
        f'<img src="data:image/{img_type};base64, {b64_data.decode("ascii")}" {attr_str}/>'
    )


def link(
    url: str, text: str | None = None, new_window: bool = True, title: str = ""
) -> Markup:
    """Creates an anchor tag targeted to a new window

    Provides for the ability to override the link text,
    title, and whether it's in a new window.
    """

    target_str: str = ' target="_blank"' if new_window else ""

    return Markup(
        f'<a href="{url}"{target_str} title="{title}">{text if text else url}</a>'
    )


def email(address: str, text: str | None = None, title: str = "") -> Markup:
    """Creates an e-mail anchor.

    Provides for the ability to override the link text and title
    """
    return link(f"mailto:{address}", text if text else address, title=title)


def lst(items: Iterable[str], ordered: bool) -> Markup:
    """Creates a list of items, ordered or not."""

    sep: str = "ol" if ordered else "ul"
    contents: str = "".join(f"<li>{el}</li>" for el in items)

    return Markup(f"<{sep}>{contents}</{sep}>")


def ulist(*items: str) -> Markup:
    """Creates an unordered list of items supplied as arguments."""
    return lst(items=items, ordered=False)


def olist(*items: str) -> Markup:
    """Creates an ordered list of items supplied as arguments."""
    return lst(items=items, ordered=True)
