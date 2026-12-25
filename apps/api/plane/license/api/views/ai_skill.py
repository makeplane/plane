# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The instance admin's skills, offered in every workspace. The shipped ones are only listed."""

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.assistant import skill_forms
from plane.db.models import AISkill

from .base import BaseAPIView


def _list() -> Response:
    rows = AISkill.objects.filter(scope__in=["system", "instance"])
    return Response({"skills": [skill_forms.data_of(row, with_body=True) for row in rows]})


def _write(skill, data) -> Response:
    try:
        skill_forms.apply(skill, data)
        skill_forms.save(skill)
    except ValueError as error:
        return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
    return _list()


class AISkillEndpoint(BaseAPIView):
    def get(self, request):
        return _list()

    def post(self, request):
        return _write(AISkill(scope="instance", name="", body=""), request.data)


class AISkillDetailEndpoint(BaseAPIView):
    def patch(self, request, pk):
        skill = AISkill.objects.filter(pk=pk, scope="instance").first()
        if skill is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return _write(skill, request.data)

    def delete(self, request, pk):
        if not AISkill.objects.filter(pk=pk, scope="instance").delete()[0]:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return _list()
