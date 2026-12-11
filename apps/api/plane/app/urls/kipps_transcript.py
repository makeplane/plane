# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from plane.app.views.kipps_transcript import KippsTranscriptSnippetEndpoint

urlpatterns = [
    path(
        "kipps-transcript-snippet/",
        KippsTranscriptSnippetEndpoint.as_view(),
        name="kipps-transcript-snippet",
    ),
]
