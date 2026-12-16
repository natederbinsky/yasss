"""
Utility functions for a template
"""

import base64
import re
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


_ATTR_NAME = re.compile(r"[^\s\"'>/=\x00-\x1f\x7f]+")
"""valid HTML attribute name (no whitespace, quotes, >, /, =, or controls)"""


def _attrs(attrs: Mapping[str, str]) -> Markup:
    """Attributes as markup (each preceded by a space), values escaped."""

    for name in attrs:
        if not _ATTR_NAME.fullmatch(name):
            raise ValueError(f"Invalid attribute name: {name!r}")

    return Markup("").join(
        Markup(' {}="{}"').format(Markup(name), value) for name, value in attrs.items()
    )


def inline_img(
    img_type: str,
    b64_data: bytes | None = None,
    img_fname: str | None = None,
    attrs: Mapping[str, str] | None = None,
) -> Markup | None:
    """Creates an image tag for inline representation.

    Requires its type (e.g., png, gif), either base64 data or file name,
    and optional attributes (values are escaped; invalid names raise ValueError)
    """

    if attrs is None:
        attrs = {}

    if (b64_data and img_fname) or (not b64_data and not img_fname):
        return None

    if not b64_data and img_fname:
        with open(img_fname, "rb") as img_f:
            b64_data = base64.b64encode(img_f.read())

    assert b64_data is not None

    return Markup('<img src="data:image/{};base64,{}"{} />').format(
        img_type, b64_data.decode("ascii"), _attrs(attrs)
    )


def link(
    url: str, text: str | None = None, new_window: bool = True, title: str = ""
) -> Markup:
    """Creates an anchor tag targeted to a new window

    Provides for the ability to override the link text,
    title, and whether it's in a new window.

    All values are escaped; to use markup as the text, supply
    it as Markup (e.g., the result of another util function).
    """

    target_str = Markup(' target="_blank"') if new_window else ""

    return Markup('<a href="{}"{} title="{}">{}</a>').format(
        url, target_str, title, text if text else url
    )


def email(address: str, text: str | None = None, title: str = "") -> Markup:
    """Creates an e-mail anchor.

    Provides for the ability to override the link text and title
    """
    return link(f"mailto:{address}", text if text else address, title=title)


def lst(items: Iterable[str], ordered: bool) -> Markup:
    """Creates a list of items, ordered or not.

    Items are escaped; to include markup in an item, supply
    it as Markup (e.g., the result of another util function,
    or Markup(...)/Markup.format for a combination).
    """

    sep = Markup("ol" if ordered else "ul")
    contents = Markup("").join(Markup("<li>{}</li>").format(el) for el in items)

    return Markup("<{}>{}</{}>").format(sep, contents, sep)


def ulist(*items: str) -> Markup:
    """Creates an unordered list of items supplied as arguments."""
    return lst(items=items, ordered=False)


def olist(*items: str) -> Markup:
    """Creates an ordered list of items supplied as arguments."""
    return lst(items=items, ordered=True)
