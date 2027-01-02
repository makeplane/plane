# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.utils.html_processor import strip_tags


@pytest.mark.unit
class TestStripTags:
    """Covers the plain text stored as description_stripped and comment_stripped."""

    @pytest.mark.parametrize(
        "html, expected",
        [
            ("<p>This is a test comment</p>", "This is a test comment"),
            ("<p>Fix login</p><p>Add tests</p>", "Fix login\nAdd tests"),
            ("<h2>Steps</h2><p>Open the page</p>", "Steps\nOpen the page"),
            ("<ul><li><p>one</p></li><li><p>two</p></li></ul>", "one\ntwo"),
            ("line one<br>line two", "line one\nline two"),
            ("<table><tr><td>a</td><td>b</td></tr><tr><td>c</td><td>d</td></tr></table>", "a b\nc d"),
            (
                "<table><tr><th><p>H1</p></th><th><p>H2</p></th></tr>"
                "<tr><td><p>a</p><p>a2</p></td><td><p>b</p></td></tr></table>",
                "H1 H2\na\na2 b",
            ),
            ("<p>Fix login </p><p>Add tests</p>", "Fix login \nAdd tests"),
            (
                "<table><tr><td>A<table><tr><td>x</td></tr></table></td><td>B</td></tr></table>",
                "A\nx B",
            ),
            ("<table><tr><td>A</td></tr></table><p>after</p>", "A\nafter"),
            ("<p>a</p>\r<p>b</p>", "a\rb"),
            ("<p>a</p>\r\n<p>b</p>", "a\r\nb"),
        ],
    )
    def test_keeps_blocks_apart(self, html, expected):
        """Adjacent paragraphs, list items, headings and cells must not run into one word."""
        assert strip_tags(html) == expected

    def test_handles_many_whitespace_only_blocks(self):
        """A long run of empty paragraphs must not slow the stripper down."""
        assert strip_tags("<p>a</p>" + "<p> </p>" * 50000 + "<p>b</p>").strip().startswith("a")

    def test_keeps_inline_tags_inline(self):
        """Formatting and mentions inside a paragraph add no separator."""
        html = '<p>Hello <strong>world</strong> and <span class="mention">@sam</span>!</p>'
        assert strip_tags(html) == "Hello world and @sam!"

    def test_adds_no_separator_where_whitespace_already_is(self):
        """Formatted HTML keeps its own line breaks, without doubling them."""
        assert strip_tags("<p>a</p>\n<p>b</p>") == "a\nb"

    def test_adds_no_separator_at_the_ends_or_for_empty_blocks(self):
        assert strip_tags("<p></p><p>only</p><p></p>") == "only"

    @pytest.mark.parametrize(
        "html, expected",
        [
            ("Q&A", "Q&A"),
            ("R&D budget", "R&D budget"),
            ("<p>Notes</p>Q&A", "Notes\nQ&A"),
            ("Tom &amp; Jerry", "Tom & Jerry"),
        ],
    )
    def test_keeps_trailing_text_with_an_ampersand(self, html, expected):
        """Text after the last tag that holds `&` used to be dropped, leaving an empty string."""
        assert strip_tags(html) == expected
