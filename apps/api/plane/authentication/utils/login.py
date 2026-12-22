# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.contrib.auth import login
from django.conf import settings

# Module imports
from plane.authentication.utils.password_limit import remember_browser
from plane.utils.host import base_host
from plane.utils.ip_address import get_client_ip

ADMIN_SESSION_KEY = "_plane_god_mode"


def save_sign_in(user):
    """Save a user who signs in, without the password: a reset may have saved a new one since the user was read."""
    fields = [field.name for field in user._meta.concrete_fields if field.name not in ("id", "password")]
    user.save(update_fields=fields)


def user_login(request, user, is_app=False, is_admin=False, is_space=False):
    login(request=request, user=user)
    remember_browser(request, user)

    # If is admin cookie set the custom age
    if is_admin:
        request.session.set_expiry(settings.ADMIN_SESSION_COOKIE_AGE)
        # Only a session from the god-mode sign-in is honored on admin paths (see SessionMiddleware)
        request.session[ADMIN_SESSION_KEY] = True

    device_info = {
        "user_agent": request.META.get("HTTP_USER_AGENT", ""),
        "ip_address": get_client_ip(request=request),
        "domain": base_host(request=request, is_app=is_app, is_admin=is_admin, is_space=is_space),
    }
    request.session["device_info"] = device_info
    request.session.save()
    return
