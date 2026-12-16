import pytest
from django.db import models

from plane.db.models import Label


@pytest.mark.unit
def test_label_parent_uses_set_null_on_delete():
    parent_field = Label._meta.get_field("parent")
    assert parent_field.null is True
    assert parent_field.remote_field.on_delete is models.SET_NULL
