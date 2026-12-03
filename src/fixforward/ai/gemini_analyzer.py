"""Google Gemini API multimodal infrastructure issue analyzer."""

from __future__ import annotations

import json
import logging
from typing import Any

from pydantic import BaseModel, Field

from fixforward.models import (
    AIAnalysis,
    Department,
    GeoLocation,
    IssueCategory,
    Severity,
)

logger = logging.getLogger(__name__)


class _GeminiAnalysisPayload(BaseModel):
    """Structured schema requested from the Gemini API."""

    issue_category: IssueCategory
    title: str = Field(description="Concise 4-10 word issue headline")
    summary: str = Field(description="2-3 sentence assessment of what is visible and reported")
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    potential_risks: list[str] = Field(min_length=1, max_length=5)
    recommended_actions: list[str] = Field(min_length=1, max_length=5)
    department: Department
    urgency_factors: list[str] = Field(default_factory=list, max_length=5)
    public_impact_notes: str
    keywords: list[str] = Field(default_factory=list, max_length=10)
    is_valid_infrastructure_issue: bool = Field(
        default=True,
        description=(
            "False if the attached image is unrelated/spam (e.g., selfie, pet, meme, "
            "indoor object, screenshot, blank image) rather than a public infrastructure issue"
        ),
    )
    is_web_or_stock_image: bool = Field(
        default=False,
        description=(
            "True if the attached image appears to be a stock photo, watermarked photo, "
            "news article image, social media screenshot, collage, or downloaded web graphic "
            "rather than an original on-site camera photograph"
        ),
    )
    rejection_reason: str = Field(
        default="",
        description="Explanation when is_valid_infrastructure_issue is false or web/stock detected",
    )
    image_description_match: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="How well the uploaded photograph matches the citizen's written description",
    )


class _GeminiDuplicatePayload(BaseModel):
    """Structured schema for Gemini duplicate verification."""

    is_duplicate: bool
    similarity_score: float = Field(ge=0.0, le=1.0)
    reason: str


_SYSTEM_PROMPT = """You are FixForward AI, a municipal civil-engineering and public-safety assistant.
Analyze the uploaded photograph (if provided) together with the citizen's description and location.

Your responsibilities:
0. Authenticity & Relevance Gate (CRITICAL):
   - If a photograph is attached, verify that it genuinely depicts an outdoor/public
     infrastructure issue (pothole, damaged road, garbage bin, streetlight, electrical wires,
     water leak, sidewalk, public fixture).
   - If the photo is a selfie, indoor room/desk, pet, food, meme, screenshot, blank/solid
     frame, or unrelated personal photo, set `is_valid_infrastructure_issue` to `false` and
     explain why in `rejection_reason`.
   - If the photo shows watermarks, stock-photo framing, news overlays, UI chrome, collage
     borders, or looks like a downloaded internet/stock image rather than a real citizen
     on-site photo, set `is_web_or_stock_image` to `true` and explain in `rejection_reason`.
   - Score `image_description_match` (0.0 to 1.0) on whether the photo actually supports the
     citizen's text description and whether visible signage/environment contradicts the
     claimed location.
1. Identify the infrastructure issue category accurately (pothole, damaged road, overflowing
   garbage bin, broken streetlight, exposed electrical wires, water main/drainage issue,
   damaged sidewalk, or other).
2. Assess severity realistically based on visual evidence (not exaggerated text alone):
   - Critical: Immediate life-safety hazard (live/exposed electrical wires, collapsed roadway,
     major flooding, deep arterial sinkhole).
   - High: Significant safety, mobility, or public health risk (large pothole on busy road,
     dark intersection streetlight outage, severe waste overflow).
   - Medium: Moderate hazard or service degradation requiring scheduled repair.
   - Low: Minor cosmetic or low-impact maintenance issue.
3. Explain concrete potential risks (pedestrian injury, vehicle damage, electrocution,
   sanitation/vector risk, traffic hazard).
4. Recommend specific, actionable corrective steps for field crews (including immediate
   safety containment if needed).
5. Route to the single most appropriate municipal maintenance department.
6. Extract concise search/matching keywords to help detect duplicate reports."""


