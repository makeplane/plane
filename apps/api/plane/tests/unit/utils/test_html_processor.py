# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.utils.html_processor import strip_tags


@pytest.mark.unit
class TestStripTags:
    """Covers the HTML-to-plain-text conversion behind description_stripped and comment_stripped."""

    @pytest.mark.parametrize(
        "html, expected",
        [
            ("<p>Fix login</p><p>Add tests</p>", "Fix login\nAdd tests"),
            ("<ul><li><p>one</p></li><li><p>two</p></li></ul>", "one\ntwo"),
            ("line one<br>line two", "line one\nline two"),
            ("line one<br/>line two", "line one\nline two"),
            ("<p>Hello <strong>world</strong></p>", "Hello world"),
            ("<p>Tom &amp; Jerry</p>", "Tom & Jerry"),
            ("<p>This is a test comment</p>", "This is a test comment"),
            ("<p></p>", ""),
        ],
    )
    def test_keeps_block_elements_on_separate_lines(self, html, expected):
        assert strip_tags(html) == expected

    def test_keeps_trailing_text_with_ampersand(self):
        """Text after the last tag that holds "&" used to be dropped."""
        assert strip_tags("Q&A") == "Q&A"
