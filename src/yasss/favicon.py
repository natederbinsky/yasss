"""
Favicon support: from a single SVG, produce a set of generated
files (icons for browsers/mobile, a web manifest) along with the
markup to reference them from a page head.

Rasterizing requires the optional `favicon` dependencies
(i.e., `pip install nate-yasss[favicon]`).

Typical use (site or template):

    fav = favicon.favicons_from_file(path.join(site_dir, "img/logo.svg"),
                                     name="My Site", directory="img")
    data["favicon"] = fav
    gen.build(..., site_data=data, generated=fav.files)

and then, in a Jinja page head: `{{ data.favicon.head }}`
"""

import base64
import json
import re
import struct
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from posixpath import join as urljoin
from typing import NamedTuple, NotRequired, TypedDict, Unpack
from xml.etree import ElementTree

from markupsafe import Markup, escape

from yasss.gen import Producer


class FaviconFile(StrEnum):
    """The kinds of file generated for a favicon set.

    As a StrEnum, plain strings (e.g., in Jinja) work as keys:
    `data.favicon.paths["apple-touch-icon"]`
    """

    ICO = "ico"
    """favicon.ico (16/32/48px), for legacy browsers and non-HTML requests"""

    SVG = "svg"
    """the source SVG, for modern browsers"""

    APPLE_TOUCH = "apple-touch-icon"
    """180px PNG with opaque background, for iOS home screens"""

    PNG_192 = "png-192"
    """192px PNG, referenced by the manifest (Android)"""

    PNG_512 = "png-512"
    """512px PNG, referenced by the manifest (Android, splash screens)"""

    MASKABLE_512 = "maskable-512"
    """512px PNG with safe-zone padding/background, for Android adaptive icons"""

    MANIFEST = "manifest"
    """the web app manifest (JSON)"""


class ThemeColors(NamedTuple):
    """Browser UI colors for light and dark color schemes.

    Any (light, dark) tuple is accepted wherever this is.
    """

    light: str
    dark: str


_FILE_NAMES: Mapping[FaviconFile, str] = {
    FaviconFile.ICO: "favicon.ico",
    FaviconFile.SVG: "icon.svg",
    FaviconFile.APPLE_TOUCH: "apple-touch-icon.png",
    FaviconFile.PNG_192: "icon-192.png",
    FaviconFile.PNG_512: "icon-512.png",
    FaviconFile.MASKABLE_512: "icon-maskable-512.png",
    FaviconFile.MANIFEST: "manifest.webmanifest",
}

_ICO_SIZES: tuple[int, ...] = (16, 32, 48)


@dataclass(frozen=True)
class Favicons:
    """A favicon set: files to generate and how to reference them.

    - files: pass to `gen.build(generated=...)` (merge with others as needed)
    - paths: FaviconFile (or its str value) -> path of the file, relative to
      the destination
    - head: markup for a page head, with URLs relative to `url_prefix`
    - head_for(prefix): the same markup, with a different URL prefix
    - url(kind, prefix): the URL to one file
    """

    files: Mapping[str, Producer]
    paths: Mapping[str, str]
    url_prefix: str = ""
    theme_color: str | ThemeColors | None = None

    def url(self, kind: FaviconFile | str, prefix: str | None = None) -> str:
        """URL to a file in the set, given a prefix (default: url_prefix).

        The prefix is prepended as-is, so include any trailing slash
        (e.g., "/", "../", "https://example.com/").
        """
        return (self.url_prefix if prefix is None else prefix) + self.paths[
            FaviconFile(kind)
        ]

    def head_for(self, prefix: str) -> Markup:
        """Head markup, with each URL prepended by the supplied prefix."""

        def u(kind: FaviconFile) -> Markup:
            return escape(self.url(kind, prefix))

        lines = [
            f'<link rel="icon" href="{u(FaviconFile.ICO)}" sizes="32x32">',
            f'<link rel="icon" href="{u(FaviconFile.SVG)}" type="image/svg+xml">',
            f'<link rel="apple-touch-icon" href="{u(FaviconFile.APPLE_TOUCH)}">',
            f'<link rel="manifest" href="{u(FaviconFile.MANIFEST)}">',
        ]
        if isinstance(self.theme_color, ThemeColors):
            for scheme, color in self.theme_color._asdict().items():
                lines.append(
                    f'<meta name="theme-color" content="{escape(color)}" '
                    f'media="(prefers-color-scheme: {scheme})">'
                )
        elif self.theme_color is not None:
            lines.append(
                f'<meta name="theme-color" content="{escape(self.theme_color)}">'
            )

        return Markup("\n".join(lines))

    @property
    def head(self) -> Markup:
        """Head markup, with URLs relative to url_prefix."""
        return self.head_for(self.url_prefix)

    def __html__(self) -> Markup:
        """Allows `{{ data.favicon }}` in Jinja as a shorthand for head."""
        return self.head


