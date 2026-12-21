from urllib.parse import unquote

from django.core import signing
from django.http import FileResponse
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from plane.settings.storage import (
    LOCAL_FILE_SALT,
    LOCAL_UPLOAD_SALT,
    local_storage_path,
    save_local_file,
    verify_local_token,
)


class LocalStorageUploadEndpoint(APIView):
    """Receive a multipart upload for local storage mode (replaces S3 presigned POST)."""

    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        token = request.query_params.get("token")
        if not token:
            return Response({"error": "Missing upload token."}, status=status.HTTP_403_FORBIDDEN)
        try:
            payload = verify_local_token(token, LOCAL_UPLOAD_SALT)
        except (signing.BadSignature, signing.SignatureExpired):
            return Response({"error": "Invalid or expired upload token."}, status=status.HTTP_403_FORBIDDEN)

        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            return Response({"error": "No file provided."}, status=status.HTTP_400_BAD_REQUEST)
        max_size = int(payload.get("max_size") or 0)
        if max_size and uploaded_file.size > max_size:
            return Response({"error": "File exceeds the allowed size."}, status=status.HTTP_400_BAD_REQUEST)
        expected_type = payload.get("content_type")
        if expected_type and uploaded_file.content_type and uploaded_file.content_type != expected_type:
            # Some browsers report image/jpg instead of image/jpeg; accept equivalent image types.
            if not (expected_type.startswith("image/") and uploaded_file.content_type.startswith("image/")):
                return Response({"error": "Invalid file type."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            save_local_file(payload["key"], uploaded_file.read())
        except Exception:
            return Response({"error": "Could not store file."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response({"status": True}, status=status.HTTP_200_OK)


class LocalStorageFileEndpoint(APIView):
    """Serve a stored local file using a signed token (replaces S3 presigned GET)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        token = request.query_params.get("token")
        if not token:
            return Response({"error": "Missing file token."}, status=status.HTTP_403_FORBIDDEN)
        try:
            payload = verify_local_token(token, LOCAL_FILE_SALT)
        except (signing.BadSignature, signing.SignatureExpired):
            return Response({"error": "Invalid or expired file token."}, status=status.HTTP_403_FORBIDDEN)

        try:
            target = local_storage_path(payload["key"])
        except ValueError:
            return Response({"error": "Invalid file path."}, status=status.HTTP_400_BAD_REQUEST)
        if not target.exists() or not target.is_file():
            return Response({"error": "File not found."}, status=status.HTTP_404_NOT_FOUND)

        filename = unquote(payload.get("filename") or target.name)
        content_type = payload.get("content_type") or None
        as_attachment = payload.get("disposition") == "attachment"
        return FileResponse(
            open(target, "rb"),
            content_type=content_type or "application/octet-stream",
            as_attachment=as_attachment,
            filename=filename,
        )
