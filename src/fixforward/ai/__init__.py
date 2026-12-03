"""AI analysis, duplicate detection, and prioritization modules."""

from fixforward.ai.duplicate_detector import DuplicateDetector, haversine_meters
from fixforward.ai.gemini_analyzer import GeminiIssueAnalyzer
from fixforward.ai.prioritizer import calculate_priority, default_department_for_category
from fixforward.ai.verifier import (
    GeocodeLookup,
    ImageForensics,
    InvalidImageError,
    evaluate_submission_trust,
    geocode_location,
    inspect_image,
)

__all__ = [
    "DuplicateDetector",
    "GeminiIssueAnalyzer",
    "GeocodeLookup",
    "ImageForensics",
    "InvalidImageError",
    "calculate_priority",
    "default_department_for_category",
    "evaluate_submission_trust",
    "geocode_location",
    "haversine_meters",
    "inspect_image",
]

