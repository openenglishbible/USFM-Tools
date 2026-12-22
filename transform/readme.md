# USFM-Tools: transform

Makes PDF, ePub, HTML and other formats from USFM.

The formats, the reports and the tests are described in the main [readme](../readme.md). This is about running and changing the *transform* tool.

It is mostly used for the Open English Bible, and may need some changes for other translations.

## Installing

    git clone https://github.com/openenglishbible/USFM-Tools.git

[uv](https://docs.astral.sh/uv/) has to be installed. It gets Python and the libraries that are needed the first time that a tool is run.

Some formats need other programs:

* *typst*, *print* and *largeprint* need [Typst](https://typst.app)
* *sword* needs `osis2mod`, from SWORD
* *epub* needs nothing, but is checked with [EPUBCheck](https://www.w3.org/publishing/epubcheck/) if that is installed
* *verify* needs `pdftotext`, from Poppler, for PDFs, and `mod2imp`, from SWORD, for SWORD modules

On a Mac all of them come from `brew install typst sword epubcheck poppler`.

## Running

    usfm-tools transform --target=epub --usfmDir=/path/to/usfm --builtDir=/path/to/built --name=MyTranslation --config=/path/to/my.config
    usfm-tools verify --usfmDir=/path/to/usfm --builtDir=/path/to/built --name=MyTranslation

The config file only needs the settings that are different from those in `default.config`, which describes them all.

## Adding a format

1. Add `support/<target>Renderer.py`, with a class `Renderer` based on `AbstractRenderer`. `--target=<target>` then works.
2. Give it a method for each marker, such as `render_p` for `\p`, `render_nd_s` for `\nd` and `render_nd_e` for `\nd*`. `mdRenderer.py` is a short example. Any marker without a method is treated as the nearest one that has one: see `support/fallbacks.py`.
3. Add a reader for it to `verify.py`, in `FORMATS`, and add it to `TARGETS` in `tests/test_formats.py`. The tests fail until it is there.

Formats that are no longer used are in `support/archived`.