class GeminiIssueAnalyzer:
    """Analyzes infrastructure photos and descriptions using the Google Gemini API."""

    def __init__(
        self,
        api_key: str = "",
        model_name: str = "gemini-3.1-flash-lite-preview",
        client: Any | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.model_name = model_name
        self._client = client

    @property
    def is_live_enabled(self) -> bool:
        """Return True if a Gemini client or API key is configured."""
        return self._client is not None or bool(self.api_key)

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self.api_key:
            return None
        try:
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(timeout=20000),
            )
            return self._client
        except Exception as exc:  # pragma: no cover - defensive import guard
            logger.warning("Failed to initialize Gemini client: %s", exc)
            return None

    def analyze_issue(
        self,
        description: str,
        location: GeoLocation,
        image_bytes: bytes | None = None,
        mime_type: str = "image/jpeg",
        filename: str = "issue.jpg",
    ) -> AIAnalysis:
        """Analyze an infrastructure issue with Gemini, falling back gracefully if unavailable."""
        client = self._get_client()
        if client is not None:
            try:
                return self._analyze_with_gemini(
                    client=client,
                    description=description,
                    location=location,
                    image_bytes=image_bytes,
                    mime_type=mime_type,
                )
            except Exception as exc:
                logger.warning("Gemini API call failed; using fallback heuristic: %s", exc)

        return self._fallback_analyze(
            description=description,
            location=location,
            filename=filename,
            has_image=image_bytes is not None and len(image_bytes) > 0,
        )

    def _analyze_with_gemini(
        self,
        client: Any,
        description: str,
        location: GeoLocation,
        image_bytes: bytes | None,
        mime_type: str,
    ) -> AIAnalysis:
        from google.genai import types

        user_prompt = (
            f"Citizen description: {description or 'No written description provided.'}\n"
            f"Location address: {location.address}\n"
            f"City zone: {location.city_zone}\n"
            f"Public area type: {location.public_area_type.value}\n"
            f"Coordinates: {location.latitude}, {location.longitude}\n\n"
            "Inspect the image (if attached) and context, then return the structured JSON assessment."
        )

        contents: list[Any] = [user_prompt]
        if image_bytes:
            contents.append(types.Part.from_bytes(data=image_bytes, mime_type=mime_type))

        response = client.models.generate_content(
            model=self.model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=_SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=_GeminiAnalysisPayload,
                temperature=0.2,
            ),
        )

        raw_text = getattr(response, "text", None)
        if not raw_text:
            raise ValueError("Empty response returned from Gemini API")

        payload = _GeminiAnalysisPayload.model_validate(json.loads(raw_text))
        return AIAnalysis(
            issue_category=payload.issue_category,
            title=payload.title,
            summary=payload.summary,
            severity=payload.severity,
            confidence=payload.confidence,
            potential_risks=payload.potential_risks,
            recommended_actions=payload.recommended_actions,
            department=payload.department,
            urgency_factors=payload.urgency_factors,
            public_impact_notes=payload.public_impact_notes,
            keywords=payload.keywords,
            is_valid_infrastructure_issue=payload.is_valid_infrastructure_issue,
            is_web_or_stock_image=payload.is_web_or_stock_image,
            rejection_reason=payload.rejection_reason,
            image_description_match=payload.image_description_match,
            analysis_source="gemini",
            model_name=self.model_name,
        )

    def verify_duplicate(
        self,
        new_description: str,
        new_category: str,
        new_address: str,
        existing_title: str,
        existing_summary: str,
        existing_address: str,
    ) -> tuple[bool, float, str] | None:
        """Optionally use Gemini NLP to verify whether two nearby reports describe the same issue."""
        client = self._get_client()
        if client is None:
            return None

        try:
            from google.genai import types

            prompt = (
                "Determine if these two municipal infrastructure reports describe the same "
                "physical incident.\n"
                f"Report A (New): category={new_category}, address={new_address}, "
                f"description={new_description}\n"
                f"Report B (Existing): title={existing_title}, address={existing_address}, "
                f"summary={existing_summary}\n"
            )
            response = client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_GeminiDuplicatePayload,
                    temperature=0.1,
                ),
            )
            raw_text = getattr(response, "text", None)
            if not raw_text:
                return None
            parsed = _GeminiDuplicatePayload.model_validate(json.loads(raw_text))
            return parsed.is_duplicate, parsed.similarity_score, parsed.reason
        except Exception as exc:
            logger.debug("Gemini duplicate verification skipped: %s", exc)
            return None

    def _fallback_analyze(
        self,
        description: str,
        location: GeoLocation,
        filename: str,
        has_image: bool,
    ) -> AIAnalysis:
        """Deterministic rule-based fallback when Gemini API key is not configured."""
        text = f"{description} {filename}".lower()

        RuleEntry = tuple[
            tuple[str, ...], IssueCategory, Severity, Department, list[str], list[str]
        ]
        rules: list[RuleEntry] = [
            (
                ("wire", "electric", "cable", "spark", "shock", "transformer", "live"),
                IssueCategory.EXPOSED_WIRES,
                Severity.CRITICAL,
                Department.ELECTRICAL,
                [
                    "High risk of electrocution to pedestrians and children",
                    "Potential fire ignition or short-circuit hazard during rain",
                ],
                [
                    "Dispatch emergency electrical crew and establish a 10m safety perimeter",
                    "De-energize affected line segment before insulating or re-terminating conductors",
                ],
            ),
            (
                ("streetlight", "lamp", "light", "dark", "outage", "pole"),
                IssueCategory.BROKEN_STREETLIGHT,
                Severity.HIGH,
                Department.ELECTRICAL,
                [
                    "Reduced nighttime visibility increasing pedestrian and vehicle collision risk",
                    "Increased personal safety concerns along dark public walkways",
                ],
                [
                    "Inspect pole power feed, ballast/LED driver, and luminaire assembly",
                    "Replace damaged fixture or restore circuit breaker within 24-48 hours",
                ],
            ),
            (
                ("garbage", "trash", "bin", "waste", "dump", "overflow", "rubbish", "litter"),
                IssueCategory.OVERFLOWING_GARBAGE,
                Severity.MEDIUM,
                Department.SANITATION,
                [
                    "Public hygiene and pest/vector attraction hazard",
                    "Storm-drain clogging from windblown litter",
                ],
                [
                    "Schedule immediate waste collection and area sanitization sweep",
                    "Evaluate bin capacity or pickup frequency for this block",
                ],
            ),
            (
                ("water", "pipe", "leak", "flood", "drain", "sewer", "manhole"),
                IssueCategory.WATER_LEAK,
                Severity.HIGH,
                Department.WATER,
                [
                    "Roadbed erosion and sinkhole formation beneath pavement",
                    "Slippery surface and localized flooding affecting traffic",
                ],
                [
                    "Isolate nearest supply valve or clear blocked storm inlet",
                    "Conduct pressure test and repair ruptured main or drain structure",
                ],
            ),
            (
                ("pothole", "crater", "hole"),
                IssueCategory.POTHOLE,
                Severity.HIGH,
                Department.ROADS,
                [
                    "Tire blowout, suspension damage, and sudden swerving collisions",
                    "Trip hazard for cyclists and pedestrians crossing the roadway",
                ],
                [
                    "Place temporary reflective hazard cones/markers around the pothole",
                    "Clean debris, apply tack coat, and patch with hot-mix asphalt",
                ],
            ),
            (
                ("road", "asphalt", "crack", "pavement", "collapse", "sinkhole"),
                IssueCategory.DAMAGED_ROAD,
                Severity.HIGH,
                Department.ROADS,
                [
                    "Progressive pavement deterioration and vehicle control hazard",
                    "Water infiltration accelerating structural base failure",
                ],
                [
                    "Perform structural pavement inspection and restrict heavy vehicle lane if needed",
                    "Mill damaged asphalt section and resurface to grade",
                ],
            ),
            (
                ("sidewalk", "footpath", "curb", "paver"),
                IssueCategory.DAMAGED_SIDEWALK,
                Severity.MEDIUM,
                Department.PUBLIC_WORKS,
                [
                    "Pedestrian tripping hazard, especially for elderly and mobility-aid users",
                ],
                [
                    "Install high-visibility warning barrier over uneven slabs",
                    "Level or replace cracked concrete sidewalk panels",
                ],
            ),
        ]

        matched = None
        for tokens, category, severity, dept, risks, actions in rules:
            if any(tok in text for tok in tokens):
                matched = (category, severity, dept, risks, actions)
                break

        if matched is None:
            matched = (
                IssueCategory.OTHER,
                Severity.MEDIUM,
                Department.PUBLIC_WORKS,
                ["Potential public safety or accessibility disruption if left unaddressed"],
                [
                    "Perform on-site field inspection to classify asset owner and repair scope",
                    "Deploy temporary safety signage if obstruction affects traffic or pedestrians",
                ],
            )

        category, severity, department, risks, actions = matched

        urgent_words = ("urgent", "severe", "huge", "deep", "sparking", "flooding", "collapsed")
        if any(w in text for w in urgent_words):
            if severity == Severity.MEDIUM:
                severity = Severity.HIGH
            elif severity == Severity.HIGH:
                severity = Severity.CRITICAL

        urgency_factors: list[str] = []
        if location.public_area_type.value in ("school_zone", "hospital_corridor"):
            area_label = location.public_area_type.value.replace("_", " ")
            urgency_factors.append(f"Located in sensitive {area_label}")
        if has_image:
            urgency_factors.append("Photographic evidence attached")
        if description:
            urgency_factors.append("Citizen context provided")

        keywords = [
            w.strip(".,!?;:()[]").lower()
            for w in f"{category.value} {description} {location.address}".split()
            if len(w.strip(".,!?;:()[]")) >= 3
        ][:10]

        title = f"{category.value} near {location.address[:45]}"
        notes_snippet = (
            f"Citizen notes: {description[:180]}"
            if description
            else "Submitted with image evidence."
        )
        summary = (
            f"Automated triage classified this report as {category.value} at {location.address} "
            f"({location.city_zone}). {notes_snippet}"
        )

        area_desc = location.public_area_type.value.replace("_", " ")
        return AIAnalysis(
            issue_category=category,
            title=title,
            summary=summary,
            severity=severity,
            confidence=0.72 if has_image else 0.62,
            potential_risks=risks,
            recommended_actions=actions,
            department=department,
            urgency_factors=urgency_factors,
            public_impact_notes=(
                f"Affects {area_desc} traffic and nearby residents in {location.city_zone}."
            ),
            keywords=list(dict.fromkeys(keywords)),
            analysis_source="fallback_heuristic",
            model_name="offline-heuristic-v1",
        )

