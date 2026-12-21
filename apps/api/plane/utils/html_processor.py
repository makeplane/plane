# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from io import StringIO
from html.parser import HTMLParser


# Separators written between the text of neighbouring elements, so `<p>one</p><p>two</p>`
# does not strip to "onetwo". When several boundaries meet, the strongest one wins: a new
# table row starts a line, a new cell only adds a space (even after a paragraph inside the
# previous cell), and any other block starts a line.
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "details", "div", "dl", "dt",
    "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr",
    "li", "main", "nav", "ol", "p", "pre", "section", "summary", "ul",
}  # fmt: skip
ROW_TAGS = {"table", "thead", "tbody", "tfoot", "tr"}
CELL_TAGS = {"td", "th"}

_BLOCK, _CELL, _ROW = 1, 2, 3
_SEPARATORS = {_BLOCK: "\n", _CELL: " ", _ROW: "\n"}


class MLStripper(HTMLParser):
    """
    Markup Language Stripper
    """

    def __init__(self):
        super().__init__()
        self.reset()
        self.strict = False
        self.convert_charrefs = True
        self.text = StringIO()
        self.has_text = False
        self.trailing_whitespace = ""
        self.pending = 0

    def handle_starttag(self, tag, attrs):
        if tag in ROW_TAGS:
            self._mark(_ROW)
        elif tag in CELL_TAGS:
            self._mark(_CELL)
        elif tag in BLOCK_TAGS:
            self._mark(_BLOCK)

    def handle_endtag(self, tag):
        if tag in ROW_TAGS:
            self._mark(_ROW)
        elif tag in BLOCK_TAGS:
            self._mark(_BLOCK)

    def _mark(self, boundary):
        # A cell boundary replaces the line break left by a block that ended inside the previous cell.
        if boundary == _CELL and self.pending == _BLOCK:
            self.pending = _CELL
        else:
            self.pending = max(self.pending, boundary)

    def handle_data(self, d):
        if not d.strip():
            self.text.write(d)
            self.trailing_whitespace += d
            return

        # The separator goes between two pieces of text only, never at the start or the end,
        # and only where the whitespace already there does not do its job.
        if self.pending and self.has_text:
            separator = _SEPARATORS[self.pending]
            whitespace = self.trailing_whitespace + d[: len(d) - len(d.lstrip())]
            if (separator == "\n" and "\n" not in whitespace) or (separator == " " and not whitespace):
                self.text.write(separator)

        self.text.write(d)
        self.has_text = True
        self.pending = 0
        self.trailing_whitespace = d[len(d.rstrip()) :]

    def get_data(self):
        return self.text.getvalue()


def strip_tags(html):
    s = MLStripper()
    s.feed(html)
    s.close()
    return s.get_data()
