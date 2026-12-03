"""Duplicate incident detection combining geospatial proximity, lexical similarity, and Gemini NLP."""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING

from fixforward.models import (
    AIAnalysis,
    DuplicateCandidate,
    GeoLocation,
    IssueReport,
    IssueStatus,
)

if TYPE_CHECKING:
    from fixforward.ai.gemini_analyzer import GeminiIssueAnalyzer

_STOPWORDS = {
    "the",
    "and",
    "for",
    "near",
    "with",
    "that",
    "this",
    "from",
    "street",
    "road",
    "ave",
    "avenue",
    "lane",
    "issue",
    "broken",
}


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance between two coordinates in meters."""
    earth_radius_m = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * earth_radius_m * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return {t for t in tokens if len(t) >= 3 and t not in _STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class DuplicateDetector:
    """Finds potential duplicate reports among active infrastructure issues."""

    def __init__(
        self,
        radius_meters: float = 150.0,
        similarity_threshold: float = 0.65,
        analyzer: GeminiIssueAnalyzer | None = None,
    ) -> None:
        self.radius_meters = radius_meters
        self.similarity_threshold = similarity_threshold
        self.analyzer = analyzer

    def find_duplicates(
        self,
        new_description: str,
        new_location: GeoLocation,
        new_analysis: AIAnalysis,
        existing_issues: list[IssueReport],
        max_candidates: int = 5,
    ) -> list[DuplicateCandidate]:
        """Return candidate duplicate reports ranked by likelihood."""
        new_tokens = _tokenize(
            f"{new_description} {new_analysis.title} {new_analysis.summary} "
            f"{new_location.address} {' '.join(new_analysis.keywords)}"
        )
        new_addr_tokens = _tokenize(new_location.address)

        candidates: list[DuplicateCandidate] = []
        for existing in existing_issues:
            # Skip already-merged duplicates, resolved, flagged, and rejected issues
            if existing.status in (
                IssueStatus.DUPLICATE,
                IssueStatus.RESOLVED,
                IssueStatus.FLAGGED,
                IssueStatus.REJECTED,
            ):
                continue

            distance_m: float | None = None
            geo_score = 0.0
            if (
                new_location.latitude is not None
                and new_location.longitude is not None
                and existing.location.latitude is not None
                and existing.location.longitude is not None
            ):
                distance_m = haversine_meters(
                    new_location.latitude,
                    new_location.longitude,
                    existing.location.latitude,
                    existing.location.longitude,
                )
                if distance_m > self.radius_meters * 3:
                    continue
                geo_score = max(0.0, 1.0 - (distance_m / max(self.radius_meters, 1.0)))
            else:
                # Without coordinates, require same city zone or strong address overlap
                same_zone = (
                    new_location.city_zone.strip().lower()
                    == existing.location.city_zone.strip().lower()
                )
                addr_overlap = _jaccard(new_addr_tokens, _tokenize(existing.location.address))
                geo_score = addr_overlap if same_zone else addr_overlap * 0.6

            category_match = (
                1.0 if existing.ai_analysis.issue_category == new_analysis.issue_category else 0.0
            )
            existing_tokens = _tokenize(
                f"{existing.description} {existing.ai_analysis.title} {existing.ai_analysis.summary} "
                f"{existing.location.address} {' '.join(existing.ai_analysis.keywords)}"
            )
            text_score = _jaccard(new_tokens, existing_tokens)

            combined = (0.35 * category_match) + (0.40 * geo_score) + (0.25 * text_score)
            reasons: list[str] = []
            if category_match == 1.0:
                reasons.append(f"Same issue type ({new_analysis.issue_category.value})")
            if distance_m is not None:
                reasons.append(f"{distance_m:.0f}m apart")
            elif geo_score > 0.3:
                reasons.append("Matching street/address area")
            if text_score > 0.2:
                reasons.append("Overlapping description keywords")

            # Optional Gemini semantic verification for borderline/high matches
            if (
                self.analyzer is not None
                and self.analyzer.is_live_enabled
                and combined >= max(0.45, self.similarity_threshold - 0.15)
            ):
                verified = self.analyzer.verify_duplicate(
                    new_description=new_description or new_analysis.summary,
                    new_category=new_analysis.issue_category.value,
                    new_address=new_location.address,
                    existing_title=existing.ai_analysis.title,
                    existing_summary=existing.ai_analysis.summary,
                    existing_address=existing.location.address,
                )
                if verified is not None:
                    _, llm_score, llm_reason = verified
                    combined = (0.55 * combined) + (0.45 * llm_score)
                    reasons.append(f"Gemini check: {llm_reason}")

            combined = round(min(1.0, max(0.0, combined)), 3)
            if combined >= self.similarity_threshold:
                candidates.append(
                    DuplicateCandidate(
                        issue_id=existing.issue_id,
                        title=existing.ai_analysis.title,
                        similarity_score=combined,
                        distance_meters=round(distance_m, 1) if distance_m is not None else None,
                        reason="; ".join(reasons) or "Similar location and issue profile",
                        status=existing.status,
                    )
                )

        candidates.sort(key=lambda c: c.similarity_score, reverse=True)
        return candidates[:max_candidates]

