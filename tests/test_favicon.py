"""
Tests for yasss.favicon
"""

import json
import struct
import sys
from unittest import mock

from jinja2 import Environment
from markupsafe import Markup

from tests.support import TempDirTestCase, png_pixel, png_size
from yasss import favicon
from yasss.favicon import FaviconFile, ThemeColors

# 120x80 (not square): red rounded rect, white circle in the middle
SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 80">'
    '<rect width="120" height="80" fill="#ff0000"/>'
    '<circle cx="60" cy="40" r="20" fill="#ffffff"/>'
    "</svg>"
)

# in FaviconFile order
ALL_NAMES = dict(
    zip(
        FaviconFile,
        (
            "favicon.ico",
            "icon.svg",
            "apple-touch-icon.png",
            "icon-192.png",
            "icon-512.png",
            "icon-maskable-512.png",
            "manifest.webmanifest",
        ),
        strict=True,
    )
)

RED = (255, 0, 0, 255)
WHITE = (255, 255, 255, 255)
CLEAR = (0, 0, 0, 0)


def produce(fav: favicon.Favicons, kind: FaviconFile) -> bytes:
    """Runs the producer for one kind of file, as bytes."""
    content = fav.files[fav.paths[kind]]()
    return content.encode("utf-8") if isinstance(content, str) else content


def manifest(fav: favicon.Favicons) -> dict[str, object]:
    """The parsed manifest."""
    result: dict[str, object] = json.loads(produce(fav, FaviconFile.MANIFEST))
    return result


class TestPathsAndUrls(TempDirTestCase):
    """File layout, paths, and URLs."""

    def test_default_layout(self) -> None:
        """All files, at the destination root, keyed by path."""
        fav = favicon.favicons(SVG, name="X")
        self.assertEqual(dict(fav.paths), ALL_NAMES)
        self.assertEqual(set(fav.files), set(ALL_NAMES.values()))

    def test_directory(self) -> None:
        """A directory prefixes every path."""
        fav = favicon.favicons(SVG, name="X", directory="img/icons")
        self.assertEqual(fav.paths[FaviconFile.ICO], "img/icons/favicon.ico")
        self.assertEqual(set(fav.files), {f"img/icons/{n}" for n in ALL_NAMES.values()})

    def test_string_keys(self) -> None:
        """Plain strings work as keys (e.g., from Jinja)."""
        fav = favicon.favicons(SVG, name="X")
        self.assertEqual(fav.paths["apple-touch-icon"], "apple-touch-icon.png")
        self.assertEqual(fav.url("manifest"), "manifest.webmanifest")
        with self.assertRaises(ValueError):
            fav.url("nope")

    def test_url_prefixes(self) -> None:
        """url_prefix is the default; an explicit prefix overrides it."""
        fav = favicon.favicons(SVG, name="X", directory="img", url_prefix="/")
        self.assertEqual(fav.url(FaviconFile.SVG), "/img/icon.svg")
        self.assertEqual(fav.url(FaviconFile.SVG, "../"), "../img/icon.svg")
        self.assertEqual(fav.url(FaviconFile.SVG, ""), "img/icon.svg")


