"""
Tests for yasss.gen
"""

import io
from collections.abc import Iterator
from contextlib import redirect_stderr
from os import listdir, makedirs, path, walk
from typing import Any

from tests.support import TempDirTestCase
from yasss import gen


class TestEprint(TempDirTestCase):
    """eprint"""

    def test_writes_to_stderr(self) -> None:
        """Message goes to stderr, with a newline."""
        buf = io.StringIO()
        with redirect_stderr(buf):
            gen.eprint("oops")
        self.assertEqual(buf.getvalue(), "oops\n")


class TestClean(TempDirTestCase):
    """clean"""

    def test_removes_directory(self) -> None:
        """A directory is removed recursively."""
        self.write("d/sub/f.txt", "x")
        gen.clean(self.p("d"))
        self.assertFalse(path.exists(self.p("d")))

    def test_missing_is_noop(self) -> None:
        """A missing path is ignored."""
        gen.clean(self.p("nope"))
        self.assertFalse(path.exists(self.p("nope")))

    def test_file_is_left(self) -> None:
        """A file (not a directory) is left alone."""
        self.write("f.txt", "x")
        gen.clean(self.p("f.txt"))
        self.assertTrue(path.exists(self.p("f.txt")))


class BuildTestCase(TempDirTestCase):
    """Base: a template dir, site dir, and destination within a temp dir."""

    def setUp(self) -> None:
        super().setUp()
        self.templ = self.p("templ")
        self.site = self.p("site")
        self.dest = self.p("out")
        makedirs(self.templ)
        makedirs(self.site)

    def build(self, **kwargs: Any) -> bool:
        """Builds with the fixture directories."""
        return gen.build("templ", self.templ, self.site, self.dest, **kwargs)

    def out(self) -> list[str]:
        """Sorted relative paths of all files in the destination."""
        result = []
        for root, _dirs, files in walk(self.dest):
            for f in files:
                result.append(path.relpath(path.join(root, f), self.dest))
        return sorted(result)


class TestBuildBasics(BuildTestCase):
    """Destination handling and defaults."""

    def test_empty_build(self) -> None:
        """With no inputs, the destination is created empty."""
        self.assertIs(self.build(), True)
        self.assertEqual(listdir(self.dest), [])

    def test_destination_cleaned(self) -> None:
        """Stale files in the destination are removed."""
        self.write("out/stale.txt", "x")
        self.build()
        self.assertEqual(self.out(), [])


class TestBuildPages(BuildTestCase):
    """Rendering pages."""

    def setUp(self) -> None:
        super().setUp()
        self.write(
            "templ/page.jinja",
            "[{{ _tdata.t }}|{{ data.s }}|{{ g }}|{% block c %}{% endblock %}]",
        )
        self.write(
            "site/index.html",
            '{% extends "templ/page.jinja" %}{% block c %}{{ data.html }}{% endblock %}',
        )
        self.write("site/sub/page.html", "{{ template_fname(self) }}")
        self.write("site/raw.txt", "{{ data.html }}")

    def test_data_globals_and_autoescape(self) -> None:
        """Template data, site data, and globals reach pages; html is escaped."""
        self.build(
            pages=["index.html"],
            templ_data={"t": "T"},
            site_data={"s": "S", "html": "<b>"},
            env_globals={"g": "G"},
        )
        self.assertEqual(self.read("out/index.html"), "[T|S|G|&lt;b&gt;]")

    def test_non_html_not_escaped(self) -> None:
        """Autoescaping applies only to html files."""
        self.build(pages=["raw.txt"], site_data={"html": "<b>"})
        self.assertEqual(self.read("out/raw.txt"), "<b>")

    def test_nested_page_and_template_fname(self) -> None:
        """Pages in subdirectories render; template_fname gives the file name."""
        self.build(pages=["sub/page.html"])
        self.assertEqual(self.read("out/sub/page.html"), "page.html")

    def test_pages_as_generator(self) -> None:
        """Iterables (consumed once) are fine for pages."""

        def pages() -> Iterator[str]:
            yield "sub/page.html"

        self.build(pages=pages())
        self.assertEqual(self.out(), ["sub/page.html"])


