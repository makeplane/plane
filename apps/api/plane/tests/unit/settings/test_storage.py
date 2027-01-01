# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import os
from unittest.mock import Mock, patch
import pytest
from botocore.exceptions import ClientError
from django.core.files.uploadedfile import SimpleUploadedFile
from plane.settings.storage import S3Storage


@pytest.mark.unit
class TestS3StorageSignedURLExpiration:
    """Test the configurable signed URL expiration in S3Storage"""

    @patch.dict(os.environ, {}, clear=True)
    @patch("plane.settings.storage.boto3")
    def test_default_expiration_without_env_variable(self, mock_boto3):
        """Test that default expiration is 3600 seconds when env variable is not set"""
        # Mock the boto3 client
        mock_boto3.client.return_value = Mock()

        # Create S3Storage instance without SIGNED_URL_EXPIRATION env variable
        storage = S3Storage()

        # Assert default expiration is 3600
        assert storage.signed_url_expiration == 3600

    @patch.dict(os.environ, {"SIGNED_URL_EXPIRATION": "30"}, clear=True)
    @patch("plane.settings.storage.boto3")
    def test_custom_expiration_with_env_variable(self, mock_boto3):
        """Test that expiration is read from SIGNED_URL_EXPIRATION env variable"""
        # Mock the boto3 client
        mock_boto3.client.return_value = Mock()

        # Create S3Storage instance with SIGNED_URL_EXPIRATION=30
        storage = S3Storage()

        # Assert expiration is 30
        assert storage.signed_url_expiration == 30

    @patch.dict(os.environ, {"SIGNED_URL_EXPIRATION": "300"}, clear=True)
    @patch("plane.settings.storage.boto3")
    def test_custom_expiration_multiple_values(self, mock_boto3):
        """Test that expiration works with different custom values"""
        # Mock the boto3 client
        mock_boto3.client.return_value = Mock()

        # Create S3Storage instance with SIGNED_URL_EXPIRATION=300
        storage = S3Storage()

        # Assert expiration is 300
        assert storage.signed_url_expiration == 300

    @patch.dict(
        os.environ,
        {
            "AWS_ACCESS_KEY_ID": "test-key",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
            "AWS_S3_BUCKET_NAME": "test-bucket",
            "AWS_REGION": "us-east-1",
        },
        clear=True,
    )
    @patch("plane.settings.storage.boto3")
    def test_generate_presigned_post_uses_default_expiration(self, mock_boto3):
        """Test that generate_presigned_post uses the configured default expiration"""
        # Mock the boto3 client and its response
        mock_s3_client = Mock()
        mock_s3_client.generate_presigned_post.return_value = {
            "url": "https://test-url.com",
            "fields": {},
        }
        mock_boto3.client.return_value = mock_s3_client

        # Create S3Storage instance
        storage = S3Storage()

        # Call generate_presigned_post without explicit expiration
        storage.generate_presigned_post("test-object", "image/png", 1024)

        # Assert that the boto3 method was called with the default expiration (3600)
        mock_s3_client.generate_presigned_post.assert_called_once()
        call_kwargs = mock_s3_client.generate_presigned_post.call_args[1]
        assert call_kwargs["ExpiresIn"] == 3600

    @patch.dict(
        os.environ,
        {
            "AWS_ACCESS_KEY_ID": "test-key",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
            "AWS_S3_BUCKET_NAME": "test-bucket",
            "AWS_REGION": "us-east-1",
            "SIGNED_URL_EXPIRATION": "60",
        },
        clear=True,
    )
    @patch("plane.settings.storage.boto3")
    def test_generate_presigned_post_uses_custom_expiration(self, mock_boto3):
        """Test that generate_presigned_post uses custom expiration from env variable"""
        # Mock the boto3 client and its response
        mock_s3_client = Mock()
        mock_s3_client.generate_presigned_post.return_value = {
            "url": "https://test-url.com",
            "fields": {},
        }
        mock_boto3.client.return_value = mock_s3_client

        # Create S3Storage instance with SIGNED_URL_EXPIRATION=60
        storage = S3Storage()

        # Call generate_presigned_post without explicit expiration
        storage.generate_presigned_post("test-object", "image/png", 1024)

        # Assert that the boto3 method was called with custom expiration (60)
        mock_s3_client.generate_presigned_post.assert_called_once()
        call_kwargs = mock_s3_client.generate_presigned_post.call_args[1]
        assert call_kwargs["ExpiresIn"] == 60

    @patch.dict(
        os.environ,
        {
            "AWS_ACCESS_KEY_ID": "test-key",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
            "AWS_S3_BUCKET_NAME": "test-bucket",
            "AWS_REGION": "us-east-1",
        },
        clear=True,
    )
    @patch("plane.settings.storage.boto3")
    def test_generate_presigned_post_does_not_duplicate_bucket_or_key(self, mock_boto3):
        """boto3 auto-injects {bucket}/{key} when Bucket=/Key= are passed.

        Adding them again by hand pads the policy by ~80 bytes — a no-op on
        AWS S3, but enough to overflow stricter S3-compatible backends that
        cap the `policy` field at 1024 bytes and reject the upload with
        `MaxMessageLengthExceeded`.

        This is the regression test for that fix.
        """
        mock_s3_client = Mock()
        mock_s3_client.generate_presigned_post.return_value = {
            "url": "https://test-url.com",
            "fields": {},
        }
        mock_boto3.client.return_value = mock_s3_client
        storage = S3Storage()

        storage.generate_presigned_post("test-object", "image/png", 1024)

        kw = mock_s3_client.generate_presigned_post.call_args[1]
        # Bucket+Key must be passed as named args (boto3 derives conditions from them).
        assert kw["Bucket"] == "test-bucket"
        assert kw["Key"] == "test-object"
        # Conditions must NOT contain hand-rolled {"bucket": ...} or {"key": ...}.
        for cond in kw["Conditions"]:
            if isinstance(cond, dict):
                assert "bucket" not in cond, f"hand-rolled bucket condition: {cond}"
                assert "key" not in cond, f"hand-rolled key condition: {cond}"
        # Fields must NOT contain a hand-rolled `key` either (boto3 derives
        # it from Key= and adds it to the returned form fields itself).
        assert "key" not in kw["Fields"], f"hand-rolled key field: {kw['Fields']}"

    @patch.dict(
        os.environ,
        {
            "AWS_ACCESS_KEY_ID": "test-key",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
            "AWS_S3_BUCKET_NAME": "test-bucket",
            "AWS_REGION": "us-east-1",
        },
        clear=True,
    )
    @patch("plane.settings.storage.boto3")
    def test_generate_presigned_post_no_manual_starts_with_for_filename_placeholder(
        self, mock_boto3
    ):
        """Boto3 derives ["starts-with", "$key", <prefix>] itself when Key
        ends with the literal "${filename}". The wrapper must not add it
        again, or the policy carries duplicate starts-with entries.
        """
        mock_s3_client = Mock()
        mock_s3_client.generate_presigned_post.return_value = {
            "url": "https://test-url.com",
            "fields": {},
        }
        mock_boto3.client.return_value = mock_s3_client
        storage = S3Storage()

        storage.generate_presigned_post("uploads/${filename}", "image/png", 1024)

        kw = mock_s3_client.generate_presigned_post.call_args[1]
        # Key is forwarded as-is; boto3 will see the placeholder and inject
        # the starts-with condition itself.
        assert kw["Key"] == "uploads/${filename}"
        # Conditions must NOT contain a hand-rolled starts-with.
        for cond in kw["Conditions"]:
            if isinstance(cond, list) and cond and cond[0] == "starts-with":
                raise AssertionError(
                    f"hand-rolled starts-with leaked into Conditions: {cond}"
                )

    @patch.dict(
        os.environ,
        {
            "AWS_ACCESS_KEY_ID": "test-key",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
            "AWS_S3_BUCKET_NAME": "test-bucket",
            "AWS_REGION": "us-east-1",
        },
        clear=True,
    )
    @patch("plane.settings.storage.boto3")
    def test_generate_presigned_url_uses_default_expiration(self, mock_boto3):
        """Test that generate_presigned_url uses the configured default expiration"""
        # Mock the boto3 client and its response
        mock_s3_client = Mock()
        mock_s3_client.generate_presigned_url.return_value = "https://test-url.com"
        mock_boto3.client.return_value = mock_s3_client

        # Create S3Storage instance
        storage = S3Storage()

        # Call generate_presigned_url without explicit expiration
        storage.generate_presigned_url("test-object")

        # Assert that the boto3 method was called with the default expiration (3600)
        mock_s3_client.generate_presigned_url.assert_called_once()
        call_kwargs = mock_s3_client.generate_presigned_url.call_args[1]
        assert call_kwargs["ExpiresIn"] == 3600

    @patch.dict(
        os.environ,
        {
            "AWS_ACCESS_KEY_ID": "test-key",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
            "AWS_S3_BUCKET_NAME": "test-bucket",
            "AWS_REGION": "us-east-1",
            "SIGNED_URL_EXPIRATION": "30",
        },
        clear=True,
    )
    @patch("plane.settings.storage.boto3")
    def test_generate_presigned_url_uses_custom_expiration(self, mock_boto3):
        """Test that generate_presigned_url uses custom expiration from env variable"""
        # Mock the boto3 client and its response
        mock_s3_client = Mock()
        mock_s3_client.generate_presigned_url.return_value = "https://test-url.com"
        mock_boto3.client.return_value = mock_s3_client

        # Create S3Storage instance with SIGNED_URL_EXPIRATION=30
        storage = S3Storage()

        # Call generate_presigned_url without explicit expiration
        storage.generate_presigned_url("test-object")

        # Assert that the boto3 method was called with custom expiration (30)
        mock_s3_client.generate_presigned_url.assert_called_once()
        call_kwargs = mock_s3_client.generate_presigned_url.call_args[1]
        assert call_kwargs["ExpiresIn"] == 30

    @patch.dict(
        os.environ,
        {
            "AWS_ACCESS_KEY_ID": "test-key",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
            "AWS_S3_BUCKET_NAME": "test-bucket",
            "AWS_REGION": "us-east-1",
            "SIGNED_URL_EXPIRATION": "30",
        },
        clear=True,
    )
    @patch("plane.settings.storage.boto3")
    def test_explicit_expiration_overrides_default(self, mock_boto3):
        """Test that explicit expiration parameter overrides the default"""
        # Mock the boto3 client and its response
        mock_s3_client = Mock()
        mock_s3_client.generate_presigned_url.return_value = "https://test-url.com"
        mock_boto3.client.return_value = mock_s3_client

        # Create S3Storage instance with SIGNED_URL_EXPIRATION=30
        storage = S3Storage()

        # Call generate_presigned_url with explicit expiration=120
        storage.generate_presigned_url("test-object", expiration=120)

        # Assert that the boto3 method was called with explicit expiration (120)
        mock_s3_client.generate_presigned_url.assert_called_once()
        call_kwargs = mock_s3_client.generate_presigned_url.call_args[1]
        assert call_kwargs["ExpiresIn"] == 120