class TestHead(TempDirTestCase):
    """Head markup."""

    def test_default_head(self) -> None:
        """Relative links, no theme color, as Markup."""
        fav = favicon.favicons(SVG, name="X", directory="img")
        self.assertIsInstance(fav.head, Markup)
        self.assertEqual(
            fav.head.splitlines(),
            [
                '<link rel="icon" href="img/favicon.ico" sizes="32x32">',
                '<link rel="icon" href="img/icon.svg" type="image/svg+xml">',
                '<link rel="apple-touch-icon" href="img/apple-touch-icon.png">',
                '<link rel="manifest" href="img/manifest.webmanifest">',
            ],
        )

    def test_head_for_and_prefix(self) -> None:
        """head uses url_prefix; head_for uses the supplied prefix."""
        fav = favicon.favicons(SVG, name="X", url_prefix="/")
        self.assertIn('href="/favicon.ico"', fav.head)
        self.assertIn('href="../favicon.ico"', fav.head_for("../"))
        self.assertNotIn('href="/', fav.head_for("../"))

    def test_single_theme_color(self) -> None:
        """One color: one meta tag."""
        fav = favicon.favicons(SVG, name="X", theme_color="#abc")
        self.assertEqual(
            fav.head.splitlines()[-1], '<meta name="theme-color" content="#abc">'
        )

    def test_light_dark_theme_colors(self) -> None:
        """A pair (named or plain tuple): a meta tag per color scheme."""
        expected = [
            f'<meta name="theme-color" content="{c}" '
            f'media="(prefers-color-scheme: {scheme})">'
            for c, scheme in (("#fff", "light"), ("#000", "dark"))
        ]
        for theme in (("#fff", "#000"), ThemeColors(light="#fff", dark="#000")):
            with self.subTest(theme=theme):
                fav = favicon.favicons(SVG, name="X", theme_color=theme)
                self.assertEqual(fav.theme_color, ThemeColors("#fff", "#000"))
                self.assertEqual(fav.head.splitlines()[-2:], expected)

    def test_escaping(self) -> None:
        """Values are attribute-escaped."""
        fav = favicon.favicons(
            SVG, name="X", url_prefix='a"b/', theme_color='"><script>'
        )
        self.assertIn('href="a&#34;b/favicon.ico"', fav.head)
        self.assertIn('content="&#34;&gt;&lt;script&gt;"', fav.head)
        self.assertNotIn("<script>", fav.head)

    def test_jinja(self) -> None:
        """In Jinja (autoescaped): head is not escaped; object is head."""
        fav = favicon.favicons(SVG, name="X")
        env = Environment(autoescape=True)
        self.assertEqual(env.from_string("{{ f.head }}").render(f=fav), fav.head)
        self.assertEqual(env.from_string("{{ f }}").render(f=fav), fav.head)
        self.assertEqual(
            env.from_string('{{ f.paths["apple-touch-icon"] }}').render(f=fav),
            "apple-touch-icon.png",
        )


class TestValidation(TempDirTestCase):
    """Input validation (at call time, not build time)."""

    def test_svg_roots(self) -> None:
        """Namespaced or plain <svg> roots are accepted."""
        favicon.favicons('<svg viewBox="0 0 1 1"/>', name="X")
        favicon.favicons(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>', name="X"
        )

    def test_needs_coordinates(self) -> None:
        """Without a viewBox, width/height must be (unitless or px) pixels."""
        for root in ("<svg/>", '<svg width="1in" height="1in"/>', '<svg width="9"/>'):
            with (
                self.subTest(root=root),
                self.assertRaisesRegex(ValueError, "viewBox"),
            ):
                favicon.favicons(root, name="X")


