"""Amazon S3 service for secure infrastructure issue image storage."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import boto3


def _sanitize_filename(filename: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9._-]", "_", filename or "issue.jpg")
    return clean[:80] or "issue.jpg"


class S3ImageService:
    """Handles encrypted uploads, downloads, and presigned URLs in Amazon S3."""

    def __init__(
        self,
        bucket_name: str,
        region_name: str = "us-east-1",
        presigned_expiry: int = 900,
        s3_client: Any | None = None,
    ) -> None:
        self.bucket_name = bucket_name
        self.region_name = region_name
        self.presigned_expiry = presigned_expiry
        self.client = s3_client or boto3.client("s3", region_name=region_name)

    def build_key(self, issue_id: str, filename: str) -> str:
        """Build a partitioned S3 object key for an issue image."""
        now = datetime.now(timezone.utc)
        safe_name = _sanitize_filename(filename)
        return f"incidents/{now:%Y}/{now:%m}/{issue_id}/{safe_name}"

    def upload_image(
        self,
        issue_id: str,
        image_bytes: bytes,
        filename: str = "issue.jpg",
        content_type: str = "image/jpeg",
    ) -> tuple[str, str]:
        """Upload image bytes to S3 with AES-256 encryption and return (key, presigned_url)."""
        key = self.build_key(issue_id, filename)
        self.client.put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=image_bytes,
            ContentType=content_type,
            ServerSideEncryption="AES256",
            Metadata={"issue_id": issue_id},
        )
        return key, self.create_presigned_view_url(key)

    def get_image_bytes(self, key: str) -> bytes:
        """Retrieve image bytes from S3."""
        response = self.client.get_object(Bucket=self.bucket_name, Key=key)
        return response["Body"].read()

    def create_presigned_upload_url(
        self,
        issue_id: str,
        filename: str = "issue.jpg",
        content_type: str = "image/jpeg",
    ) -> dict[str, Any]:
        """Generate a presigned PUT URL for direct client uploads to S3."""
        key = self.build_key(issue_id, filename)
        url = self.client.generate_presigned_url(
            ClientMethod="put_object",
            Params={
                "Bucket": self.bucket_name,
                "Key": key,
                "ContentType": content_type,
                "ServerSideEncryption": "AES256",
            },
            ExpiresIn=self.presigned_expiry,
        )
        return {
            "issue_id": issue_id,
            "s3_key": key,
            "upload_url": url,
            "expires_in": self.presigned_expiry,
        }

    def create_presigned_view_url(self, key: str) -> str:
        """Generate a time-limited presigned GET URL to view an image securely."""
        return self.client.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": self.bucket_name, "Key": key},
            ExpiresIn=self.presigned_expiry,
        )

