# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from io import StringIO
from html.parser import HTMLParser


# Tags that start or end a line of text, and tags whose text sits beside a neighbour's.
# Without a separator, `<p>one</p><p>two</p>` would strip to "onetwo".
LINE_BREAK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "details", "div", "dl", "dt",
    "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr",
    "li", "main", "nav", "ol", "p", "pre", "section", "summary", "table", "tr", "ul",
}  # fmt: skip
SPACE_TAGS = {"td", "th"}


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
        self.pending_separator = ""
        self.ends_with_space = True

    def handle_starttag(self, tag, attrs):
        self._mark_separator(tag)

    def handle_endtag(self, tag):
        self._mark_separator(tag)

    def _mark_separator(self, tag):
        if tag in LINE_BREAK_TAGS:
            self.pending_separator = "\n"
        elif tag in SPACE_TAGS and not self.pending_separator:
            self.pending_separator = " "

    def handle_data(self, d):
        if not d:
            return
        # The separator goes between two pieces of text only, never at the start or the end,
        # and only where the text does not already have whitespace there.
        if self.pending_separator and not self.ends_with_space and not d[0].isspace():
            self.text.write(self.pending_separator)
        if d.strip():
            self.pending_separator = ""
        self.text.write(d)
        self.ends_with_space = d[-1].isspace()

    def get_data(self):
        return self.text.getvalue()


def strip_tags(html):
    s = MLStripper()
    s.feed(html)
    s.close()
    return s.get_data()
