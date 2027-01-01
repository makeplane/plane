# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A comment in the issue update email keeps its paragraphs and still cannot inject markup.

The email used to render ``comment_html`` with ``striptags``, which removes every tag and so ran separate paragraphs,
line breaks and list items together into one block of text.
"""

import pytest
from django.template.loader import render_to_string

from plane.bgtasks.email_notification_task import comment_html_to_text, comments_html_to_text
from plane.utils.email import generate_plain_text_from_html


@pytest.mark.unit
def test_paragraphs_become_separate_lines():
    html = "<p>Done</p><p>Moved to its own repo.</p><p>Still to do</p>"
    assert comment_html_to_text(html) == "Done\nMoved to its own repo.\nStill to do"


@pytest.mark.unit
def test_line_breaks_and_list_items_are_kept():
    html = "<p>First<br>second</p><ul><li>one</li><li>two</li></ul>"
    assert comment_html_to_text(html) == "First\nsecond\n• one\n• two"


@pytest.mark.unit
def test_list_items_wrapping_paragraphs_do_not_get_blank_lines():
    # The rich text editor wraps each list item's text in a paragraph
    html = "<h3>Title</h3><ul><li><p>one</p></li><li><p>two</p></li></ul><p>after</p>"
    assert comment_html_to_text(html) == "Title\n\u2022 one\n\u2022 two\nafter"


@pytest.mark.unit
@pytest.mark.parametrize(
    "html, expected",
    [
        # comments sent through the API can hold list items without a paragraph
        ("<ul><li>Parent<ul><li>Child</li></ul></li><li>Next</li></ul>", "\u2022 Parent\n\u2022 Child\n\u2022 Next"),
        ("<ul><li><b>Parent</b> <ol><li>Child</li></ol></li></ul>", "\u2022 Parent \n\u2022 Child"),
        ("<ul><li>Parent<br><ul><li>Child</li></ul></li></ul>", "\u2022 Parent\n\u2022 Child"),
        (
            "<ul><li>Parent<ul><li>Child</li></ul>tail</li><li>Next</li></ul>",
            "\u2022 Parent\n\u2022 Child\ntail\n\u2022 Next",
        ),
        # the editor wraps the text of each item in a paragraph
        ("<ul><li><p>Parent</p><ul><li><p>Child</p></li></ul></li></ul>", "\u2022 Parent\n\u2022 Child"),
        ("<blockquote>Intro<p>Quote</p></blockquote><p>After</p>", "Intro\nQuote\nAfter"),
    ],
)
def test_text_next_to_a_nested_block_gets_its_own_line(html, expected):
    assert comment_html_to_text(html) == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    "html, expected",
    [
        ("<ul><li><ul><li>Child</li></ul></li></ul>", "\u2022 Child"),
        ("<ul><li> <ol><li><p>Child</p></li></ol>tail</li></ul>", "\u2022 Child\n\u2022 tail"),
        ("<ul><li><ul><li>Child</li></ul><p>tail</p></li></ul>", "\u2022 Child\n\u2022 tail"),
        ("<ul><li><ul><li><ul><li>Deep</li></ul></li></ul></li><li>Next</li></ul>", "\u2022 Deep\n\u2022 Next"),
        ("<ul><li></li><li>Next</li></ul>", "\u2022 \n\u2022 Next"),
    ],
)
def test_bullet_goes_to_the_text_of_an_item_that_starts_with_a_list(html, expected):
    assert comment_html_to_text(html) == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    "html, expected",
    [
        (
            "<table><tr><th>Name</th><th>Email</th></tr><tr><td>Ada</td><td>ada@x.test</td></tr></table>",
            "Name Email\nAda ada@x.test",
        ),
        ("Intro<table><tr><td>a</td><td>b</td></tr></table>", "Intro\na b"),
        # the editor wraps the text of each cell in a paragraph
        ("<table><tr><td><p>Name</p></td><td><p>Email</p></td></tr></table>", "Name\nEmail"),
        ("<table><tr><td><p>Name</p>Email</td><td>Address</td></tr></table>", "Name\nEmail Address"),
    ],
)
def test_table_cells_do_not_run_together(html, expected):
    assert comment_html_to_text(html) == expected


@pytest.mark.unit
def test_nested_list_keeps_its_line_breaks_in_both_email_parts():
    text = comments_html_to_text(["<ul><li>Parent<ul><li>Child</li></ul></li></ul>"])
    assert text == ["\u2022 Parent<br>\n\u2022 Child"]
    assert "\u2022 Parent\n\u2022 Child" in generate_plain_text_from_html(f"<p>{text[0]}</p>")


@pytest.mark.unit
def test_inline_formatting_is_flattened_without_extra_breaks():
    assert comment_html_to_text("<p>some <strong>bold</strong> and <a href='https://x.test'>a link</a></p>") == (
        "some bold and a link"
    )


@pytest.mark.unit
def test_empty_paragraphs_do_not_pile_up_blank_lines():
    assert comment_html_to_text("<p>a</p><p></p><p></p><p></p><p>b</p>") == "a\n\nb"


@pytest.mark.unit
def test_none_and_lists_are_handled():
    assert comment_html_to_text(None) is None
    assert comments_html_to_text(None) is None
    assert comments_html_to_text(["<p>a</p><p>b</p>"]) == ["a<br>\nb"]


@pytest.mark.unit
def test_template_breaks_lines_and_escapes_markup():
    payload = '<p>Hi</p><p><img src=x onerror="alert(1)"></p><p>1 < 2 &amp; <b>bold</b></p>'
    text = comments_html_to_text([payload])
    html = render_to_string(
        "emails/notifications/issue-updates.html",
        {
            "data": [],
            "comments": [
                {
                    "actor_comments": {"new_value": text},
                    "actor_detail": {"avatar_url": "", "first_name": "Ada", "last_name": "L"},
                }
            ],
            "actors_involved": 1,
            "summary": "Updates were made to the issue by",
            "issue": {},
        },
    )
    assert "Hi<br>" in html
    assert "<img src=x" not in html
    assert "onerror" not in html
    assert "1 &lt; 2 &amp; bold" in html
    # the text/plain part is made by stripping the tags, so it must keep the line breaks too
    plain = generate_plain_text_from_html(html)
    assert "Hi\n" in plain
    assert "1 < 2 & bold" in plain
