# USFM Tools

## About

This is a respository of useful tools for working with USFM.

The tools are written in Python 3.

So far there is:

* *check* - a linter to check for common errors in USFM coding
* *tranform* - a system to render USFM to a number of other formats such as PDF, markdown and docx.
* *variant* - a lightweight micro-tool to maintain multiple variants of a text within a single USFM film
* *verify* - checks that files made by *transform* have exactly the same words and verses as the USFM

These can be accessed through the `usfm-tool` command.

The tools are under the MIT licence.

Documentation is currently, um, somwhat limited... (sorry)

## Tests

    uv run python -m unittest discover -s check
    uv run python -m unittest discover -s tests

The second builds a small made-up text in every format and verifies each one. The Typst test needs `typst` to be installed, and is skipped if it is not.

## Status

* **2022-07-06** - Created 'usfm-tool' command as entry point for tools
* **2017-11-20** - Added variant tool and check tool
* **2017-11-08** - First pass updating to python3, some things are temporarily broken.