"""Tests for GeminiIssueAnalyzer (mocked live SDK and offline fallback)."""

from __future__ import annotations

import json
from types import SimpleNamespace

from fixforward.ai.gemini_analyzer import GeminiIssueAnalyzer
from fixforward.models import Department, GeoLocation, IssueCategory, PublicAreaType, Severity


class _FakeModels:
    def __init__(self, payload: dict) -> None:
        self._payload = payload
        self.calls: list[dict] = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(text=json.dumps(self._payload))


class _FakeGeminiClient:
    def __init__(self, payload: dict) -> None:
        self.models = _FakeModels(payload)


def test_gemini_live_structured_analysis(sample_image_bytes: bytes) -> None:
    payload = {
        "issue_category": "Pothole",
        "title": "Deep asphalt pothole on Pine Street",
        "summary": "Large jagged pothole in the right lane posing tire and swerve risks.",
        "severity": "High",
        "confidence": 0.94,
        "potential_risks": ["Vehicle tire blowout", "Sudden lane-swerve collision"],
        "recommended_actions": ["Place hazard cones", "Patch with hot-mix asphalt"],
        "department": "Roads & Highways",
        "urgency_factors": ["High-speed arterial lane"],
        "public_impact_notes": "Impacts hospital corridor traffic",
        "keywords": ["pothole", "pine", "asphalt"],
    }
    fake_client = _FakeGeminiClient(payload)
    analyzer = GeminiIssueAnalyzer(model_name="gemini-2.5-flash", client=fake_client)

    assert analyzer.is_live_enabled
    result = analyzer.analyze_issue(
        description="Big pothole outside hospital",
        location=GeoLocation(
            address="900 Pine St",
            city_zone="Medical District",
            public_area_type=PublicAreaType.HOSPITAL_CORRIDOR,
        ),
        image_bytes=sample_image_bytes,
        mime_type="image/jpeg",
    )

    assert result.issue_category == IssueCategory.POTHOLE
    assert result.severity == Severity.HIGH
    assert result.department == Department.ROADS
    assert result.analysis_source == "gemini"
    assert len(fake_client.models.calls) == 1
    assert len(fake_client.models.calls[0]["contents"]) == 2  # prompt + image Part


def test_fallback_heuristic_classifies_common_issues(sample_image_bytes: bytes) -> None:
    analyzer = GeminiIssueAnalyzer(api_key="")
    assert not analyzer.is_live_enabled

    wires = analyzer.analyze_issue(
        description="Exposed electrical wires sparking near school gate",
        location=GeoLocation(address="10 School Rd", public_area_type=PublicAreaType.SCHOOL_ZONE),
        image_bytes=sample_image_bytes,
    )
    assert wires.issue_category == IssueCategory.EXPOSED_WIRES
    assert wires.severity == Severity.CRITICAL
    assert wires.department == Department.ELECTRICAL
    assert wires.analysis_source == "fallback_heuristic"

    garbage = analyzer.analyze_issue(
        description="Overflowing garbage bin at the corner",
        location=GeoLocation(address="55 Park Blvd"),
    )
    assert garbage.issue_category == IssueCategory.OVERFLOWING_GARBAGE
    assert garbage.department == Department.SANITATION

