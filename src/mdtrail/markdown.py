"""Extract destinations and GitHub-style anchors without rendering a page."""

import re
import unicodedata
from bisect import bisect_left
from collections.abc import Callable
from html.parser import HTMLParser

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline, html_inline, image, link
from markdown_it.token import Token

from .model import Document, Link

Rule = Callable[[StateInline, bool], bool]


def _located(rule: Rule, kind: str) -> Rule:
    """Keep the opening delimiter's offset even for nested or multiline labels."""

    def wrapped(state: StateInline, silent: bool) -> bool:
        offset, first = state.pos, len(state.tokens)
        matched = rule(state, silent)
        if matched and not silent:
            # A rule can flush pending text before emitting its own token.
            for token in state.tokens[first:]:
                if token.type == kind:
                    token.meta["offset"] = offset
                    break
        return matched

    return wrapped


def make_parser() -> MarkdownIt:
    parser = MarkdownIt("commonmark").enable(["table", "strikethrough"])
    for name, rule, kind in (
        ("link", link, "link_open"),
        ("image", image, "image"),
        ("html_inline", html_inline, "html_inline"),
    ):
        parser.inline.ruler.at(name, _located(rule, kind))
    return parser


def _slug(children: list[Token]) -> str:
    text = "".join(
        child.content if child.type in {"text", "code_inline"} else " "
        for child in children
        if child.type in {"text", "code_inline", "softbreak", "hardbreak"}
    )
    return "".join(
        "-" if char == " " else char
        for char in text.strip().lower()
        if char in " -_" or unicodedata.category(char)[0] in "LMN"
    )


class _Anchors:
    """Track collisions, including literal suffixes like 'setup-1'."""

    def __init__(self) -> None:
        self.ids: set[str] = set()
        self._next: dict[str, int] = {}

    def heading(self, base: str) -> None:
        suffix = self._next.get(base, 0)
        candidate = base
        while candidate in self._next:
            suffix += 1
            candidate = f"{base}-{suffix}"
        self._next[base] = suffix
        self._next[candidate] = 0
        self.ids.add(candidate)


class _HTML(HTMLParser):
    def __init__(self, line: int, links: list[Link], anchors: _Anchors) -> None:
        super().__init__()
        self.line = line
        self.links = links
        self.anchors = anchors

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for key, value in attrs:
            if value is None:
                continue
            if key == "id" or (tag == "a" and key == "name"):
                self.anchors.ids.add(value)
            if (tag, key) in {("a", "href"), ("img", "src")}:
                self.links.append(Link(self.line + self.getpos()[0] - 1, value.strip()))


def parse(parser: MarkdownIt, text: str) -> Document:
    links: list[Link] = []
    anchors = _Anchors()
    blocks = parser.parse(text)
    for index, block in enumerate(blocks):
        line = block.map[0] + 1 if block.map else 1
        if block.type == "html_block":
            _HTML(line, links, anchors).feed(block.content)
        if block.type != "inline":
            continue
        children = block.children or []
        if index and blocks[index - 1].type == "heading_open":
            anchors.heading(_slug(children))
        breaks = [m.start() for m in re.finditer("\n", block.content)]
        for token in children:
            if "offset" not in token.meta:
                continue
            start = line + bisect_left(breaks, token.meta["offset"])
            if token.type == "html_inline":
                _HTML(start, links, anchors).feed(token.content)
            else:
                key = "src" if token.type == "image" else "href"
                links.append(Link(start, str(token.attrGet(key) or "")))
    return Document(tuple(links), frozenset(anchors.ids))
