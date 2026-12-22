# USFM Tools

## About

This is a repository of useful tools for working with USFM.

The tools are written in Python 3.

So far there is:

* *check* - a linter to check for common errors in USFM coding
* *transform* - a system to render USFM to a number of other formats such as PDF, markdown and docx.
* *variant* - a lightweight micro-tool to maintain multiple variants of a text within a single USFM file
* *report* - reports to help with a translation: progress, comparisons and consistency
* *verify* - checks that files made by *transform* have exactly the same words and verses as the USFM

These can be accessed through the `usfm-tools` command, which needs [uv](https://docs.astral.sh/uv/). `usfm-tools TOOL --help` lists the options of each.

The tools are under the MIT licence.

What to install for some formats, and how to add another, is in [transform/readme.md](transform/readme.md).

## Variants

A `.usfm.db` file is USFM with alternatives in it, each with one or more tags:

    \v 1 “My [us:honor|cth:honour],” he said, “it's [neut,nrsv:theirs|masc:his].”

*variant* makes a `.usfm` file with those that have any of the tags given:

    usfm-tools variant -s /path/to/source -d /path/to/usfm -t us-nrsv-neut -b all
    usfm-tools variant -s /path/to/source -d /path/to/usfm -t cth-nrsv-neut -b /path/to/books-in-release --punctuation

* `--punctuation` swaps “ ” and ‘ ’. Apostrophes have to be `'` in the source, so that they are not swapped. They are made curly afterwards
* a single one that is not chosen, such as `[note:Check this]`, is left out
* there is a warning if there are two or more and none is chosen, as words would be missing

## Formats

`usfm-tools transform --target=` can be:

* *typst* - PDF for reading on screen
* *print* - PDF to be printed and bound as a book, with its cover in another file
* *largeprint* - the same in 18 point type, in several volumes if need be
* *epub*, *html* (a website), *singlehtml*, *docx*, *rtf*, *md*, *ascii*
* *accordance*, *csv*, *json* - verse by verse
* *osis* - OSIS XML
* *sword* - a module for SWORD programs, such as Xiphos and And Bible. Needs `osis2mod`, from `brew install sword`

Settings are described in `transform/default.config`.

A marker that a format does not support is treated as the nearest one that it does: see `transform/support/fallbacks.py`. If text would still be lost the build fails, unless there is `--lenient`.

## Reports

    usfm-tools report progress -s /path/to/source -b /path/to/books-in-release
    usfm-tools report compare --from=/path/to/usfm@2025.6 --to=/path/to/usfm
    usfm-tools report compare --from=/path/to/us/usfm --to=/path/to/cth/usfm --editions
    usfm-tools report changes --from=/path/to/usfm@2025.6 --to=/path/to/usfm --release=2026.12
    usfm-tools report consistency -s /path/to/source -b /path/to/books-in-release --ignore=/path/to/checked-words

They write markdown, to a file with `-o`.

* *progress* - verses done in each book, with the base text and status from its `\rem` lines, and any that contradict the text or the list of books in the release
* *compare* - what changed, verse by verse, and changes made more than once. `@2025.6` is how a directory was at that git tag
* *changes* - a draft of the release notes, for someone to finish
* *consistency* - words marked with `[us:|cth:]` in some places but not others, spelt two ways in one edition, or capitalised differently from usual. The `--ignore` file is for what has been checked and is right. Each line is a word, or a word and places, such as `altar: Luke 1:11, Genesis 3, Jude`

## Tests

    uv run python -m unittest discover -s check
    uv run python -m unittest discover -s tests

The second builds a small made-up text in every format and verifies each one. The PDF tests need `typst` to be installed, and the SWORD test needs `osis2mod`. Checking PDFs also needs `pdftotext`, from Poppler. They are skipped if those are missing.

## Status

* **2022-07-06** - Created 'usfm-tool' command as entry point for tools
* **2017-11-20** - Added variant tool and check tool
* **2017-11-08** - First pass updating to python3, some things are temporarily broken.