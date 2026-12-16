# Yet Another Static Site System (yasss)

The idea of this software is to support client-side websites via a minimal wrapper-structure around a Python-based templating engine ([Jinja](https://jinja.palletsprojects.com)). 

There is support for multiple sites via common templates as well as extensibility for developing new templates. A goal is to require minimal knowledge beyond standard web technologies (HTML, CSS, JS) and some small amount of Jinja, as well as to support a spectrum of coding style in the space of [(Python/JS) scripted, hand-coded (HTML)].

## Some Terms

- **Template**. A packaging of Jinja template/macro files, static resources (e.g., CSS, JS), and Python code/data to support a particular type of site.
   - **Resource**. A file to copy when instantiating a template (e.g., locally hosted js/css files).
   - **Generated file**. A file whose contents are produced by a Python function at build time (e.g., icons, a JSON manifest).
   - **Data**. Arbitrary Python variables used to populate pages (via the Jinja templating engine).
   - **Global**. a variable, typically a function, supplied to the Jinja engine that becomes available to all Jinja files (template & site).
- **Site**. A customized instantiation of a template, including pages (that typically will extend a template's Jinja file), site-specific resources (e.g., images, downloads), Python code, and site-specific data.
   - **Build**. Integrate site & template code in order to output a set of pages & resources rendered via Jinja.

## Starting a Site
Let's assume a good template already exists...

1. Create a folder that will contain your site-specific pages and resources (think of this as the state of your site)...
   - Create at least one page in this folder based upon Jinja files available for your desired template.
      - The extends path should take the form: `TEMPLATE_NAME/FILE.JINJA`
   - Structure resources within this folder.
2. Create a Python file that calls the appropriate template function to build your site; each template will require various inputs, but typically...
   - **site_dir**: the path to the folder you created in step #1.
   - **destination**: the path to the folder in which to build your site (**note: this folder will be deleted prior to each build**).
   - **pages**: the list of pages (i.e., file names relative to the site folder) to render using Jinja.
   - **resources**: the list of files (relative to the site folder) to be copied to the destination.
      - Can also take the form of a tuple `(dir, predicate)`, where the first is a path (relative to the site folder) to a directory, and the second is a function that indicates whether or not to copy each recursively contained file via its relative path and file name.
   - **data**: site-specific data to make available to site pages.
   - **globals**: site-specific globals to make available to site pages.
   - **generated**: a mapping from file paths (relative to the destination) to functions that take no arguments and return the file's contents (`str`, written as UTF-8, or `bytes`, written as-is).
      - A generated path that collides with a rendered page or copied resource is an error.

### Favicons
The `favicon` import produces a full set of favicon files from a single SVG (requires `pip install nate-yasss[favicon]`):

```python
from yasss import favicon

fav = favicon.favicons_from_file(path.join(site_dir, "img/logo.svg"), name="My Site", directory="img")
data["favicon"] = fav
# ...then supply fav.files as (or merged into) generated files for the build
```

Then in a page head: `{{ data.favicon.head }}` (or just `{{ data.favicon }}`).

- `favicons(svg_text, ...)` is the same, given SVG markup instead of a file.
- The SVG needs a `viewBox` (or `width`/`height` in pixels); its own `width`/`height` (e.g., `4in`) are ignored when rendering icons.
- Files generated (within `directory`): `favicon.ico` (16/32/48px), `icon.svg`, `apple-touch-icon.png` (180px), `icon-192.png`, `icon-512.png`, `icon-maskable-512.png`, `manifest.webmanifest`.
- `fav.paths` maps each `favicon.FaviconFile` (or its string value, e.g., `"apple-touch-icon"`) to its path; `fav.url(kind)` gives its URL.
- URLs in `head` are relative to the page by default (suiting pages at the site root); supply `url_prefix="/"` for root-relative URLs, or use `fav.head_for("../")` in pages within subdirectories.
- `theme_color` is a single color, or a `(light, dark)` pair (e.g., `favicon.ThemeColors(light="#c8102e", dark="#1a1a1a")`) for separate meta tags per color scheme (the manifest, which supports only one, gets the light color).
- Options include `short_name`, `theme_color`, `background_color` (for opaque icons and the manifest), and `apple_touch_padding`/`maskable_padding`.

### Typical Workflow
Once you have a site structure, your typical process is to...

1. Make edits to your Python file and/or the contents of your site folder.
   - Note: the `util` import has some common functions for producing markup in Python (that is typically then passed as data for inclusion in pages).
2. Run your Python file to re-build your site given the changes.
3. Open rendered pages in the destination using your web browser.

## Making a Template
1. Create a template folder to house resources and Jinja files.
2. (Optional, but useful.) Create a Python file with template-specific utility methods, including any customization of the site build process.
   - The `gen` import provides a general `build` function that template-specific builds can call.
   - To support generated files (e.g., favicons) supplied by both template and site, merge them into the single `generated` mapping (e.g., `{**templ_generated, **site_generated}`, in which the latter takes precedence).

Jinja has great documentation for [template designers](https://jinja.palletsprojects.com/en/3.0.x/templates/).

## Development
1. `pip install -r dev-requirements.txt` (ideally in a virtual environment)
2. `bash checks.sh` runs type checking/linting/formatting checks on `src` and `tests`, followed by the unit tests (`tests`, via `unittest`), which must cover 100% of lines and branches in `src` (via `coverage`).
   - To run the tests alone: `python -m unittest discover -s tests -t .`
