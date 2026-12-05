# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import os
import logging
from datetime import timedelta

from django.shortcuts import redirect
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from plane.app.views.base import BaseAPIView
from plane.db.models import GoogleCalendarToken

logger = logging.getLogger("plane")

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]


def _flow():
    from google_auth_oauthlib.flow import Flow

    return Flow.from_client_config(
        {
            "web": {
                "client_id": os.environ.get("GOOGLE_CALENDAR_CLIENT_ID"),
                "client_secret": os.environ.get("GOOGLE_CALENDAR_CLIENT_SECRET"),
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [os.environ.get("GOOGLE_CALENDAR_REDIRECT_URI")],
            }
        },
        scopes=SCOPES,
        redirect_uri=os.environ.get("GOOGLE_CALENDAR_REDIRECT_URI"),
    )


class GoogleCalendarConnectView(BaseAPIView):
    """Redirect the user to Google's OAuth consent screen."""

    def get(self, request):
        flow = _flow()
        auth_url, _ = flow.authorization_url(
            access_type="offline",
            prompt="consent",
            state=str(request.user.id),
        )
        return Response({"auth_url": auth_url}, status=status.HTTP_200_OK)


class GoogleCalendarCallbackView(BaseAPIView):
    """Handle the OAuth callback, exchange code for tokens, and store them."""

    def get(self, request):
        code = request.GET.get("code")
        state = request.GET.get("state")

        if not code or str(request.user.id) != state:
            return Response({"error": "Invalid OAuth callback"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            flow = _flow()
            flow.fetch_token(code=code)
            creds = flow.credentials

            expiry = timezone.now() + timedelta(seconds=3600)
            if creds.expiry:
                import datetime
                expiry = timezone.make_aware(creds.expiry) if creds.expiry.tzinfo is None else creds.expiry

            GoogleCalendarToken.objects.update_or_create(
                user=request.user,
                defaults={
                    "access_token": creds.token,
                    "refresh_token": creds.refresh_token,
                    "token_expiry": expiry,
                },
            )
        except Exception as e:
            logger.error("Google Calendar OAuth callback failed: %s", e)
            return Response({"error": "OAuth exchange failed"}, status=status.HTTP_400_BAD_REQUEST)

        # Redirect back to the profile integrations page
        web_url = os.environ.get("WEB_URL", "http://localhost:3000")
        return redirect(f"{web_url}/settings/profile/integrations/?google_calendar=connected")


class GoogleCalendarDisconnectView(BaseAPIView):
    """Remove stored tokens and delete all synced events."""

    def delete(self, request):
        try:
            token_obj = GoogleCalendarToken.objects.get(user=request.user)
        except GoogleCalendarToken.DoesNotExist:
            return Response(status=status.HTTP_204_NO_CONTENT)

        # Best-effort: delete all Google Calendar events we created
        try:
            from google.oauth2.credentials import Credentials
            from google.auth.transport.requests import Request
            from googleapiclient.discovery import build as gcal_build
            from plane.db.models import GoogleCalendarEvent

            creds = Credentials(
                token=token_obj.access_token,
                refresh_token=token_obj.refresh_token,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=os.environ.get("GOOGLE_CALENDAR_CLIENT_ID"),
                client_secret=os.environ.get("GOOGLE_CALENDAR_CLIENT_SECRET"),
            )
            if timezone.now() >= token_obj.token_expiry - timedelta(minutes=5):
                creds.refresh(Request())

            service = gcal_build("calendar", "v3", credentials=creds)
            for event in GoogleCalendarEvent.objects.filter(user=request.user):
                try:
                    service.events().delete(calendarId="primary", eventId=event.google_event_id).execute()
                except Exception:
                    pass
            GoogleCalendarEvent.objects.filter(user=request.user).delete()
        except Exception as e:
            logger.warning("Could not clean up Google Calendar events on disconnect: %s", e)

        token_obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GoogleCalendarStatusView(BaseAPIView):
    """Return whether the current user has connected Google Calendar."""

    def get(self, request):
        connected = GoogleCalendarToken.objects.filter(user=request.user).exists()
        return Response({"connected": connected}, status=status.HTTP_200_OK)
