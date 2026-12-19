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
    payload = "<p>Hi</p><p><img src=x onerror=\"alert(1)\"></p><p>1 < 2 &amp; <b>bold</b></p>"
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
