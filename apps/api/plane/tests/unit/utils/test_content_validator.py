# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for inline style filtering in validate_html_content."""

import pytest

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
class TestTextDirection:
    """Pages written through the API keep the direction set on each block (#10559)."""

    @pytest.mark.parametrize("direction", ["rtl", "ltr", "auto"])
    @pytest.mark.parametrize("tag", ["p", "h1", "h3", "li", "blockquote", "div"])
    def test_dir_is_kept_on_blocks(self, tag, direction):
        clean_html = _clean(f'<{tag} dir="{direction}">يراجع الشخص الآخر الـ payment webhook قبل الدمج.</{tag}>')
        assert f'dir="{direction}"' in clean_html

    def test_mixed_direction_document_round_trips(self):
        html = (
            '<h2 dir="rtl">مراجعة الدمج</h2>'
            '<p dir="rtl">يراجع الشخص الآخر الـ payment webhook قبل الدمج.</p>'
            '<p dir="ltr">Review the payment webhook before merging.</p>'
            '<ul dir="rtl"><li dir="rtl"><p dir="rtl">البند الأول</p></li></ul>'
        )
        assert _clean(html) == html

    def test_dir_does_not_let_other_attributes_through(self):
        clean_html = _clean('<p dir="rtl" onclick="alert(1)" onmouseover="alert(2)">نص</p>')
        assert 'dir="rtl"' in clean_html
        assert "onclick" not in clean_html
        assert "onmouseover" not in clean_html
        assert "alert" not in clean_html