class TestSizes(TempDirTestCase):
    """Root width/height (units, missing viewBox) when rasterizing."""

    RECT = '<rect width="10" height="10" fill="#ff0000"/></svg>'

    def center(self, svg: str) -> tuple[int, int, int, int]:
        """Center pixel of the rendered 192px icon."""
        fav = favicon.favicons(svg, name="X")
        return png_pixel(produce(fav, FaviconFile.PNG_192), 96, 96)

    def test_units_with_viewbox(self) -> None:
        """Sizes in units (e.g., inches) render (and icon.svg is unchanged)."""
        svg = (
            '<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" '
            'width="4in" height=\'4in\' viewBox="0 0 10 10">' + self.RECT
        )
        self.assertEqual(self.center(svg), RED)
        fav = favicon.favicons(svg, name="X")
        self.assertEqual(produce(fav, FaviconFile.SVG), svg.encode())

    def test_pixels_without_viewbox(self) -> None:
        """Pixel sizes (unitless or px) stand in for a viewBox."""
        for size in ('width="10" height="10"', 'width="10px" height=" 10.0 px "'):
            with self.subTest(size=size):
                svg = f'<svg xmlns="http://www.w3.org/2000/svg" {size}>' + self.RECT
                self.assertEqual(self.center(svg), RED)

    def test_only_root_size_removed(self) -> None:
        """Other width-like attributes (and elements) are left alone."""
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="4in" '
            'stroke-width="3" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'
        )
        self.assertEqual(
            favicon._raster_source(svg),  # pylint: disable=protected-access
            '<svg xmlns="http://www.w3.org/2000/svg" stroke-width="3" '
            'viewBox="0 0 10 10"><rect width="10" height="10"/></svg>',
        )

    def test_unrenderable_raises(self) -> None:
        """A source the renderer rejects raises, rather than rendering blank."""
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="4in" height="4in"/>'
        with self.assertRaisesRegex(ValueError, "could not be rendered"):
            favicon._render_png(svg, 16)  # pylint: disable=protected-access

    def test_bad_svg(self) -> None:
        """Invalid XML, or a root other than <svg>, is rejected."""
        with self.assertRaisesRegex(ValueError, "not valid XML"):
            favicon.favicons("not xml", name="X")
        with self.assertRaisesRegex(ValueError, "not <svg>"):
            favicon.favicons("<html/>", name="X")

    def test_padding_bounds(self) -> None:
        """Padding must be in [0, 0.5)."""
        for bad in (-0.1, 0.5):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "padding"):
                    favicon.favicons(SVG, name="X", apple_touch_padding=bad)
                with self.assertRaisesRegex(ValueError, "padding"):
                    favicon.favicons(SVG, name="X", maskable_padding=bad)

    def test_theme_pair_length(self) -> None:
        """A theme color tuple must be a pair."""
        bad: tuple[str, str] = ("#fff",)  # type: ignore[assignment]
        with self.assertRaisesRegex(ValueError, "light, dark"):
            favicon.favicons(SVG, name="X", theme_color=bad)


class TestFromFile(TempDirTestCase):
    """favicons_from_file"""

    def test_reads_file(self) -> None:
        """The file's text is used, with options passed through."""
        fname = self.write("logo.svg", SVG)
        fav = favicon.favicons_from_file(fname, name="X", directory="img")
        self.assertEqual(fav.paths[FaviconFile.SVG], "img/icon.svg")
        self.assertEqual(produce(fav, FaviconFile.SVG), SVG.encode("utf-8"))

    def test_missing_file(self) -> None:
        """A missing file fails right away."""
        with self.assertRaises(FileNotFoundError):
            favicon.favicons_from_file(self.p("nope.svg"), name="X")


class TestManifest(TempDirTestCase):
    """The web manifest."""

    def test_defaults(self) -> None:
        """short_name defaults to name; no theme color; icons relative."""
        doc = manifest(favicon.favicons(SVG, name="Mÿ Site", directory="img"))
        self.assertEqual(
            doc,
            {
                "name": "Mÿ Site",
                "short_name": "Mÿ Site",
                "icons": [
                    {"src": "icon-192.png", "type": "image/png", "sizes": "192x192"},
                    {"src": "icon-512.png", "type": "image/png", "sizes": "512x512"},
                    {
                        "src": "icon-maskable-512.png",
                        "type": "image/png",
                        "sizes": "512x512",
                        "purpose": "maskable",
                    },
                ],
                "background_color": "#ffffff",
            },
        )

    def test_options(self) -> None:
        """short_name, background, and theme color (pair: light)."""
        for theme, expected in (("#abc", "#abc"), (("#fff", "#000"), "#fff")):
            with self.subTest(theme=theme):
                doc = manifest(
                    favicon.favicons(
                        SVG,
                        name="Long",
                        short_name="S",
                        background_color="#123456",
                        theme_color=theme,
                    )
                )
                self.assertEqual(doc["short_name"], "S")
                self.assertEqual(doc["background_color"], "#123456")
                self.assertEqual(doc["theme_color"], expected)

    def test_non_ascii_kept(self) -> None:
        """Non-ASCII is written as UTF-8, not escaped."""
        raw = produce(favicon.favicons(SVG, name="ÿ"), FaviconFile.MANIFEST)
        self.assertIn("ÿ".encode(), raw)


