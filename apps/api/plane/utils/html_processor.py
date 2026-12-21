# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from io import StringIO
from html.parser import HTMLParser

# Tags that start a new line in the plain-text copy.
BLOCK_TAGS = {
    "p",
    "div",
    "br",
    "hr",
    "li",
    "ul",
    "ol",
    "blockquote",
    "pre",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "table",
    "tr",
    "td",
    "th",
}


class MLStripper(HTMLParser):
    """
    Markup Language Stripper
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = StringIO()

    def handle_starttag(self, tag, attrs):
        if tag in BLOCK_TAGS:
            self.text.write("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in BLOCK_TAGS:
            self.text.write("\n")

    def handle_endtag(self, tag):
        if tag in BLOCK_TAGS:
            self.text.write("\n")

    def handle_data(self, d):
        self.text.write(d)

    def get_data(self):
        lines = self.text.getvalue().split("\n")
        return "\n".join(line for line in lines if line.strip())


def strip_tags(html):
    s = MLStripper()
    s.feed(html)
    # Flush text the parser holds back, such as a trailing "Q&A"
    s.close()
    return s.get_data()
