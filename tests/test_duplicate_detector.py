"""Tests for geospatial + NLP duplicate detection."""

from fixforward.ai.duplicate_detector import DuplicateDetector, haversine_meters
from fixforward.models import (
    AIAnalysis,
    Department,
    GeoLocation,
    IssueCategory,
    IssueReport,
    IssueStatus,
    PriorityTier,
    Severity,
)


def _make_issue(
    issue_id: str,
    category: IssueCategory,
    address: str,
    lat: float,
    lon: float,
    desc: str,
    status: IssueStatus = IssueStatus.TRIAGED,
) -> IssueReport:
    return IssueReport(
        issue_id=issue_id,
        description=desc,
        location=GeoLocation(address=address, city_zone="Downtown", latitude=lat, longitude=lon),
        ai_analysis=AIAnalysis(
            issue_category=category,
            title=f"{category.value} at {address}",
            summary=desc,
            severity=Severity.HIGH,
            department=Department.ROADS,
            keywords=["pothole", "crosswalk", "market"],
        ),
        priority_score=72,
        priority_tier=PriorityTier.P2,
        status=status,
        assigned_department=Department.ROADS,
    )


def test_haversine_distance_sanity() -> None:
    # Identical coordinates => 0m; ~0.001 deg lat => ~111m
    assert haversine_meters(37.7749, -122.4194, 37.7749, -122.4194) == 0.0
    dist = haversine_meters(37.7749, -122.4194, 37.7759, -122.4194)
    assert 105.0 <= dist <= 120.0


def test_duplicate_detector_matches_nearby_similar_issue_and_ignores_resolved() -> None:
    detector = DuplicateDetector(radius_meters=150.0, similarity_threshold=0.60)
    existing_open = _make_issue(
        "FF-OPEN01",
        IssueCategory.POTHOLE,
        "500 Market St crosswalk",
        37.78970,
        -122.40140,
        "Deep pothole near bus crosswalk on Market St",
    )
    existing_resolved = _make_issue(
        "FF-RES001",
        IssueCategory.POTHOLE,
        "500 Market St crosswalk",
        37.78971,
        -122.40141,
        "Deep pothole near bus crosswalk on Market St",
        status=IssueStatus.RESOLVED,
    )
    far_issue = _make_issue(
        "FF-FAR001",
        IssueCategory.POTHOLE,
        "9900 Sunset Blvd",
        37.75000,
        -122.50000,
        "Pothole far away",
    )

    new_analysis = AIAnalysis(
        issue_category=IssueCategory.POTHOLE,
        title="Pothole at 500 Market St crosswalk",
        summary="Large pothole by the crosswalk on Market St",
        severity=Severity.HIGH,
        department=Department.ROADS,
        keywords=["pothole", "crosswalk", "market"],
    )
    candidates = detector.find_duplicates(
        new_description="Large pothole near the Market St bus crosswalk",
        new_location=GeoLocation(
            address="502 Market St crosswalk",
            city_zone="Downtown",
            latitude=37.78985,
            longitude=-122.40142,
        ),
        new_analysis=new_analysis,
        existing_issues=[existing_open, existing_resolved, far_issue],
    )

    assert len(candidates) == 1
    assert candidates[0].issue_id == "FF-OPEN01"
    assert candidates[0].similarity_score >= 0.60
    assert candidates[0].distance_meters is not None and candidates[0].distance_meters < 50.0