_ROOT_TAG = re.compile(r"<svg\b[^>]*>")
_SIZE_ATTR = re.compile(r"""\s(?:width|height)\s*=\s*(?:"[^"]*"|'[^']*')""")
_PIXELS = re.compile(r"\s*([0-9]*\.?[0-9]+)\s*(?:px)?\s*")


def _raster_source(svg: str) -> str:
    """Validates the SVG, returning a version normalized for rasterizing.

    Rendering scales the source by its viewBox, so the root's
    width/height are removed (their units, e.g., "4in", are
    not reliably supported by the renderer). Without a viewBox,
    one is made from pixel width/height; otherwise ValueError.
    """

    try:
        root = ElementTree.fromstring(svg)
    except ElementTree.ParseError as e:
        raise ValueError(f"Favicon source is not valid XML: {e}") from e

    if root.tag.rsplit("}", 1)[-1] != "svg":
        raise ValueError(f"Favicon source root element is not <svg>: {root.tag}")

    view_box = root.get("viewBox")
    if view_box is None:
        dims = [_PIXELS.fullmatch(root.get(a, "")) for a in ("width", "height")]
        if dims[0] is None or dims[1] is None:
            raise ValueError(
                "Favicon source needs a viewBox (or width/height in pixels)"
            )
        view_box = f"0 0 {dims[0][1]} {dims[1][1]}"

    match = _ROOT_TAG.search(svg)
    assert match is not None  # parsed above, so the root tag exists
    tag = _SIZE_ATTR.sub("", match[0])
    if root.get("viewBox") is None:
        tag = f'<svg viewBox="{view_box}"' + tag[len("<svg") :]

    return svg[: match.start()] + tag + svg[match.end() :]


def _render_png(
    svg: str, size: int, padding: float = 0.0, background: str | None = None
) -> bytes:
    """Renders the SVG to a square PNG.

    The source is centered (preserving aspect ratio) within
    the square, inset by padding (fraction of size, per side),
    over an optional background color.
    """

    try:
        # pylint: disable=import-outside-toplevel
        from resvg_py import svg_to_bytes
    except ImportError as e:
        raise ImportError(
            "Rendering favicons requires resvg-py: pip install nate-yasss[favicon]"
        ) from e

    # the source is embedded as an image below, which renders as blank
    # (rather than failing) if it can't be rendered; so check directly
    try:
        svg_to_bytes(svg_string=svg, width=16, height=16)
    except ValueError as e:
        raise ValueError(f"Favicon source could not be rendered: {e}") from e

    inset = size * padding
    inner = size - 2 * inset
    data_uri = "data:image/svg+xml;base64," + base64.b64encode(
        svg.encode("utf-8")
    ).decode("ascii")

    bg = (
        ""
        if background is None
        else f'<rect width="{size}" height="{size}" fill="{escape(background)}"/>'
    )
    wrapper = (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
        f"{bg}"
        f'<image x="{inset}" y="{inset}" width="{inner}" height="{inner}" '
        f'preserveAspectRatio="xMidYMid meet" href="{data_uri}"/>'
        f"</svg>"
    )

    return svg_to_bytes(svg_string=wrapper, width=size, height=size)


def _ico(pngs: Mapping[int, bytes]) -> bytes:
    """Packs PNG images (by size) into an ICO container."""

    header = struct.pack("<HHH", 0, 1, len(pngs))
    entries = b""
    images = b""
    offset = len(header) + 16 * len(pngs)

    for size, png in pngs.items():
        dim = 0 if size >= 256 else size  # 0 means 256
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        images += png
        offset += len(png)

    return header + entries + images


