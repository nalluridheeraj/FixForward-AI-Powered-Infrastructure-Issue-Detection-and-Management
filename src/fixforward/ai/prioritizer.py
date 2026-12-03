"""Priority scoring and maintenance department routing."""

from __future__ import annotations

from fixforward.models import (
    AIAnalysis,
    Department,
    GeoLocation,
    IssueCategory,
    PriorityTier,
    PublicAreaType,
    Severity,
)

_SEVERITY_WEIGHTS: dict[Severity, int] = {
    Severity.CRITICAL: 55,
    Severity.HIGH: 40,
    Severity.MEDIUM: 24,
    Severity.LOW: 10,
}

_CATEGORY_HAZARD_WEIGHTS: dict[IssueCategory, int] = {
    IssueCategory.EXPOSED_WIRES: 20,
    IssueCategory.WATER_LEAK: 13,
    IssueCategory.BROKEN_STREETLIGHT: 11,
    IssueCategory.DAMAGED_ROAD: 11,
    IssueCategory.POTHOLE: 10,
    IssueCategory.DAMAGED_SIDEWALK: 7,
    IssueCategory.OVERFLOWING_GARBAGE: 6,
    IssueCategory.OTHER: 5,
}

_AREA_IMPACT_WEIGHTS: dict[PublicAreaType, int] = {
    PublicAreaType.SCHOOL_ZONE: 18,
    PublicAreaType.HOSPITAL_CORRIDOR: 18,
    PublicAreaType.TRANSIT_HUB: 14,
    PublicAreaType.MAIN_ARTERIAL: 12,
    PublicAreaType.COMMERCIAL: 8,
    PublicAreaType.PARK: 6,
    PublicAreaType.RESIDENTIAL: 4,
}

_DEPARTMENT_MAP: dict[IssueCategory, Department] = {
    IssueCategory.POTHOLE: Department.ROADS,
    IssueCategory.DAMAGED_ROAD: Department.ROADS,
    IssueCategory.OVERFLOWING_GARBAGE: Department.SANITATION,
    IssueCategory.BROKEN_STREETLIGHT: Department.ELECTRICAL,
    IssueCategory.EXPOSED_WIRES: Department.ELECTRICAL,
    IssueCategory.WATER_LEAK: Department.WATER,
    IssueCategory.DAMAGED_SIDEWALK: Department.PUBLIC_WORKS,
    IssueCategory.OTHER: Department.PUBLIC_WORKS,
}


def default_department_for_category(category: IssueCategory) -> Department:
    """Return canonical maintenance department for a given issue category."""
    return _DEPARTMENT_MAP.get(category, Department.PUBLIC_WORKS)


def tier_for_score(score: int) -> PriorityTier:
    """Map numeric 0-100 priority score into P1-P4 SLA tier."""
    if score >= 80:
        return PriorityTier.P1
    if score >= 60:
        return PriorityTier.P2
    if score >= 38:
        return PriorityTier.P3
    return PriorityTier.P4


def calculate_priority(
    analysis: AIAnalysis,
    location: GeoLocation,
    duplicate_count: int = 0,
) -> tuple[int, PriorityTier, list[str]]:
    """Compute a transparent 0-100 priority score, tier, and human-readable rationale."""
    sev_pts = _SEVERITY_WEIGHTS[analysis.severity]
    cat_pts = _CATEGORY_HAZARD_WEIGHTS[analysis.issue_category]
    area_pts = _AREA_IMPACT_WEIGHTS[location.public_area_type]
    urgency_pts = min(len(analysis.urgency_factors) * 3, 9)
    dup_pts = min(duplicate_count * 4, 12)

    raw_score = sev_pts + cat_pts + area_pts + urgency_pts + dup_pts
    score = max(1, min(100, raw_score))
    tier = tier_for_score(score)

    rationale = [
        f"Severity ({analysis.severity.value}): +{sev_pts}",
        f"Hazard type ({analysis.issue_category.value}): +{cat_pts}",
        f"Public impact ({location.public_area_type.value.replace('_', ' ')}): +{area_pts}",
    ]
    if urgency_pts:
        rationale.append(f"AI urgency indicators ({len(analysis.urgency_factors)}): +{urgency_pts}")
    if dup_pts:
        rationale.append(f"Corroborating duplicate reports ({duplicate_count}): +{dup_pts}")

    return score, tier, rationale

