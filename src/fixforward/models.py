"""Domain models and enums for FixForward infrastructure issue management."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return utc_now().isoformat()


class Severity(str, Enum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class PriorityTier(str, Enum):
    P1 = "P1 - Critical"
    P2 = "P2 - High"
    P3 = "P3 - Medium"
    P4 = "P4 - Low"


class IssueStatus(str, Enum):
    REPORTED = "Reported"
    TRIAGED = "Triaged"
    FLAGGED = "Flagged"
    ASSIGNED = "Assigned"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    DUPLICATE = "Duplicate"
    REJECTED = "Rejected"


class TrustVerdict(str, Enum):
    VERIFIED = "Verified"
    NEEDS_REVIEW = "Needs Review"
    REJECTED = "Rejected"


class UserRole(str, Enum):
    CITIZEN = "citizen"
    ADMIN = "admin"


class IssueCategory(str, Enum):
    POTHOLE = "Pothole"
    DAMAGED_ROAD = "Damaged Road"
    OVERFLOWING_GARBAGE = "Overflowing Garbage Bin"
    BROKEN_STREETLIGHT = "Broken Streetlight"
    EXPOSED_WIRES = "Exposed Electrical Wires"
    WATER_LEAK = "Water Main / Drainage Issue"
    DAMAGED_SIDEWALK = "Damaged Sidewalk"
    OTHER = "Other Infrastructure Issue"


class Department(str, Enum):
    ROADS = "Roads & Highways"
    SANITATION = "Sanitation & Waste Management"
    ELECTRICAL = "Electrical & Street Lighting"
    WATER = "Water & Drainage"
    PUBLIC_WORKS = "Public Works & Safety"


class PublicAreaType(str, Enum):
    SCHOOL_ZONE = "school_zone"
    HOSPITAL_CORRIDOR = "hospital_corridor"
    MAIN_ARTERIAL = "main_arterial"
    TRANSIT_HUB = "transit_hub"
    COMMERCIAL = "commercial"
    RESIDENTIAL = "residential"
    PARK = "park"


class GeoLocation(BaseModel):
    """Location metadata for an infrastructure issue report."""

    address: str = Field(min_length=1, description="Street address or landmark")
    city_zone: str = Field(default="Central District", description="Ward, district, or zone")
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    public_area_type: PublicAreaType = Field(default=PublicAreaType.RESIDENTIAL)


class AIAnalysis(BaseModel):
    """Structured Gemini AI analysis of an uploaded infrastructure photograph."""

    issue_category: IssueCategory
    title: str
    summary: str
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0, default=0.85)
    potential_risks: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    department: Department
    urgency_factors: list[str] = Field(default_factory=list)
    public_impact_notes: str = ""
    keywords: list[str] = Field(default_factory=list)
    is_valid_infrastructure_issue: bool = True
    is_web_or_stock_image: bool = False
    rejection_reason: str = ""
    image_description_match: float = Field(ge=0.0, le=1.0, default=1.0)
    analysis_source: str = "gemini"
    model_name: str = "gemini-3.1-flash-lite-preview"


class VerificationResult(BaseModel):
    """Anti-spoofing, image authenticity, and geolocation trust evaluation."""

    verdict: TrustVerdict = TrustVerdict.VERIFIED
    trust_score: int = Field(ge=0, le=100, default=80)
    is_valid_infrastructure_issue: bool = True
    is_web_or_stock_image: bool = False
    has_camera_exif: bool = False
    geocode_verified: bool | None = None
    geocoded_display_name: str = ""
    image_description_match: float = Field(ge=0.0, le=1.0, default=1.0)
    exif_gps_present: bool = False
    gps_verified: bool = False
    exif_latitude: float | None = None
    exif_longitude: float | None = None
    exif_distance_meters: float | None = None
    image_sha256: str | None = None
    image_phash: str | None = None
    reused_image_issue_ids: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)


class DuplicateCandidate(BaseModel):
    """Candidate existing issue that may match a new report."""

    issue_id: str
    title: str
    similarity_score: float = Field(ge=0.0, le=1.0)
    distance_meters: float | None = None
    reason: str
    status: IssueStatus


class AuditEvent(BaseModel):
    """Audit trail entry for incident lifecycle transitions."""

    timestamp: str = Field(default_factory=utc_now_iso)
    actor: str = "system"
    action: str
    details: str = ""


class IssueCreateRequest(BaseModel):
    """Payload to submit a new infrastructure issue."""

    reporter_name: str = Field(default="Anonymous Citizen")
    reporter_contact: str = Field(default="")
    description: str = Field(default="", description="Citizen description of the issue")
    location: GeoLocation
    image_base64: str | None = Field(default=None, description="Base64-encoded image bytes")
    image_filename: str = Field(default="issue.jpg")
    image_content_type: str = Field(default="image/jpeg")
    s3_key: str | None = Field(default=None, description="Pre-uploaded S3 object key")
    auto_merge_duplicates: bool = Field(
        default=False,
        description="If true, automatically marks highly similar active reports as duplicates",
    )


class IssueUpdateRequest(BaseModel):
    """Admin payload to update status, assignment, or resolution notes."""

    status: IssueStatus | None = None
    assigned_department: Department | None = None
    assigned_to: str | None = None
    priority_override: int | None = Field(default=None, ge=0, le=100)
    resolution_notes: str | None = None
    actor: str = Field(default="admin")


class IssueMergeRequest(BaseModel):
    """Admin payload to mark an issue as a duplicate of another canonical issue."""

    canonical_issue_id: str
    actor: str = Field(default="admin")
    reason: str = Field(default="Merged duplicate report via admin review")


class IssueReport(BaseModel):
    """Complete persisted infrastructure issue record."""

    issue_id: str = Field(default_factory=lambda: f"FF-{uuid4().hex[:8].upper()}")
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
    reporter_name: str = "Anonymous Citizen"
    reporter_contact: str = ""
    description: str = ""
    location: GeoLocation
    image_key: str | None = None
    image_url: str | None = None
    ai_analysis: AIAnalysis
    priority_score: int = Field(ge=0, le=100)
    priority_tier: PriorityTier
    priority_rationale: list[str] = Field(default_factory=list)
    status: IssueStatus = IssueStatus.TRIAGED
    assigned_department: Department
    assigned_to: str = ""
    duplicate_of: str | None = None
    duplicate_count: int = Field(default=0, ge=0)
    related_report_ids: list[str] = Field(default_factory=list)
    potential_duplicates: list[DuplicateCandidate] = Field(default_factory=list)
    resolution_notes: str = ""
    verification: VerificationResult = Field(default_factory=VerificationResult)
    history: list[AuditEvent] = Field(default_factory=list)

    def to_storage_dict(self) -> dict[str, Any]:
        """Serialize cleanly to JSON-compatible dictionary."""
        return self.model_dump(mode="json")

