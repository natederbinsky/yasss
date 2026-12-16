"""
Tests that the examples build
"""

import importlib.util
import json
from os import path

from tests.support import TempDirTestCase, png_size

_EXAMPLES = path.join(path.dirname(path.dirname(path.abspath(__file__))), "examples")


class TestFaviconExample(TempDirTestCase):
    """examples/favicon"""

    def test_builds(self) -> None:
        """All pages and generated files, with working head markup."""
        spec = importlib.util.spec_from_file_location(
            "favicon_example", path.join(_EXAMPLES, "favicon", "build.py")
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        module.main(self.p("out"))

        index = self.read("out/index.html")
        self.assertIn('<link rel="icon" href="img/icon.svg"', index)
        self.assertIn('content="#1a1a1a" media="(prefers-color-scheme: dark)"', index)
        self.assertIn('href="../img/favicon.ico"', self.read("out/sub/page.html"))
        self.assertEqual(
            json.loads(self.read("out/img/manifest.webmanifest"))["short_name"],
            "Demo",
        )
        self.assertEqual(
            png_size(self.read_bytes("out/img/apple-touch-icon.png")), (180, 180)
        )
        self.assertEqual(self.read("out/robots.txt"), "User-agent: *\nAllow: /\n")
