# Python imports
import hashlib
import mimetypes
import os
import shutil
import time
import uuid
from datetime import datetime, timezone as dt_timezone
from pathlib import Path
from urllib.parse import quote

# Django imports
from django.conf import settings
from django.core import signing

# Third party imports
import boto3
from botocore.exceptions import ClientError
from storages.backends.s3boto3 import S3Boto3Storage

# Module imports
from plane.utils.exception_logger import log_exception

LOCAL_UPLOAD_SALT = "taskika.local-storage.upload"
LOCAL_FILE_SALT = "taskika.local-storage.file"


def local_storage_enabled():
    return os.environ.get("LOCAL_STORAGE", "0") == "1"


def local_storage_root():
    root = Path(os.environ.get("LOCAL_STORAGE_ROOT") or os.path.join(settings.BASE_DIR, "uploads"))
    root.mkdir(parents=True, exist_ok=True)
    return root


def local_storage_path(object_name):
    root = local_storage_root().resolve()
    target = (root / str(object_name).replace("\\", "/").lstrip("/")).resolve()
    if target != root and root not in target.parents:
        raise ValueError("Invalid storage path.")
    return target


def save_local_file(object_name, content):
    target = local_storage_path(object_name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "wb") as fh:
        fh.write(content)
    return target


def verify_local_token(token, salt):
    payload = signing.loads(token, salt=salt)
    expires = payload.get("exp")
    if expires is not None and time.time() > expires:
        raise signing.SignatureExpired("Storage URL has expired.")
    return payload