class TestBuildResources(BuildTestCase):
    """Copying resources."""

    def setUp(self) -> None:
        super().setUp()
        self.write("templ/css/t.css", "t")
        self.write("templ/lib/a.js", "a")
        self.write("templ/lib/skip.js", "s")
        self.write("site/img/s.png", b"\x00\x01")
        self.write("site/files/a.txt", "a")
        self.write("site/files/deep/b.txt", "b")
        self.write("site/files/skip.txt", "s")

    def test_files_and_walks(self) -> None:
        """Single files and filtered directory walks, template and site."""

        def no_skip(_rel: str, fname: str) -> bool:
            return not fname.startswith("skip")

        self.build(
            templ_resources=["css/t.css", ("lib", no_skip)],
            site_resources=["img/s.png", ("files", no_skip)],
        )
        self.assertEqual(
            self.out(),
            [
                "css/t.css",
                "files/a.txt",
                "files/deep/b.txt",
                "img/s.png",
                "lib/a.js",
            ],
        )
        self.assertEqual(self.read_bytes("out/img/s.png"), b"\x00\x01")

    def test_walk_filter_gets_relative_path(self) -> None:
        """The walk predicate receives the path relative to the source dir."""
        seen: list[tuple[str, str]] = []

        def record(rel: str, fname: str) -> bool:
            seen.append((rel, fname))
            return False

        self.build(site_resources=[("files", record)])
        self.assertEqual(
            sorted(seen),
            [("files", "a.txt"), ("files", "skip.txt"), ("files/deep", "b.txt")],
        )
        self.assertEqual(self.out(), [])


class TestBuildGenerated(BuildTestCase):
    """Generated files."""

    def test_str_bytes_and_nested(self) -> None:
        """str is written as UTF-8, bytes as-is, nested dirs created."""
        self.build(
            generated={
                "a.txt": lambda: "héllo\r\n",
                "deep/er/b.bin": lambda: b"\xff\x00",
                "latin.txt": lambda: "é".encode("latin-1"),
            }
        )
        self.assertEqual(self.read_bytes("out/a.txt"), "héllo\r\n".encode())
        self.assertEqual(self.read_bytes("out/deep/er/b.bin"), b"\xff\x00")
        self.assertEqual(self.read_bytes("out/latin.txt"), b"\xe9")

    def test_shares_directory_with_resource(self) -> None:
        """A generated file may share a directory with resources."""
        self.write("site/img/s.png", "x")
        self.build(site_resources=["img/s.png"], generated={"img/g.txt": lambda: ""})
        self.assertEqual(self.out(), ["img/g.txt", "img/s.png"])

    def test_collides_with_page(self) -> None:
        """A generated file may not overwrite a page."""
        self.write("site/p.html", "page")
        with self.assertRaisesRegex(FileExistsError, "p.html"):
            self.build(pages=["p.html"], generated={"p.html": lambda: "x"})
        self.assertEqual(self.read("out/p.html"), "page")

    def test_collides_with_resource(self) -> None:
        """A generated file may not overwrite a resource."""
        self.write("site/r.txt", "res")
        with self.assertRaisesRegex(FileExistsError, "r.txt"):
            self.build(site_resources=["r.txt"], generated={"r.txt": lambda: "x"})
        self.assertEqual(self.read("out/r.txt"), "res")

    def test_bad_return_type(self) -> None:
        """A producer must return str or bytes."""
        bad: Any = lambda: 42
        with self.assertRaisesRegex(TypeError, "x.txt"):
            self.build(generated={"x.txt": bad})


class TestBuildDestinationCheck(BuildTestCase):
    """Output paths must stay within the destination."""

    def setUp(self) -> None:
        super().setUp()
        self.build(generated={"prior.txt": lambda: "prior"})
        self.write("site/p.html", "")
        self.write("site/r.txt", "")
        self.write("shared/s.css", "")

    def assert_rejected(self, **kwargs: Any) -> None:
        """Build raises ValueError, leaving the prior build alone."""
        with self.assertRaisesRegex(ValueError, "within the destination"):
            self.build(**kwargs)
        self.assertEqual(self.out(), ["prior.txt"])

    def test_generated_escapes(self) -> None:
        """Absolute, parent, sibling-prefix, and the destination itself."""
        for rel in (self.p("evil.txt"), "../evil.txt", "../out2/x", ".", ""):
            with self.subTest(rel=rel):
                self.assert_rejected(generated={rel: lambda: "x"})
        self.assertFalse(path.exists(self.p("evil.txt")))
        self.assertFalse(path.exists(self.p("out2")))

    def test_page_escape(self) -> None:
        """Pages are checked."""
        self.assert_rejected(pages=["../site/p.html"])

    def test_resource_escapes(self) -> None:
        """Template and site resource files are checked."""
        self.assert_rejected(site_resources=["../r.txt"])
        self.assert_rejected(templ_resources=["../site/r.txt"])

    def test_walk_escape(self) -> None:
        """Walked resources are checked as they are copied."""
        # (walk-relative paths become "../shared/...")
        with self.assertRaisesRegex(ValueError, "../shared/s.css"):
            self.build(site_resources=[("../shared", lambda _r, _f: True)])

    def test_normalized_inside_ok(self) -> None:
        """A path that normalizes to within the destination is fine."""
        self.build(generated={"a/../ok.txt": lambda: "ok"})
        self.assertEqual(self.out(), ["ok.txt"])