# pylint: disable=too-many-arguments, too-many-locals
def favicons(
    svg: str,
    *,
    name: str,
    short_name: str | None = None,
    directory: str = "",
    url_prefix: str = "",
    theme_color: str | tuple[str, str] | None = None,
    background_color: str = "#ffffff",
    apple_touch_padding: float = 0.0,
    maskable_padding: float = 0.1,
) -> Favicons:
    """Creates a favicon set from SVG source text.

    - svg: the SVG markup (validated now; rendered at build time); needs a
      viewBox, or width/height in pixels (icon.svg is this text, as-is)
    - name/short_name: for the web manifest
    - directory: where (relative to the destination) to put the files
    - url_prefix: prepended to URLs in head markup (default "" = relative to
      the page, which suits pages at the site root; use "/" for root-relative,
      or head_for(...) for pages in subdirectories)
    - theme_color: browser UI color (manifest + meta tag), optional; either a
      single color, or a (light, dark) pair (e.g., ThemeColors) for separate
      meta tags per color scheme (the manifest, which supports only one,
      gets light)
    - background_color: opaque background for apple-touch/maskable icons,
      as well as the manifest
    - apple_touch_padding/maskable_padding: fraction of the icon size to
      inset the source on each side (the default maskable padding keeps a
      roughly circular logo within Android's safe zone)
    """

    raster = _raster_source(svg)

    theme: str | ThemeColors | None
    if isinstance(theme_color, tuple):
        if len(theme_color) != 2:
            raise ValueError(f"Theme colors must be (light, dark): {theme_color}")
        theme = ThemeColors(*theme_color)
    else:
        theme = theme_color

    for p in (apple_touch_padding, maskable_padding):
        if not 0.0 <= p < 0.5:
            raise ValueError(f"Favicon padding must be in [0, 0.5): {p}")

    paths: dict[str, str] = {
        k: (urljoin(directory, v) if directory else v) for k, v in _FILE_NAMES.items()
    }

    def manifest() -> str:
        doc: dict[str, object] = {
            "name": name,
            "short_name": short_name if short_name is not None else name,
            # relative to the manifest, which shares the directory
            "icons": [
                {
                    "src": _FILE_NAMES[FaviconFile.PNG_192],
                    "type": "image/png",
                    "sizes": "192x192",
                },
                {
                    "src": _FILE_NAMES[FaviconFile.PNG_512],
                    "type": "image/png",
                    "sizes": "512x512",
                },
                {
                    "src": _FILE_NAMES[FaviconFile.MASKABLE_512],
                    "type": "image/png",
                    "sizes": "512x512",
                    "purpose": "maskable",
                },
            ],
            "background_color": background_color,
        }
        if theme is not None:
            doc["theme_color"] = (
                theme.light if isinstance(theme, ThemeColors) else theme
            )
        return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"

    producers: dict[FaviconFile, Producer] = {
        FaviconFile.ICO: lambda: _ico({s: _render_png(raster, s) for s in _ICO_SIZES}),
        FaviconFile.SVG: lambda: svg,
        FaviconFile.APPLE_TOUCH: lambda: _render_png(
            raster, 180, apple_touch_padding, background_color
        ),
        FaviconFile.PNG_192: lambda: _render_png(raster, 192),
        FaviconFile.PNG_512: lambda: _render_png(raster, 512),
        FaviconFile.MASKABLE_512: lambda: _render_png(
            raster, 512, maskable_padding, background_color
        ),
        FaviconFile.MANIFEST: manifest,
    }

    return Favicons(
        files={paths[k]: v for k, v in producers.items()},
        paths=paths,
        url_prefix=url_prefix,
        theme_color=theme,
    )


class FaviconOptions(TypedDict):
    """Keyword arguments to `favicons` (for `favicons_from_file`)."""

    name: str
    short_name: NotRequired[str | None]
    directory: NotRequired[str]
    url_prefix: NotRequired[str]
    theme_color: NotRequired[str | tuple[str, str] | None]
    background_color: NotRequired[str]
    apple_touch_padding: NotRequired[float]
    maskable_padding: NotRequired[float]


def favicons_from_file(fname: str, **kwargs: Unpack[FaviconOptions]) -> Favicons:
    """Creates a favicon set from an SVG file (read now, as UTF-8).

    Keyword arguments are as for `favicons`.
    """

    with open(fname, "r", encoding="utf-8") as f:
        svg = f.read()

    return favicons(svg, **kwargs)