class TestRendering(TempDirTestCase):
    """Rasterized icons (sizes, placement, backgrounds)."""

    fav = favicon.favicons(
        SVG, name="X", background_color="#0000ff", apple_touch_padding=0.25
    )

    def test_sizes(self) -> None:
        """Each PNG is square at its size."""
        for kind, size in (
            (FaviconFile.APPLE_TOUCH, 180),
            (FaviconFile.PNG_192, 192),
            (FaviconFile.PNG_512, 512),
            (FaviconFile.MASKABLE_512, 512),
        ):
            with self.subTest(kind=kind):
                self.assertEqual(png_size(produce(self.fav, kind)), (size, size))

    def test_plain_is_centered_and_transparent(self) -> None:
        """Non-square source: centered, aspect kept, transparent around."""
        png = produce(self.fav, FaviconFile.PNG_192)
        # 120x80 fit to 192: 192x128, so 32px transparent bands top/bottom
        self.assertEqual(png_pixel(png, 96, 10), CLEAR)
        self.assertEqual(png_pixel(png, 5, 40), RED)
        self.assertEqual(png_pixel(png, 96, 96), WHITE)

    def test_padded_with_background(self) -> None:
        """Apple touch: background fills, source inset by padding."""
        png = produce(self.fav, FaviconFile.APPLE_TOUCH)
        blue = (0, 0, 255, 255)
        # padding 0.25 of 180 = 45px inset on all sides
        self.assertEqual(png_pixel(png, 0, 0), blue)
        self.assertEqual(png_pixel(png, 40, 90), blue)
        self.assertEqual(png_pixel(png, 50, 90), RED)
        self.assertEqual(png_pixel(png, 90, 90), WHITE)

    def test_maskable_default_padding(self) -> None:
        """Maskable: default 10% inset over the background."""
        png = produce(self.fav, FaviconFile.MASKABLE_512)
        self.assertEqual(png_pixel(png, 40, 256), (0, 0, 255, 255))
        self.assertEqual(png_pixel(png, 60, 256), RED)

    def test_ico(self) -> None:
        """ICO: 16/32/48 PNG entries, offsets/lengths consistent."""
        data = produce(self.fav, FaviconFile.ICO)
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, kind, count), (0, 1, 3))
        for i, size in enumerate((16, 32, 48)):
            w, h, _, _, planes, bpp, length, offset = struct.unpack(
                "<BBBBHHII", data[6 + 16 * i : 22 + 16 * i]
            )
            self.assertEqual((w, h, planes, bpp), (size, size, 1, 32))
            self.assertEqual(png_size(data[offset : offset + length]), (size, size))

    def test_ico_256(self) -> None:
        """ICO stores 256px (or larger) as 0 in the size fields."""
        data = favicon._ico({256: b"png"})  # pylint: disable=protected-access
        self.assertEqual(data[6:8], b"\x00\x00")
        self.assertEqual(data[-3:], b"png")

    def test_svg_unchanged(self) -> None:
        """The SVG file is the source text, as-is."""
        self.assertEqual(produce(self.fav, FaviconFile.SVG), SVG.encode("utf-8"))

    def test_missing_renderer(self) -> None:
        """Without resvg-py, rendering explains how to install it."""
        with (
            mock.patch.dict(sys.modules, {"resvg_py": None}),
            self.assertRaisesRegex(ImportError, r"nate-yasss\[favicon\]"),
        ):
            produce(self.fav, FaviconFile.PNG_192)