@pytest.mark.unit
class TestS3StorageDefaultStorage:
    """S3Storage is STORAGES["default"]; FileField saves go through S3Boto3Storage._save.

    ``__init__`` never called ``super().__init__()``, so ``location`` was missing and
    every direct file upload raised ``AttributeError: 'S3Storage' object has no
    attribute 'location'``.
    """

    @patch("plane.settings.storage.boto3")
    def test_base_storage_attributes_are_initialised(self, mock_boto3):
        mock_boto3.client.return_value = Mock()

        storage = S3Storage()

        assert storage.location == ""
        assert storage._normalize_name("ws/file.png") == "ws/file.png"

    @patch("plane.settings.storage.boto3")
    def test_filefield_uploads_carry_no_acl(self, mock_boto3, settings):
        """No ACL is sent, even when the AWS_DEFAULT_ACL setting names one."""
        settings.AWS_DEFAULT_ACL = "public-read"

        storage = S3Storage()
        upload = SimpleUploadedFile("a.png", b"x", content_type="image/png")

        assert storage.default_acl is None
        assert "ACL" not in storage._get_write_parameters("ws/a.png", upload)


@pytest.mark.unit
class TestS3StorageObjectMetadata:
    """``get_object_metadata`` returns None for a missing object without reporting it."""

    @pytest.mark.parametrize("code, logged", [("404", False), ("NoSuchKey", False), ("403", True)])
    @patch("plane.settings.storage.log_exception")
    @patch("plane.settings.storage.boto3")
    def test_missing_object_is_not_logged(self, mock_boto3, mock_log, code, logged):
        client = Mock()
        client.head_object.side_effect = ClientError({"Error": {"Code": code}}, "HeadObject")
        mock_boto3.client.return_value = client

        assert S3Storage().get_object_metadata("ws/missing.png") is None
        assert mock_log.called is logged


