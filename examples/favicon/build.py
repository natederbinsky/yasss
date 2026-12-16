"""
Example: generated files + favicons from a single SVG.

python build.py [destination], then serve the output, e.g.:
python -m http.server -d _out/favicon
"""

import sys
from os import path

from yasss import favicon, gen


def main(dest: str = "_out/favicon") -> None:
    """Builds the example site."""

    this_dir = path.dirname(path.abspath(__file__))
    site_dir = path.join(this_dir, "site")

    fav = favicon.favicons_from_file(
        path.join(site_dir, "img/logo.svg"),
        name="Favicon Demo",
        short_name="Demo",
        directory="img",
        # or a single color, e.g., theme_color="#c8102e"
        theme_color=favicon.ThemeColors(light="#c8102e", dark="#1a1a1a"),
    )

    gen.build(
        templ_name="templ",
        templ_dir=path.join(this_dir, "templ"),
        site_dir=site_dir,
        destination=dest,
        pages=["index.html", "sub/page.html"],
        site_data={"favicon": fav},
        generated={
            **fav.files,
            # any other function-defined file
            "robots.txt": lambda: "User-agent: *\nAllow: /\n",
        },
    )


if __name__ == "__main__":
    main(*sys.argv[1:2])
