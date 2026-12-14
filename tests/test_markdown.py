from textwrap import dedent

import pytest

from mdtrail.markdown import make_parser, parse
from mdtrail.model import Document, Link


def read(text: str) -> Document:
    return parse(make_parser(), dedent(text).strip())


def test_only_rendered_links_count() -> None:
    doc = read("""
        [book][manual] [manual][] ![manual] [undefined]

        [manual]: <guide v2.md> "Manual"
        [unused]: nowhere.md
    """)
    assert doc.links == (Link(1, "guide%20v2.md"),) * 3


def test_fenced_inline_indented_and_escaped_examples() -> None:
    doc = read(r"""
        ~~~md
        [demo](missing)
        ~~~

            [indented](gone)

        `[inline](dead)` \[escaped](bad)
        <!-- [hidden](here) <img src="gone"> -->

        [![logo](logo.svg)](index.md)
    """)
    assert doc.links == (Link(10, "index.md"), Link(10, "logo.svg"))


def test_multiline_offsets_and_table_rows() -> None:
    doc = read("""
        > intro
        > [two
        > lines](first)
        > ![alt](second) [three](third)

        | [header](h) |
        | --- |
        | [cell](c) |
    """)
    assert doc.links == (
        Link(2, "first"),
        Link(4, "second"),
        Link(4, "third"),
        Link(6, "h"),
        Link(8, "c"),
    )


def test_inline_and_block_html() -> None:
    doc = read("""
        See <a name="legacy" href="first&amp;last">here</a>.
        <img src="badge.svg" hidden>

        <div id="custom">
        <a href="target">Link</a>
        <!-- <img src="ignored"> -->
        </div>
    """)
    assert doc.anchors == {"legacy", "custom"}
    assert doc.links == (Link(1, "first&last"), Link(2, "badge.svg"), Link(5, "target"))


@pytest.mark.parametrize(
    ("text", "anchor"),
    [
        (
            "# This'll be a _Helpful_ Section About the Greek Letter Θ!",
            "thisll-be-a-helpful-section-about-the-greek-letter-θ",
        ),
        ("**Intro** to `my_fn()`\n===", "intro-to-my_fn"),
        ("### [Link](a)  & ~~More~~! ###", "link---more"),
        ("## Café 中文 🚀", "café-中文-"),
        ("## A <em>test</em>", "a-test"),
        ("Two\nLines\n---", "two-lines"),
    ],
)
def test_heading_text(text: str, anchor: str) -> None:
    assert read(text).anchors == {anchor}


def test_duplicate_suffixes_cannot_overwrite_an_existing_slug() -> None:
    doc = read("# A\n# A-1\n# A\n# A\n# A-1")
    assert doc.anchors == {"a", "a-1", "a-2", "a-3", "a-1-1"}


def test_no_state_leaks_between_documents() -> None:
    parser = make_parser()
    parse(parser, "# Title\n\n[ref]: bad.md")
    assert parse(parser, "# Title\n\n[ref]") == Document((), frozenset({"title"}))
