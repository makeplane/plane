# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for attribute filtering in validate_html_content."""

from unittest.mock import patch

import pytest
from bs4 import BeautifulSoup

from plane.utils.content_validator import validate_html_content


def _clean(html):
    is_valid, _, clean_html = validate_html_content(html)
    assert is_valid
    return clean_html


@pytest.mark.unit
class TestInlineStyleFiltering:
    def test_editor_styles_are_kept(self):
        html = (
            '<p style="text-align: center"><span style="color: #ff0000">a</span>'
            '<mark style="background-color: #ffff00">b</mark></p>'
            '<table style="min-width: 50px"><colgroup><col style="width: 150px"></colgroup>'
            '<tbody><tr><th style="background-color: #eee">h</th></tr></tbody></table>'
        )
        clean_html = _clean(html)
        for kept in (
            "text-align:center",
            "color:#ff0000",
            "background-color:#ffff00",
            "min-width:50px",
            "width:150px",
            "background-color:#eee",
        ):
            assert kept in clean_html

    def test_other_properties_are_dropped(self):
        clean_html = _clean(
            '<div style="position: fixed; inset: 0; z-index: 9999; '
            'background: url(https://evil.example/x); color: red">x</div>'
        )
        assert "color:red" in clean_html
        for dropped in ("position", "inset", "z-index", "url(", "evil.example"):
            assert dropped not in clean_html


@pytest.mark.unit
class TestLinkAttributeFiltering:
    # what the editor writes for a link (packages/editor custom-link extension)
    EDITOR_LINK = (
        '<p class="editor-paragraph-block"><a target="_blank" rel="noopener noreferrer nofollow" '
        'class="text-accent-secondary underline underline-offset-[3px] hover:text-accent-primary '
        'transition-colors cursor-pointer" href="https://example.com/page">x</a></p>'
    )

    def test_editor_link_is_kept_without_a_removal_warning(self):
        with patch("plane.utils.content_validator.logger") as mock_logger:
            clean_link = BeautifulSoup(_clean(self.EDITOR_LINK), "html.parser").a
        source_link = BeautifulSoup(self.EDITOR_LINK, "html.parser").a
        assert clean_link["class"] == source_link["class"]
        assert clean_link["target"] == "_blank"
        assert clean_link["href"] == "https://example.com/page"
        mock_logger.warning.assert_not_called()

    def test_other_link_classes_are_dropped(self):
        link = BeautifulSoup(_clean('<a class="custom underline" href="https://example.com">x</a>'), "html.parser").a
        assert link["class"] == ["underline"]

    @pytest.mark.parametrize("target", ["_self", "_top", "named-window", ""])
    def test_link_target_is_always_a_new_tab(self, target):
        link = BeautifulSoup(_clean(f'<a target="{target}" href="https://example.com">x</a>'), "html.parser").a
        assert link["target"] == "_blank"

    def test_classes_on_other_tags_are_kept(self):
        html = '<pre class="x"><code class="language-python">x</code></pre>'
        assert _clean(html) == html


# keep in sync with table-cell-spans.test.ts in packages/editor
SPANS = [
    ("3", 3),
    ("100", 100),
    ("101", 100),
    ("5000", 100),
    pytest.param("9" * 5000, 100, id="5000 digits"),
    pytest.param("0" * 5000 + "7", 7, id="5000 leading zeros"),
    ("0", 1),
    ("-3", 1),
    ("+5", 5),
    (" 5 ", 5),
    ("\u00a05", 1),
    ("\u001c5", 1),
    ("\u00855", 1),
    ("2.7", 2),
    (".5", 1),
    ("1_0", 1),
    ("1e2", 1),
    ("0x10", 1),
    ("5px", 5),
    ("", 1),
    ("abc", 1),
    ("Infinity", 1),
    ("\u0661\u0662", 1),
    ("\uff15", 1),
]


@pytest.mark.unit
class TestTableCellSpanFiltering:
    @pytest.mark.parametrize("tag", ["td", "th"])
    @pytest.mark.parametrize("span, expected", SPANS)
    def test_cell_spans_are_limited(self, tag, span, expected):
        html = f'<table><tbody><tr><{tag} colspan="{span}" rowspan="{span}">x</{tag}></tr></tbody></table>'
        cell = BeautifulSoup(_clean(html), "html.parser").find(tag)
        # a cell without the attribute spans 1
        assert cell.get("colspan", "1") == str(expected)
        assert cell.get("rowspan", "1") == str(expected)
        assert cell.text == "x"