@pytest.mark.unit
class TestS3StorageDeleteFiles:
    """delete_files returns the names that are gone, so a caller can keep the rest."""

    @staticmethod
    def _error(operation, code="NotImplemented"):
        return ClientError({"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": 501}}, operation)

    @patch("plane.settings.storage.boto3")
    def test_every_name_is_returned_when_all_are_deleted(self, mock_boto3):
        client = mock_boto3.client.return_value
        client.delete_objects.return_value = {"Deleted": [{"Key": "a"}, {"Key": "b"}]}

        assert S3Storage().delete_files(["a", "b"]) == ["a", "b"]
        client.delete_object.assert_not_called()

    @patch("plane.settings.storage.log_exception")
    @patch("plane.settings.storage.boto3")
    def test_a_name_reported_in_errors_is_left_out_and_logged(self, mock_boto3, mock_log):
        mock_boto3.client.return_value.delete_objects.return_value = {
            "Deleted": [{"Key": "a"}],
            "Errors": [{"Key": "b", "Code": "AccessDenied", "Message": "Access Denied"}],
        }

        assert S3Storage().delete_files(["a", "b"]) == ["a"]
        assert "AccessDenied" in str(mock_log.call_args.args[0])

    @patch("plane.settings.storage.log_exception")
    @patch("plane.settings.storage.boto3")
    def test_refused_bulk_delete_stops_at_the_first_refused_single_delete(self, mock_boto3, mock_log):
        client = mock_boto3.client.return_value
        client.delete_objects.side_effect = self._error("DeleteObjects")
        client.delete_object.side_effect = [{}, self._error("DeleteObject", "SlowDown"), {}]

        assert S3Storage().delete_files(["a", "b", "c"]) == ["a"]
        assert client.delete_object.call_count == 2
