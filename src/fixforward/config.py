"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for FixForward."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    storage_mode: Literal["local", "aws", "api"] = Field(
        default="local",
        validation_alias="FIXFORWARD_STORAGE_MODE",
    )
    local_data_dir: Path = Field(
        default=Path("data/local_store"),
        validation_alias="FIXFORWARD_LOCAL_DATA_DIR",
    )

    # Google Gemini API
    gemini_api_key: str = Field(default="", validation_alias="GEMINI_API_KEY")
    gemini_model: str = Field(
        default="gemini-3.1-flash-lite-preview",
        validation_alias="GEMINI_MODEL",
    )

    # AWS Configuration
    aws_region: str = Field(default="us-east-1", validation_alias="AWS_REGION")
    s3_bucket: str = Field(
        default="fixforward-issue-images",
        validation_alias="FIXFORWARD_S3_BUCKET",
    )
    dynamodb_table: str = Field(
        default="fixforward-issues",
        validation_alias="FIXFORWARD_DYNAMODB_TABLE",
    )
    presigned_url_expiry: int = Field(
        default=900,
        validation_alias="FIXFORWARD_PRESIGNED_URL_EXPIRY",
    )

    # API Gateway Client Configuration
    api_base_url: str = Field(default="", validation_alias="FIXFORWARD_API_BASE_URL")
    api_key: str = Field(default="", validation_alias="FIXFORWARD_API_KEY")

    # Duplicate Detection
    duplicate_radius_meters: float = Field(
        default=150.0,
        validation_alias="FIXFORWARD_DUPLICATE_RADIUS_METERS",
    )
    duplicate_similarity_threshold: float = Field(
        default=0.65,
        validation_alias="FIXFORWARD_DUPLICATE_SIMILARITY_THRESHOLD",
    )

    # Anti-Spoofing & Verification
    reject_invalid_images: bool = Field(
        default=True,
        validation_alias="FIXFORWARD_REJECT_INVALID_IMAGES",
    )
    strict_origin_verification: bool = Field(
        default=True,
        validation_alias="FIXFORWARD_STRICT_ORIGIN_VERIFICATION",
    )
    verify_location_with_geocoder: bool = Field(
        default=True,
        validation_alias="FIXFORWARD_VERIFY_LOCATION_WITH_GEOCODER",
    )
    exif_verified_radius_meters: float = Field(
        default=250.0,
        validation_alias="FIXFORWARD_EXIF_VERIFIED_RADIUS_METERS",
    )
    exif_mismatch_threshold_meters: float = Field(
        default=1000.0,
        validation_alias="FIXFORWARD_EXIF_MISMATCH_THRESHOLD_METERS",
    )

    # RBAC Authentication
    admin_passcode: str = Field(
        default="fixforward-admin",
        validation_alias="FIXFORWARD_ADMIN_PASSCODE",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()

