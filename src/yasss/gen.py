"""
Functions for a template to generate a yasss site
"""

import sys
from collections.abc import Callable, Iterable, Mapping
from os import makedirs, path, walk
from shutil import copyfile, rmtree
from typing import Any, Literal

from jinja2 import Environment, FileSystemLoader, PrefixLoader, select_autoescape


def eprint(msg: str) -> None:
    """Utility function for error output (to sys.stderr, as of the call)."""
    print(msg, file=sys.stderr)


def clean(destination: str) -> None:
    """Removes a supplied directory recursively."""
    if path.exists(destination) and path.isdir(destination):
        rmtree(destination)


_SITE_PREFIX: str = "_site"
"""site prefix value"""


Producer = Callable[[], str | bytes]
"""A function that produces the full contents of a generated file.

A str result is written as UTF-8; bytes are written as-is (so
any other text encoding can be had via `text.encode(...)`).
"""


def _dest_path(destination: str, rel: str) -> str:
    """Joins a relative path to destination, ensuring the result is within it.

    Raises ValueError for paths that would land outside the destination
    (e.g., absolute paths, or those that escape via "..").
    """

    root = path.abspath(destination)
    full = path.abspath(path.join(root, rel))

    if full == root or path.commonpath([root, full]) != root:
        raise ValueError(f"Output path must be within the destination: {rel}")

    return full


def _write_generated(destination: str, generated: Mapping[str, Producer]) -> None:
    """Writes each generated file (path -> producer) within destination."""

    for fname, producer in generated.items():
        dpath = _dest_path(destination, fname)

        # destination started empty, so anything here came from a page/resource
        if path.exists(dpath):
            raise FileExistsError(
                f"Generated file collides with a page or resource: {fname}"
            )

        content = producer()
        if isinstance(content, str):
            content = content.encode("utf-8")
        elif not isinstance(content, bytes):
            raise TypeError(
                f"Generated file producer must return str or bytes: {fname}"
            )

        makedirs(path.dirname(dpath), exist_ok=True)
        with open(dpath, "wb") as f:
            f.write(content)


# pylint: disable=too-many-arguments, too-many-positional-arguments, too-many-locals
def build(
    templ_name: str,
    templ_dir: str,
    site_dir: str,
    destination: str,
    pages: Iterable[str] = (),
    templ_resources: Iterable[str | tuple[str, Callable[[str, str], bool]]] = (),
    site_resources: Iterable[str | tuple[str, Callable[[str, str], bool]]] = (),
    templ_data: Mapping[str, Any] | None = None,
    site_data: Mapping[str, Any] | None = None,
    env_globals: Mapping[str, Any] | None = None,
    generated: Mapping[str, Producer] | None = None,
) -> Literal[True]:
    """Generic function to build a site given a template.

    First, removes the destination folder and creates an
    empty folder in its place.

    Then integrates Jinja files from the template with site
    pages and renders them using template/site data into
    the destination.

    Next, copies template and site resources to the
    destination.

    Finally, writes generated files: each key of `generated`
    is a path (relative to the destination) and each value a
    function producing that file's contents (see `Producer`).
    A generated path that collides with a rendered page or
    copied resource raises FileExistsError.

    Every output path (page, resource, generated file) must be
    within the destination, else ValueError; those known up
    front are checked before the destination is removed.

    Return is always True; calling functions may preempt
    via custom parameter validation.
    """

    if templ_data is None:
        templ_data = {}

    if site_data is None:
        site_data = {}

    if env_globals is None:
        env_globals = {}

    if generated is None:
        generated = {}

    # materialize, as these are iterated more than once
    pages = list(pages)
    templ_resources = list(templ_resources)
    site_resources = list(site_resources)

    ###
    # Validate output paths (before removing anything)
    ###

    for rel in (
        *pages,
        *(r for r in (*templ_resources, *site_resources) if isinstance(r, str)),
        *generated,
    ):
        _dest_path(destination, rel)

    ###
    # Remove/create the destination folder
    ###

    clean(destination)
    makedirs(destination)

    ###
    # Render page templates
    ###

    env = Environment(
        extensions=["jinja2_highlight.HighlightExtension"],
        loader=PrefixLoader(
            {
                templ_name: FileSystemLoader(templ_dir),
                _SITE_PREFIX: FileSystemLoader(site_dir),
            }
        ),
        autoescape=select_autoescape(enabled_extensions=("htm", "html")),
    )
    env.globals.update(
        # pylint: disable=protected-access
        template_fname=lambda s: s._TemplateReference__context.name[
            s._TemplateReference__context.name.rfind("/") + 1 :
        ]
    )
    env.globals.update(**env_globals)

    for fname in pages:
        dpath = _dest_path(destination, fname)
        makedirs(path.dirname(dpath), exist_ok=True)

        env.get_template(f"{_SITE_PREFIX}/{fname}").stream(
            _tdata=templ_data, data=site_data
        ).dump(dpath)

    ###
    # Copy static resources
    ###

    def resource_copy(s_fname: str, d_fname: str) -> None:
        makedirs(path.dirname(d_fname), exist_ok=True)
        copyfile(s_fname, d_fname)

    def resource_walk(
        s_dir: str, prefix: str, filter_f: Callable[[str, str], bool]
    ) -> None:
        for root, _dirs, files in walk(s_dir):
            for fname in files:
                rel_path = root[len(prefix) + 1 :]
                if filter_f(rel_path, fname):
                    resource_copy(
                        path.join(root, fname), _dest(path.join(rel_path, fname))
                    )

    def _source_templ(s: str) -> str:
        return path.join(templ_dir, s)

    def _source_site(s: str) -> str:
        return path.join(site_dir, s)

    def _dest(s: str) -> str:
        return _dest_path(destination, s)

    ###

    for r in templ_resources:
        if isinstance(r, str):
            resource_copy(_source_templ(r), _dest(r))
        else:
            resource_walk(_source_templ(r[0]), templ_dir, r[1])

    for r in site_resources:
        if isinstance(r, str):
            resource_copy(_source_site(r), _dest(r))
        else:
            resource_walk(_source_site(r[0]), site_dir, r[1])

    ###
    # Write generated files
    ###

    _write_generated(destination, generated)

    return True
