"""
Tests for yasss.util (pinning current behavior)
"""

import base64

from markupsafe import Markup
from pygments.lexers.python import PythonLexer

from tests.support import TempDirTestCase
from yasss import util


class TestCode(TempDirTestCase):
    """code"""

    def test_lexer_name(self) -> None:
        """A lexer name highlights, with default formatter options."""
        result = util.code("x = 1", "python")
        self.assertIsInstance(result, Markup)
        self.assertIn('<div class="highlight">', result)
        self.assertIn('<span class="n">x</span>', result)

    def test_lexer_instance_and_options(self) -> None:
        """A lexer instance and formatter options are used."""
        result = util.code("x = 1", PythonLexer(), {"cssclass": "src"})
        self.assertIn('<div class="src">', result)


class TestInlineImg(TempDirTestCase):
    """inline_img"""

    def test_requires_exactly_one_source(self) -> None:
        """Neither or both of data/file name: None."""
        self.assertIsNone(util.inline_img("png"))
        self.assertIsNone(util.inline_img("png", b"AAAA", "f.png"))

    def test_data(self) -> None:
        """Base64 data, no attributes."""
        self.assertEqual(
            util.inline_img("gif", b"AAAA"),
            '<img src="data:image/gif;base64,AAAA" />',
        )

    def test_file_and_attrs(self) -> None:
        """File contents are encoded; attributes are included."""
        fname = self.write("i.png", b"\x00\x01\x02")
        encoded = base64.b64encode(b"\x00\x01\x02").decode("ascii")
        self.assertEqual(
            util.inline_img("png", img_fname=fname, attrs={"alt": "A", "id": "i"}),
            f'<img src="data:image/png;base64,{encoded}" alt="A" id="i" />',
        )

    def test_escaping(self) -> None:
        """Type, data, and attribute values are escaped."""
        self.assertEqual(
            util.inline_img('x"', b"A<", attrs={"alt": 'a"b<c>&', "title": "<"}),
            '<img src="data:image/x&#34;;base64,A&lt;" '
            'alt="a&#34;b&lt;c&gt;&amp;" title="&lt;" />',
        )

    def test_invalid_attr_names(self) -> None:
        """Attribute names that could break out of the tag are rejected."""
        for name in ("", "a b", 'a"', "a'", "a>", "a/", "a=b", "a\x00", "a\x7f"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                util.inline_img("png", b"AAAA", attrs={name: "v"})

    def test_valid_attr_names(self) -> None:
        """Typical names (data-*, aria-*, colons) are fine."""
        result = util.inline_img(
            "png", b"AAAA", attrs={"data-x": "1", "aria-label": "2", "xml:lang": "3"}
        )
        self.assertEqual(
            result,
            '<img src="data:image/png;base64,AAAA" '
            'data-x="1" aria-label="2" xml:lang="3" />',
        )


class TestLinks(TempDirTestCase):
    """link and email"""

    def test_link_defaults(self) -> None:
        """New window, URL as text, empty title."""
        self.assertEqual(
            util.link("https://x.org"),
            '<a href="https://x.org" target="_blank" title="">https://x.org</a>',
        )

    def test_link_options(self) -> None:
        """Text, title, same window."""
        self.assertEqual(
            util.link("u", "T", new_window=False, title="t"),
            '<a href="u" title="t">T</a>',
        )

    def test_link_escaping(self) -> None:
        """URL, title, and text are escaped; Markup text is not."""
        self.assertEqual(
            util.link('x"><script>', "<b>", title='"t"'),
            '<a href="x&#34;&gt;&lt;script&gt;" target="_blank" title="&#34;t&#34;">'
            "&lt;b&gt;</a>",
        )
        self.assertEqual(
            util.link("u&v"),
            '<a href="u&amp;v" target="_blank" title="">u&amp;v</a>',
        )
        self.assertEqual(
            util.link("u", Markup("<b>B</b>"), new_window=False),
            '<a href="u" title=""><b>B</b></a>',
        )

    def test_email_escaping(self) -> None:
        """Address and text are escaped."""
        self.assertEqual(
            util.email('a"@b.c'),
            '<a href="mailto:a&#34;@b.c" target="_blank" title="">a&#34;@b.c</a>',
        )

    def test_email(self) -> None:
        """mailto link, address or custom text."""
        self.assertEqual(
            util.email("a@b.c"),
            '<a href="mailto:a@b.c" target="_blank" title="">a@b.c</a>',
        )
        self.assertEqual(
            util.email("a@b.c", "Me", title="t"),
            '<a href="mailto:a@b.c" target="_blank" title="t">Me</a>',
        )


class TestLists(TempDirTestCase):
    """lst, ulist, olist"""

    def test_lists(self) -> None:
        """Ordered and unordered."""
        self.assertEqual(util.lst(["a", "b"], True), "<ol><li>a</li><li>b</li></ol>")
        self.assertEqual(util.ulist("a"), "<ul><li>a</li></ul>")
        self.assertEqual(util.olist(), "<ol></ol>")

    def test_escaping(self) -> None:
        """Plain items are escaped; Markup items (e.g., nested) are not."""
        self.assertEqual(
            util.ulist("a < b & c", util.link("u", "L"), util.olist("<x>")),
            '<ul><li>a &lt; b &amp; c</li><li><a href="u" target="_blank" title="">'
            "L</a></li><li><ol><li>&lt;x&gt;</li></ol></li></ul>",
        )

    def test_fstring_loses_markup(self) -> None:
        """An f-string makes plain text (escaped); Markup.format keeps markup."""
        link = util.link("u", "L", new_window=False)
        self.assertEqual(
            util.ulist(f"see {link}"),
            "<ul><li>see &lt;a href=&#34;u&#34; title=&#34;&#34;&gt;L&lt;/a&gt;</li></ul>",
        )
        self.assertEqual(
            util.ulist(Markup("see {}").format(link)),
            '<ul><li>see <a href="u" title="">L</a></li></ul>',
        )
