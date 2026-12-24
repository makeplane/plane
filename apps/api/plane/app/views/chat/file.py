# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db.models import Q
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

# Module imports
from plane.app.serializers.chat import attachment_payload
from plane.db.models import ChatAttachment
from plane.utils.chat import files

from .message import ChatMessageBaseView


class ChatFileListEndpoint(ChatMessageBaseView):
    parser_classes = (MultiPartParser,)

    def post(self, request, slug, conversation_id):
        conversation = self.writable_conversation()
        name, content_type, content = files.check_file(request.FILES.get("file"))
        attachment = ChatAttachment.objects.create(
            conversation=conversation,
            uploader=request.user,
            file_key=files.store(request, conversation.workspace_id, content, content_type),
            name=name,
            size=len(content),
            content_type=content_type,
        )
        return Response(attachment_payload(attachment), status=status.HTTP_201_CREATED)


class ChatFileDetailEndpoint(ChatMessageBaseView):
    def get(self, request, slug, conversation_id, file_id):
        # sent files are for the conversation; an unsent one only for who uploaded it
        attachment = get_object_or_404(
            ChatAttachment.objects.filter(Q(message__isnull=False) | Q(uploader=request.user)),
            conversation=self.conversation(),
            pk=file_id,
        )
        return HttpResponseRedirect(files.download_url(request, attachment))
