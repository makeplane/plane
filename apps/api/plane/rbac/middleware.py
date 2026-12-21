from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

from plane.authentication.adapter.error import AUTHENTICATION_ERROR_CODES
from plane.rbac.credentials import get_pending_credential, is_credential_expired

ALLOWED_PATH_PREFIXES = (
    "/auth/change-password/",
    "/auth/set-password/",
    "/auth/get-csrf-token/",
    "/auth/sign-out/",
    "/auth/email-check/",
)


class ForcePasswordChangeMiddleware(MiddlewareMixin):
    """Block access to the application until a temporary password is changed."""

    def process_request(self, request):
        user = getattr(request, "user", None)
        if user is None or not getattr(user, "is_authenticated", False):
            return None
        path = request.path or ""
        if path.startswith(ALLOWED_PATH_PREFIXES):
            return None
        credential = get_pending_credential(user)
        if credential is None:
            return None
        if is_credential_expired(credential):
            code = AUTHENTICATION_ERROR_CODES["TEMPORARY_PASSWORD_EXPIRED"]
            message = "TEMPORARY_PASSWORD_EXPIRED"
        else:
            code = AUTHENTICATION_ERROR_CODES["TEMPORARY_PASSWORD_CHANGE_REQUIRED"]
            message = "TEMPORARY_PASSWORD_CHANGE_REQUIRED"
        return JsonResponse(
            {"error_code": code, "error_message": message, "error": message},
            status=403,
        )
