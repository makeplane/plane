# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for attribute filtering in validate_html_content."""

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
class TestTableCellSpanFiltering:
    @pytest.mark.parametrize("tag", ["td", "th"])
    @pytest.mark.parametrize(
        "span, expected",
        [
            ("3", "3"),
            ("100", "100"),
            ("5000", "100"),
            ("0", "1"),
            ("-3", "1"),
            ("abc", None),
            pytest.param("9" * 5000, None, id="more digits than int() reads"),
        ],
    )
    def test_cell_spans_are_limited(self, tag, span, expected):
        html = f'<table><tbody><tr><{tag} colspan="{span}" rowspan="{span}">x</{tag}></tr></tbody></table>'
        cell = BeautifulSoup(_clean(html), "html.parser").find(tag)
        assert cell.get("colspan") == expected
        assert cell.get("rowspan") == expected
        assert cell.text == "x"
