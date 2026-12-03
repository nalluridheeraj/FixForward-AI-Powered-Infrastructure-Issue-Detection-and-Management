"""Tests for anti-spoofing, random-image rejection, EXIF GPS mismatch, and image reuse."""

from __future__ import annotations

import base64
import io
import json
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from fixforward.ai.duplicate_detector import DuplicateDetector
from fixforward.ai.gemini_analyzer import GeminiIssueAnalyzer
from fixforward.ai.verifier import GeocodeLookup, InvalidImageError, inspect_image
from fixforward.api.lambda_handler import handle_request
from fixforward.models import (
    GeoLocation,
    IssueCreateRequest,
    IssueStatus,
    IssueUpdateRequest,
    PublicAreaType,
    TrustVerdict,
    UserRole,
)
from fixforward.services.issue_service import IssueService
from fixforward.storage.local_store import LocalImageStore, LocalIssueRepository


def _patterned_jpeg_bytes(seed_color: tuple[int, int, int] = (40, 120, 200)) -> bytes:
    """Generate a non-uniform synthetic JPEG image (non-blank for perceptual hash)."""
    img = Image.new("RGB", (64, 64), color=seed_color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([8, 8, 56, 30], fill=(220, 180, 50))
    draw.ellipse([20, 24, 48, 56], fill=(30, 30, 30))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _jpeg_with_exif_gps(lat: float, lon: float) -> bytes:
    """Create a JPEG containing standard EXIF GPS coordinates."""
    img = Image.new("RGB", (64, 64), color=(100, 140, 90))
    draw = ImageDraw.Draw(img)
    draw.line([(0, 0), (63, 63)], fill=(250, 250, 250), width=4)

    def _to_dms(val: float):
        v = abs(val)
        d = int(v)
        m_float = (v - d) * 60
        m = int(m_float)
        s = round((m_float - m) * 60 * 100)
        return (Fraction(d), Fraction(m), Fraction(s, 100))

    exif = Image.Exif()
    gps_ifd = {
        1: "N" if lat >= 0 else "S",
        2: _to_dms(lat),
        3: "E" if lon >= 0 else "W",
        4: _to_dms(lon),
    }
    exif[34853] = gps_ifd

    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


class _FakeGeminiModels:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def generate_content(self, **kwargs):
        return SimpleNamespace(text=json.dumps(self._payload))


class _FakeGeminiClient:
    def __init__(self, payload: dict) -> None:
        self.models = _FakeGeminiModels(payload)


def test_random_non_image_bytes_rejected(local_service: IssueService) -> None:
    garbage_b64 = base64.b64encode(b"not-an-image-random-payload").decode("utf-8")
    req = IssueCreateRequest(
        description="Exposed wires",
        location=GeoLocation(address="100 Main St"),
        image_base64=garbage_b64,
        image_filename="attack.jpg",
    )
    with pytest.raises(InvalidImageError):
        local_service.create_issue(req)


def test_gemini_rejects_unrelated_random_photo_with_422(tmp_path: Path) -> None:
    fake_payload = {
        "issue_category": "Other Infrastructure Issue",
        "title": "Indoor desk / coffee mug photo",
        "summary": "Image shows an indoor desk rather than any public infrastructure hazard.",
        "severity": "Low",
        "confidence": 0.96,
        "potential_risks": ["None observed"],
        "recommended_actions": ["Reject non-infrastructure submission"],
        "department": "Public Works & Safety",
        "urgency_factors": [],
        "public_impact_notes": "Not a public infrastructure issue",
        "keywords": ["indoor", "desk"],
        "is_valid_infrastructure_issue": False,
        "rejection_reason": (
            "Uploaded photo shows an indoor desk/mug, not a public infrastructure issue."
        ),
        "image_description_match": 0.05,
    }
    analyzer = GeminiIssueAnalyzer(client=_FakeGeminiClient(fake_payload))
    service = IssueService(
        repository=LocalIssueRepository(tmp_path),
        image_store=LocalImageStore(tmp_path),
        analyzer=analyzer,
        duplicate_detector=DuplicateDetector(),
    )

    img_b64 = base64.b64encode(_patterned_jpeg_bytes()).decode("utf-8")
    payload = {
        "description": "CRITICAL LIVE EXPOSED WIRES AT SCHOOL!!!",
        "location": {
            "address": "412 Oakridge Ave",
            "public_area_type": "school_zone",
            "latitude": 37.7815,
            "longitude": -122.4112,
        },
        "image_base64": img_b64,
        "image_filename": "coffee_mug.jpg",
    }
    resp = handle_request(
        {"httpMethod": "POST", "path": "/issues", "body": json.dumps(payload)},
        service,
    )
    assert resp["statusCode"] == 422
    assert "indoor desk" in json.loads(resp["body"])["error"].lower()
    # Ensure nothing was persisted to repository
    assert service.list_issues() == []


def test_exif_gps_mismatch_quarantines_and_caps_priority(local_service: IssueService) -> None:
    # Photo actually taken in New York (40.7128, -74.0060),
    # attacker claims it's at a San Francisco school zone (37.7815, -122.4112)
    spoofed_bytes = _jpeg_with_exif_gps(40.7128, -74.0060)
    forensics = inspect_image(spoofed_bytes)
    assert forensics.exif_lat is not None and abs(forensics.exif_lat - 40.7128) < 0.01

    issue = local_service.create_issue(
        IssueCreateRequest(
            description="Exposed electrical wires near school crosswalk",
            location=GeoLocation(
                address="412 Oakridge Ave",
                city_zone="North Ward",
                latitude=37.7815,
                longitude=-122.4112,
                public_area_type=PublicAreaType.SCHOOL_ZONE,
            ),
            image_base64=base64.b64encode(spoofed_bytes).decode("utf-8"),
            image_filename="wires.jpg",
        )
    )

    assert issue.status == IssueStatus.FLAGGED
    assert issue.verification.verdict == TrustVerdict.NEEDS_REVIEW
    assert issue.verification.exif_distance_meters is not None
    assert issue.verification.exif_distance_meters > 1_000_000
    assert issue.priority_score <= 35

    # Admin verifies & releases -> restores full AI priority
    released = local_service.update_issue(
        issue.issue_id,
        IssueUpdateRequest(status=IssueStatus.TRIAGED, actor="admin"),
        role=UserRole.ADMIN,
    )
    assert released.status == IssueStatus.TRIAGED
    assert released.priority_score >= 85
    assert released.verification.verdict == TrustVerdict.VERIFIED


def test_cross_location_image_reuse_flags_report(local_service: IssueService) -> None:
    img_b64 = base64.b64encode(_patterned_jpeg_bytes()).decode("utf-8")

    first = local_service.create_issue(
        IssueCreateRequest(
            description="Deep pothole at Market St",
            location=GeoLocation(
                address="500 Market St",
                latitude=37.7897,
                longitude=-122.4014,
                public_area_type=PublicAreaType.TRANSIT_HUB,
            ),
            image_base64=img_b64,
            image_filename="pothole.jpg",
        )
    )
    assert first.status == IssueStatus.TRIAGED

    # Attacker reuses exact same photo at a completely different random address 5km away
    reused = local_service.create_issue(
        IssueCreateRequest(
            description="Deep pothole at Golden Gate Park",
            location=GeoLocation(
                address="9900 Sunset Blvd",
                latitude=37.7400,
                longitude=-122.4900,
                public_area_type=PublicAreaType.SCHOOL_ZONE,
            ),
            image_base64=img_b64,
            image_filename="pothole_copy.jpg",
        )
    )

    assert reused.status == IssueStatus.FLAGGED
    assert first.issue_id in reused.verification.reused_image_issue_ids
    assert reused.priority_score <= 35


def test_matching_exif_gps_marks_gps_verified(local_service: IssueService) -> None:
    valid_bytes = _jpeg_with_exif_gps(37.78152, -122.41121)
    issue = local_service.create_issue(
        IssueCreateRequest(
            description="Broken streetlight near Oakridge school",
            location=GeoLocation(
                address="412 Oakridge Ave",
                latitude=37.78150,
                longitude=-122.41120,
                public_area_type=PublicAreaType.SCHOOL_ZONE,
            ),
            image_base64=base64.b64encode(valid_bytes).decode("utf-8"),
            image_filename="streetlight.jpg",
        )
    )

    assert issue.status == IssueStatus.TRIAGED
    assert issue.verification.verdict == TrustVerdict.VERIFIED
    assert issue.verification.gps_verified is True
    assert issue.verification.trust_score >= 90


def test_strict_mode_rejects_downloaded_image_without_camera_or_gps_exif(
    tmp_path: Path,
) -> None:
    strict_service = IssueService(
        repository=LocalIssueRepository(tmp_path),
        image_store=LocalImageStore(tmp_path),
        analyzer=GeminiIssueAnalyzer(api_key=""),
        duplicate_detector=DuplicateDetector(),
        strict_origin_verification=True,
        verify_location_with_geocoder=False,
    )
    # Downloaded Google pothole image has zero EXIF metadata
    downloaded_b64 = base64.b64encode(_patterned_jpeg_bytes()).decode("utf-8")
    req = IssueCreateRequest(
        description="Pothole on main road",
        location=GeoLocation(address="100 Main St", city_zone="Chicago"),
        image_base64=downloaded_b64,
        image_filename="google_pothole.jpg",
    )

    with pytest.raises(ValueError, match="camera & GPS EXIF metadata"):
        strict_service.create_issue(req)
    assert strict_service.list_issues() == []


def test_strict_mode_rejects_fake_random_city_via_geocoder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "fixforward.services.issue_service.geocode_location",
        lambda address, city_zone="": GeocodeLookup(found=False),
    )
    strict_service = IssueService(
        repository=LocalIssueRepository(tmp_path),
        image_store=LocalImageStore(tmp_path),
        analyzer=GeminiIssueAnalyzer(api_key=""),
        duplicate_detector=DuplicateDetector(),
        strict_origin_verification=True,
        verify_location_with_geocoder=True,
    )
    valid_cam_b64 = base64.b64encode(_jpeg_with_exif_gps(28.6139, 77.2090)).decode("utf-8")
    req = IssueCreateRequest(
        description="Deep pothole on street",
        location=GeoLocation(address="123 Random Rd", city_zone="XyzFakeCity999"),
        image_base64=valid_cam_b64,
        image_filename="pothole.jpg",
    )

    with pytest.raises(ValueError, match="Location verification failed"):
        strict_service.create_issue(req)
    assert strict_service.list_issues() == []