class S3Storage(S3Boto3Storage):
    # FileField uploads send no canned ACL: an object keeps the bucket's default access
    # and is read through presigned URLs. Takes precedence over AWS_DEFAULT_ACL.
    default_acl = None

    def url(self, name, parameters=None, expire=None, http_method=None):
        return name

    """S3 storage class to generate presigned URLs for S3 objects"""

    def __init__(self, request=None):
        # Let django-storages set up its own state (location, bucket_name, ...) so
        # this class also works as the default FileField storage.
        super().__init__()
        # Get the AWS credentials and bucket name from the environment
        self.aws_access_key_id = os.environ.get("AWS_ACCESS_KEY_ID")
        # Use the AWS_SECRET_ACCESS_KEY environment variable for the secret key
        self.aws_secret_access_key = os.environ.get("AWS_SECRET_ACCESS_KEY")
        # Use the AWS_S3_BUCKET_NAME environment variable for the bucket name
        self.aws_storage_bucket_name = os.environ.get("AWS_S3_BUCKET_NAME")
        # Use the AWS_REGION environment variable for the region
        self.aws_region = os.environ.get("AWS_REGION")
        # Use the AWS_S3_ENDPOINT_URL environment variable for the endpoint URL
        self.aws_s3_endpoint_url = os.environ.get("AWS_S3_ENDPOINT_URL") or os.environ.get("MINIO_ENDPOINT_URL")
        # Use the SIGNED_URL_EXPIRATION environment variable for the expiration time (default: 3600 seconds)
        self.signed_url_expiration = int(os.environ.get("SIGNED_URL_EXPIRATION", "3600"))
        self.request = request

        if local_storage_enabled():
            self.s3_client = None
            self.presign_client = None
            return

        def make_client(endpoint_url):
            return boto3.client(
                "s3",
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key,
                region_name=self.aws_region,
                endpoint_url=endpoint_url,
                config=boto3.session.Config(signature_version="s3v4"),
            )

        # Presigned URLs make no network call, and with MinIO the signed URL must carry the host the
        # browser used to reach Taskika.
        request_endpoint = None
        if os.environ.get("USE_MINIO") == "1" and request:
            endpoint_protocol = "https" if os.environ.get("MINIO_ENDPOINT_SSL") == "1" else request.scheme
            request_endpoint = f"{endpoint_protocol}://{request.get_host()}"
        # Calls the server makes itself (head, copy, upload, delete) use the configured endpoint, never a
        # host taken from the request, so a forged Host header cannot redirect them or the signed credentials.
        # ponytail: with no configured endpoint, server calls still fall back to the request host.
        self.s3_client = make_client(self.aws_s3_endpoint_url or request_endpoint)
        self.presign_client = make_client(request_endpoint) if request_endpoint else self.s3_client

    def _local_base_url(self):
        configured = os.environ.get("LOCAL_STORAGE_BASE_URL")
        if configured:
            return configured.rstrip("/")
        if self.request is not None:
            return self.request.build_absolute_uri("/").rstrip("/")
        return "http://localhost:8050"

    def generate_presigned_post(self, object_name, file_type, file_size, expiration=None):
        """Generate a presigned URL to upload an S3 object"""
        if expiration is None:
            expiration = self.signed_url_expiration
        if local_storage_enabled():
            token = signing.dumps(
                {
                    "key": str(object_name),
                    "content_type": file_type,
                    "max_size": file_size,
                    "exp": time.time() + expiration,
                },
                salt=LOCAL_UPLOAD_SALT,
                compress=True,
            )
            return {
                "url": f"{self._local_base_url()}/api/assets/v2/local-upload/?token={quote(token, safe='')}",
                "fields": {"key": str(object_name), "Content-Type": file_type},
            }
        fields = {"Content-Type": file_type}

        conditions = [
            {"bucket": self.aws_storage_bucket_name},
            ["content-length-range", 1, file_size],
            {"Content-Type": file_type},
        ]

        # Add condition for the object name (key)
        if object_name.startswith("${filename}"):
            conditions.append(["starts-with", "$key", object_name[: -len("${filename}")]])
        else:
            fields["key"] = object_name
            conditions.append({"key": object_name})

        # Generate the presigned POST URL
        try:
            # Generate a presigned URL for the S3 object
            response = self.presign_client.generate_presigned_post(
                Bucket=self.aws_storage_bucket_name,
                Key=object_name,
                Fields=fields,
                Conditions=conditions,
                ExpiresIn=expiration,
            )
        # Handle errors
        except ClientError as e:
            print(f"Error generating presigned POST URL: {e}")
            return None

        return response

    def _get_content_disposition(self, disposition, filename=None):
        """Helper method to generate Content-Disposition header value"""
        # Asset names are client-editable; use only a non-empty string, else a random name.
        if not isinstance(filename, str) or not filename:
            filename = uuid.uuid4().hex

        # Encode the filename to handle special characters
        encoded_filename = quote(filename)
        return f"{disposition}; filename*=UTF-8''{encoded_filename}"

    def generate_presigned_url(
        self,
        object_name,
        expiration=None,
        http_method="GET",
        disposition="inline",
        filename=None,
        content_type=None,
    ):
        """Generate a presigned URL to share an S3 object.

        Inline is honoured only when ``content_type`` is in ``INLINE_SAFE_MIME_TYPES``,
        and that type is then pinned as the response Content-Type, whatever the stored
        object's own type is. Anything else, including SVG and HTML, or a missing type,
        is served as an attachment.
        """
        if expiration is None:
            expiration = self.signed_url_expiration
        if local_storage_enabled():
            normalized_type = content_type.split(";")[0].strip().lower() if isinstance(content_type, str) else ""
            if disposition == "inline" and normalized_type in settings.INLINE_SAFE_MIME_TYPES:
                resolved_disposition = "inline"
            else:
                resolved_disposition = "attachment"
            token = signing.dumps(
                {
                    "key": str(object_name),
                    "disposition": resolved_disposition,
                    "filename": filename or uuid.uuid4().hex,
                    "content_type": normalized_type,
                    "exp": time.time() + expiration,
                },
                salt=LOCAL_FILE_SALT,
                compress=True,
            )
            return f"{self._local_base_url()}/api/assets/v2/local-file/?token={quote(token, safe='')}"
        params = {"Bucket": self.aws_storage_bucket_name, "Key": str(object_name)}
        content_type = content_type.split(";")[0].strip().lower() if isinstance(content_type, str) else ""
        if disposition == "inline" and content_type in settings.INLINE_SAFE_MIME_TYPES:
            params["ResponseContentType"] = content_type
        else:
            disposition = "attachment"
        params["ResponseContentDisposition"] = self._get_content_disposition(disposition, filename)
        try:
            response = self.presign_client.generate_presigned_url(
                "get_object",
                Params=params,
                ExpiresIn=expiration,
                HttpMethod=http_method,
            )
        except ClientError as e:
            log_exception(e)
            return None

        # The response contains the presigned URL
        return response

    def get_object_metadata(self, object_name):
        """Get the metadata for an S3 object"""
        if local_storage_enabled():
            try:
                target = local_storage_path(object_name)
                if not target.exists():
                    return None
                stat = target.stat()
                content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                with open(target, "rb") as fh:
                    etag = hashlib.md5(fh.read()).hexdigest()
                return {
                    "ContentType": content_type,
                    "ContentLength": stat.st_size,
                    "LastModified": datetime.fromtimestamp(stat.st_mtime, tz=dt_timezone.utc).isoformat(),
                    "ETag": f'"{etag}"',
                    "Metadata": {},
                }
            except Exception as exc:
                log_exception(exc)
                return None
        try:
            response = self.s3_client.head_object(Bucket=self.aws_storage_bucket_name, Key=object_name)
        except ClientError as e:
            # A missing object (upload never completed) is expected, not an error
            if e.response.get("Error", {}).get("Code") not in ("404", "NoSuchKey"):
                log_exception(e)
            return None

        return {
            "ContentType": response.get("ContentType"),
            "ContentLength": response.get("ContentLength"),
            "LastModified": (response.get("LastModified").isoformat() if response.get("LastModified") else None),
            "ETag": response.get("ETag"),
            "Metadata": response.get("Metadata", {}),
        }

    def copy_object(self, object_name, new_object_name):
        """Copy an S3 object to a new location"""
        if local_storage_enabled():
            try:
                source = local_storage_path(object_name)
                target = local_storage_path(new_object_name)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                return True
            except Exception as exc:
                log_exception(exc)
                return None
        try:
            response = self.s3_client.copy_object(
                Bucket=self.aws_storage_bucket_name,
                CopySource={"Bucket": self.aws_storage_bucket_name, "Key": object_name},
                Key=new_object_name,
            )
        except ClientError as e:
            log_exception(e)
            return None

        return response

    def upload_file(
        self,
        file_obj,
        object_name: str,
        content_type: str = None,
        extra_args: dict = {},
    ) -> bool:
        """Upload a file directly to S3"""
        if local_storage_enabled():
            try:
                target = local_storage_path(object_name)
                target.parent.mkdir(parents=True, exist_ok=True)
                if hasattr(file_obj, "seek"):
                    file_obj.seek(0)
                with open(target, "wb") as fh:
                    shutil.copyfileobj(file_obj, fh)
                return True
            except Exception as exc:
                log_exception(exc)
                return False
        try:
            if content_type:
                extra_args["ContentType"] = content_type

            self.s3_client.upload_fileobj(
                file_obj,
                self.aws_storage_bucket_name,
                object_name,
                ExtraArgs=extra_args,
            )
            return True
        except ClientError as e:
            log_exception(e)
            return False

    def delete_files(self, object_names):
        """Delete an S3 object"""
        if local_storage_enabled():
            try:
                for object_name in object_names:
                    target = local_storage_path(object_name)
                    if target.exists():
                        target.unlink()
                return True
            except Exception as exc:
                log_exception(exc)
                return False
        try:
            self.s3_client.delete_objects(
                Bucket=self.aws_storage_bucket_name,
                Delete={"Objects": [{"Key": object_name} for object_name in object_names]},
            )
            return True
        except ClientError as e:
            log_exception(e)
            return False
