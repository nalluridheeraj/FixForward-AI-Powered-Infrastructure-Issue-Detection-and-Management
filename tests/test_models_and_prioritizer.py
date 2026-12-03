"""Tests for domain models and priority scoring logic."""

from fixforward.ai.prioritizer import calculate_priority, default_department_for_category, tier_for_score
from fixforward.models import (
    AIAnalysis,
    Department,
    GeoLocation,
    IssueCategory,
    PriorityTier,
    PublicAreaType,
    Severity,
)


def test_priority_scoring_critical_exposed_wires_in_school_zone() -> None:
    analysis = AIAnalysis(
        issue_category=IssueCategory.EXPOSED_WIRES,
        title="Exposed live wires near crosswalk",
        summary="Hanging electrical cables over sidewalk",
        severity=Severity.CRITICAL,
        confidence=0.95,
        potential_risks=["Electrocution hazard"],
        recommended_actions=["De-energize circuit and cordon off area"],
        department=Department.ELECTRICAL,
        urgency_factors=["Near school crosswalk", "Wet pavement"],
    )
    loc = GeoLocation(
        address="412 Oakridge Ave",
        city_zone="North Ward",
        public_area_type=PublicAreaType.SCHOOL_ZONE,
    )
    score, tier, rationale = calculate_priority(analysis, loc, duplicate_count=2)

    assert score >= 90
    assert tier == PriorityTier.P1
    assert any("Severity (Critical)" in r for r in rationale)
    assert any("Corroborating duplicate reports (2)" in r for r in rationale)


def test_priority_scoring_low_garbage_residential() -> None:
    analysis = AIAnalysis(
        issue_category=IssueCategory.OVERFLOWING_GARBAGE,
        title="Full trash bin",
        summary="Bin near curb is full",
        severity=Severity.LOW,
        department=Department.SANITATION,
    )
    loc = GeoLocation(
        address="15 Elm St",
        public_area_type=PublicAreaType.RESIDENTIAL,
    )
    score, tier, _ = calculate_priority(analysis, loc, duplicate_count=0)

    assert score == 20
    assert tier == PriorityTier.P4


def test_default_department_mapping_and_tiers() -> None:
    assert default_department_for_category(IssueCategory.POTHOLE) == Department.ROADS
    assert default_department_for_category(IssueCategory.BROKEN_STREETLIGHT) == Department.ELECTRICAL
    assert default_department_for_category(IssueCategory.OVERFLOWING_GARBAGE) == Department.SANITATION
    assert default_department_for_category(IssueCategory.WATER_LEAK) == Department.WATER
    assert tier_for_score(80) == PriorityTier.P1
    assert tier_for_score(65) == PriorityTier.P2
    assert tier_for_score(40) == PriorityTier.P3
    assert tier_for_score(20) == PriorityTier.P4