def test_strict_mode_accepts_camera_gps_photo_with_verified_geocode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "fixforward.services.issue_service.geocode_location",
        lambda address, city_zone="": GeocodeLookup(
            found=True,
            latitude=28.6139,
            longitude=77.2090,
            display_name="Connaught Place, New Delhi, India",
        ),
    )
    strict_service = IssueService(
        repository=LocalIssueRepository(tmp_path),
        image_store=LocalImageStore(tmp_path),
        analyzer=GeminiIssueAnalyzer(api_key=""),
        duplicate_detector=DuplicateDetector(),
        strict_origin_verification=True,
        verify_location_with_geocoder=True,
    )
    valid_cam_b64 = base64.b64encode(_jpeg_with_exif_gps(28.6140, 77.2091)).decode("utf-8")
    issue = strict_service.create_issue(
        IssueCreateRequest(
            description="Deep pothole near outer circle",
            location=GeoLocation(address="Connaught Place", city_zone="New Delhi"),
            image_base64=valid_cam_b64,
            image_filename="pothole.jpg",
        )
    )

    assert issue.status == IssueStatus.TRIAGED
    assert issue.verification.verdict == TrustVerdict.VERIFIED
    assert issue.verification.geocode_verified is True
    assert issue.verification.gps_verified is True
    assert issue.location.latitude == 28.6139
