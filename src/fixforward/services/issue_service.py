"""Core orchestration service for FixForward issue reporting, AI triage, and management."""

from __future__ import annotations

import base64
import hmac
import logging
from collections import Counter
from typing import Any, Protocol
from uuid import uuid4

from fixforward.ai.duplicate_detector import DuplicateDetector
from fixforward.ai.gemini_analyzer import GeminiIssueAnalyzer
from fixforward.ai.prioritizer import calculate_priority, tier_for_score
from fixforward.ai.verifier import (
    GeocodeLookup,
    ImageForensics,
    evaluate_submission_trust,
    geocode_location,
    inspect_image,
)
from fixforward.aws.dynamodb_service import DynamoDBIssueRepository
from fixforward.aws.s3_service import S3ImageService
from fixforward.config import Settings, get_settings
from fixforward.models import (
    AuditEvent,
    IssueCreateRequest,
    IssueMergeRequest,
    IssueReport,
    IssueStatus,
    IssueUpdateRequest,
    PriorityTier,
    TrustVerdict,
    UserRole,
    VerificationResult,
    utc_now_iso,
)
from fixforward.storage.local_store import LocalImageStore, LocalIssueRepository


class InvalidSubmissionError(ValueError):
    """Raised when an uploaded report fails image relevance or authenticity checks."""

    def __init__(self, message: str, verification: VerificationResult | None = None) -> None:
        super().__init__(message)
        self.verification = verification


class PermissionDeniedError(PermissionError):
    """Raised when a non-admin attempts an admin-only operation."""


class ImageStore(Protocol):
    def upload_image(
        self,
        issue_id: str,
        image_bytes: bytes,
        filename: str = "issue.jpg",
        content_type: str = "image/jpeg",
    ) -> tuple[str, str]: ...

    def get_image_bytes(self, key: str) -> bytes: ...

    def create_presigned_view_url(self, key: str) -> str: ...

    def create_presigned_upload_url(
        self,
        issue_id: str,
        filename: str = "issue.jpg",
        content_type: str = "image/jpeg",
    ) -> dict[str, Any]: ...


class IssueRepository(Protocol):
    def save_issue(self, issue: IssueReport) -> IssueReport: ...

    def get_issue(self, issue_id: str) -> IssueReport | None: ...

    def list_issues(
        self,
        status: str | None = None,
        department: str | None = None,
        severity: str | None = None,
        limit: int = 200,
    ) -> list[IssueReport]: ...


class IssueService:
    """Orchestrates intake, image storage, Gemini AI analysis, duplicate detection, and triage."""

    def __init__(
        self,
        repository: IssueRepository,
        image_store: ImageStore,
        analyzer: GeminiIssueAnalyzer,
        duplicate_detector: DuplicateDetector,
        reject_invalid_images: bool = True,
        strict_origin_verification: bool = False,
        verify_location_with_geocoder: bool = False,
        exif_verified_radius_meters: float = 250.0,
        exif_mismatch_threshold_meters: float = 1000.0,
        admin_passcode: str = "fixforward-admin",
    ) -> None:
        self.repository = repository
        self.image_store = image_store
        self.analyzer = analyzer
        self.duplicate_detector = duplicate_detector
        self.reject_invalid_images = reject_invalid_images
        self.strict_origin_verification = strict_origin_verification
        self.verify_location_with_geocoder = verify_location_with_geocoder
        self.exif_verified_radius_meters = exif_verified_radius_meters
        self.exif_mismatch_threshold_meters = exif_mismatch_threshold_meters
        self.admin_passcode = admin_passcode

    def authenticate_admin(self, passcode: str) -> bool:
        """Verify administrator passcode using constant-time comparison."""
        expected = self.admin_passcode.strip()
        if not expected or not passcode:
            return False
        return hmac.compare_digest(passcode.strip(), expected)

    def request_upload_url(
        self,
        filename: str = "issue.jpg",
        content_type: str = "image/jpeg",
    ) -> dict[str, Any]:
        """Allocate an issue ID and return a presigned upload URL for direct image upload."""
        issue_id = f"FF-{uuid4().hex[:8].upper()}"
        return self.image_store.create_presigned_upload_url(
            issue_id=issue_id,
            filename=filename,
            content_type=content_type,
        )

    def create_issue(self, req: IssueCreateRequest) -> IssueReport:
        """Process a new infrastructure report end-to-end with anti-spoofing verification."""
        issue_id = f"FF-{uuid4().hex[:8].upper()}"
        image_bytes: bytes | None = None
        image_key: str | None = None
        image_url: str | None = None
        forensics: ImageForensics | None = None

        if req.image_base64:
            b64_data = req.image_base64
            if "," in b64_data and b64_data.strip().startswith("data:"):
                b64_data = b64_data.split(",", 1)[1]
            image_bytes = base64.b64decode(b64_data)
            forensics = inspect_image(image_bytes)
        elif req.s3_key:
            image_key = req.s3_key
            try:
                image_bytes = self.image_store.get_image_bytes(req.s3_key)
                image_url = self.image_store.create_presigned_view_url(req.s3_key)
                forensics = inspect_image(image_bytes)
            except Exception as exc:
                logging.getLogger(__name__).warning(
                    "Failed to load pre-uploaded image %s: %s", req.s3_key, exc
                )
                image_bytes = None
                image_url = None

        geo_lookup: GeocodeLookup | None = None
        location = req.location.model_copy()
        if self.verify_location_with_geocoder:
            geo_lookup = geocode_location(location.address, location.city_zone)
            if (
                geo_lookup.found is True
                and location.latitude is None
                and location.longitude is None
                and geo_lookup.latitude is not None
                and geo_lookup.longitude is not None
            ):
                location.latitude = geo_lookup.latitude
                location.longitude = geo_lookup.longitude

        analysis = self.analyzer.analyze_issue(
            description=req.description,
            location=location,
            image_bytes=image_bytes,
            mime_type=req.image_content_type,
            filename=req.image_filename,
        )

        existing = self.repository.list_issues(limit=250)
        verification = evaluate_submission_trust(
            location=location,
            analysis=analysis,
            existing_issues=existing,
            forensics=forensics,
            has_image=image_bytes is not None and len(image_bytes) > 0,
            exif_verified_radius_m=self.exif_verified_radius_meters,
            exif_mismatch_threshold_m=self.exif_mismatch_threshold_meters,
            strict_origin_verification=self.strict_origin_verification,
            geocode_lookup=geo_lookup,
        )

        if verification.verdict == TrustVerdict.REJECTED and self.reject_invalid_images:
            reason = (
                " | ".join(verification.flags)
                if verification.flags
                else "Uploaded report was rejected by FixForward verification."
            )
            raise InvalidSubmissionError(reason, verification=verification)

        if req.image_base64 and image_bytes is not None:
            image_key, image_url = self.image_store.upload_image(
                issue_id=issue_id,
                image_bytes=image_bytes,
                filename=req.image_filename,
                content_type=req.image_content_type,
            )

        potential_dups = self.duplicate_detector.find_duplicates(
            new_description=req.description,
            new_location=location,
            new_analysis=analysis,
            existing_issues=existing,
        )

        priority_score, priority_tier, rationale = calculate_priority(
            analysis=analysis,
            location=location,
            duplicate_count=0,
        )

        status = IssueStatus.TRIAGED
        if verification.verdict == TrustVerdict.REJECTED:
            status = IssueStatus.REJECTED
            priority_score = 0
            priority_tier = PriorityTier.P4
            rationale.append("Rejected by AI relevance verification")
        elif verification.verdict == TrustVerdict.NEEDS_REVIEW:
            status = IssueStatus.FLAGGED
            if priority_score > 35:
                priority_score = 35
                priority_tier = tier_for_score(priority_score)
                rationale.append(
                    "Priority capped at 35 (Flagged for admin verification due to trust warnings)"
                )

        now = utc_now_iso()
        history = [
            AuditEvent(
                timestamp=now,
                actor=req.reporter_name or "citizen",
                action="Issue Reported",
                details=f"Submitted at {req.location.address} ({req.location.city_zone})",
            ),
            AuditEvent(
                timestamp=now,
                actor="FixForward AI",
                action="AI Triage Completed",
                details=(
                    f"Classified as {analysis.issue_category.value} ({analysis.severity.value}, "
                    f"source={analysis.analysis_source}); routed to {analysis.department.value}"
                ),
            ),
            AuditEvent(
                timestamp=now,
                actor="FixForward Trust Gate",
                action=f"Verification: {verification.verdict.value}",
                details=(
                    f"Trust score={verification.trust_score}/100"
                    + (f"; Flags: {'; '.join(verification.flags)}" if verification.flags else "")
                ),
            ),
        ]

        duplicate_of: str | None = None

        issue = IssueReport(
            issue_id=issue_id,
            created_at=now,
            updated_at=now,
            reporter_name=req.reporter_name,
            reporter_contact=req.reporter_contact,
            description=req.description,
            location=location,
            image_key=image_key,
            image_url=image_url,
            ai_analysis=analysis,
            priority_score=priority_score,
            priority_tier=priority_tier,
            priority_rationale=rationale,
            status=status,
            assigned_department=analysis.department,
            duplicate_of=duplicate_of,
            potential_duplicates=potential_dups,
            verification=verification,
            history=history,
        )
        self.repository.save_issue(issue)

        if (
            req.auto_merge_duplicates
            and status == IssueStatus.TRIAGED
            and potential_dups
            and potential_dups[0].similarity_score >= 0.80
        ):
            top = potential_dups[0]
            self.merge_duplicate(
                duplicate_issue_id=issue.issue_id,
                merge_req=IssueMergeRequest(
                    canonical_issue_id=top.issue_id,
                    actor="FixForward AI",
                    reason=f"Auto-merged ({top.similarity_score:.0%} match): {top.reason}",
                ),
                role=UserRole.ADMIN,
            )
            refreshed = self.get_issue(issue.issue_id)
            if refreshed is not None:
                return refreshed

        return issue

    def get_issue(self, issue_id: str) -> IssueReport | None:
        """Retrieve a single issue and refresh its image view URL if available."""
        issue = self.repository.get_issue(issue_id)
        if issue and issue.image_key:
            try:
                issue.image_url = self.image_store.create_presigned_view_url(issue.image_key)
            except Exception as exc:
                logging.getLogger(__name__).debug(
                    "Failed to refresh image URL for %s: %s", issue.issue_id, exc
                )
        return issue

    def get_image_bytes(self, image_key: str) -> bytes:
        """Retrieve raw image bytes by storage key."""
        return self.image_store.get_image_bytes(image_key)

    def list_issues(
        self,
        status: str | None = None,
        department: str | None = None,
        severity: str | None = None,
        search: str | None = None,
        limit: int = 200,
    ) -> list[IssueReport]:
        """List issues filtered by status, department, severity, or free-text search."""
        issues = self.repository.list_issues(
            status=status,
            department=department,
            severity=severity,
            limit=limit,
        )
        if search:
            q = search.strip().lower()
            issues = [
                i
                for i in issues
                if q in i.issue_id.lower()
                or q in i.ai_analysis.title.lower()
                or q in i.description.lower()
                or q in i.location.address.lower()
                or q in i.location.city_zone.lower()
                or q in i.ai_analysis.issue_category.value.lower()
            ]
        for issue in issues:
            if issue.image_key:
                try:
                    issue.image_url = self.image_store.create_presigned_view_url(issue.image_key)
                except Exception as exc:
                    logging.getLogger(__name__).debug(
                        "Failed to refresh image URL for %s: %s", issue.issue_id, exc
                    )
        return issues

    def update_issue(
        self,
        issue_id: str,
        update: IssueUpdateRequest,
        role: UserRole = UserRole.CITIZEN,
    ) -> IssueReport:
        """Update status, department assignment, priority override, or resolution notes."""
        if role != UserRole.ADMIN:
            raise PermissionDeniedError(
                "Administrator privileges are required to update issue status or assignments."
            )
        issue = self.repository.get_issue(issue_id)
        if issue is None:
            raise KeyError(f"Issue '{issue_id}' not found")

        changes: list[str] = []
        was_flagged = issue.status == IssueStatus.FLAGGED
        if update.status is not None and update.status != issue.status:
            changes.append(f"Status: {issue.status.value} -> {update.status.value}")
            issue.status = update.status
            if was_flagged and update.status == IssueStatus.TRIAGED:
                score, tier, rationale = calculate_priority(
                    analysis=issue.ai_analysis,
                    location=issue.location,
                    duplicate_count=issue.duplicate_count,
                )
                issue.priority_score = score
                issue.priority_tier = tier
                issue.priority_rationale = rationale
                issue.verification.verdict = TrustVerdict.VERIFIED
                changes.append(f"Admin verified flagged report; priority restored to {score}")

        if (
            update.assigned_department is not None
            and update.assigned_department != issue.assigned_department
        ):
            changes.append(
                f"Department: {issue.assigned_department.value} -> {update.assigned_department.value}"
            )
            issue.assigned_department = update.assigned_department

        if update.assigned_to is not None and update.assigned_to != issue.assigned_to:
            changes.append(f"Assignee: '{issue.assigned_to or 'Unassigned'}' -> '{update.assigned_to}'")
            issue.assigned_to = update.assigned_to

        if update.priority_override is not None and update.priority_override != issue.priority_score:
            changes.append(f"Priority overridden: {issue.priority_score} -> {update.priority_override}")
            issue.priority_score = update.priority_override
            issue.priority_tier = tier_for_score(update.priority_override)
            issue.priority_rationale.append(
                f"Manual admin override to {update.priority_override} by {update.actor}"
            )

        if update.resolution_notes is not None and update.resolution_notes != issue.resolution_notes:
            changes.append("Updated resolution notes")
            issue.resolution_notes = update.resolution_notes

        if changes:
            now = utc_now_iso()
            issue.updated_at = now
            issue.history.append(
                AuditEvent(
                    timestamp=now,
                    actor=update.actor,
                    action="Issue Updated",
                    details="; ".join(changes),
                )
            )
            self.repository.save_issue(issue)

        return self.get_issue(issue_id) or issue

    def merge_duplicate(
        self,
        duplicate_issue_id: str,
        merge_req: IssueMergeRequest,
        role: UserRole = UserRole.CITIZEN,
    ) -> IssueReport:
        """Link a duplicate report to its canonical incident and boost canonical priority."""
        if role != UserRole.ADMIN:
            raise PermissionDeniedError(
                "Administrator privileges are required to merge duplicate reports."
            )
        if duplicate_issue_id == merge_req.canonical_issue_id:
            raise ValueError("Cannot merge an issue into itself")

        dup_issue = self.repository.get_issue(duplicate_issue_id)
        if dup_issue is None:
            raise KeyError(f"Duplicate issue '{duplicate_issue_id}' not found")

        canonical = self.repository.get_issue(merge_req.canonical_issue_id)
        if canonical is None:
            raise KeyError(f"Canonical issue '{merge_req.canonical_issue_id}' not found")

        now = utc_now_iso()
        dup_issue.status = IssueStatus.DUPLICATE
        dup_issue.duplicate_of = canonical.issue_id
        dup_issue.updated_at = now
        dup_issue.history.append(
            AuditEvent(
                timestamp=now,
                actor=merge_req.actor,
                action="Marked as Duplicate",
                details=f"Merged into {canonical.issue_id}: {merge_req.reason}",
            )
        )
        self.repository.save_issue(dup_issue)

        if dup_issue.issue_id not in canonical.related_report_ids:
            canonical.related_report_ids.append(dup_issue.issue_id)
            canonical.duplicate_count = len(canonical.related_report_ids)
            score, tier, rationale = calculate_priority(
                analysis=canonical.ai_analysis,
                location=canonical.location,
                duplicate_count=canonical.duplicate_count,
            )
            canonical.priority_score = score
            canonical.priority_tier = tier
            canonical.priority_rationale = rationale
            canonical.updated_at = now
            canonical.history.append(
                AuditEvent(
                    timestamp=now,
                    actor=merge_req.actor,
                    action="Corroborating Duplicate Linked",
                    details=(
                        f"Linked {dup_issue.issue_id}; duplicate count={canonical.duplicate_count}, "
                        f"priority score updated to {score}"
                    ),
                )
            )
            self.repository.save_issue(canonical)

        return self.get_issue(canonical.issue_id) or canonical

    def get_analytics(self) -> dict[str, Any]:
        """Compute operational metrics across all reported incidents."""
        issues = self.repository.list_issues(limit=1000)
        total = len(issues)
        open_issues = [
            i
            for i in issues
            if i.status not in (IssueStatus.RESOLVED, IssueStatus.DUPLICATE, IssueStatus.REJECTED)
        ]
        flagged = [i for i in issues if i.status == IssueStatus.FLAGGED]
        resolved = [i for i in issues if i.status == IssueStatus.RESOLVED]
        duplicates = [i for i in issues if i.status == IssueStatus.DUPLICATE]
        critical_open = [i for i in open_issues if i.priority_tier == PriorityTier.P1]

        avg_priority = (
            round(sum(i.priority_score for i in open_issues) / len(open_issues), 1)
            if open_issues
            else 0.0
        )

        return {
            "total_reports": total,
            "open_incidents": len(open_issues),
            "flagged_for_review": len(flagged),
            "critical_p1_open": len(critical_open),
            "resolved_incidents": len(resolved),
            "duplicates_merged": len(duplicates),
            "average_open_priority": avg_priority,
            "by_department": dict(Counter(i.assigned_department.value for i in open_issues)),
            "by_severity": dict(Counter(i.ai_analysis.severity.value for i in open_issues)),
            "by_status": dict(Counter(i.status.value for i in issues)),
            "by_category": dict(Counter(i.ai_analysis.issue_category.value for i in issues)),
        }


def create_service_from_settings(settings: Settings | None = None) -> IssueService:
    """Instantiate IssueService configured for AWS or local storage mode."""
    cfg = settings or get_settings()
    analyzer = GeminiIssueAnalyzer(
        api_key=cfg.gemini_api_key,
        model_name=cfg.gemini_model,
    )
    duplicate_detector = DuplicateDetector(
        radius_meters=cfg.duplicate_radius_meters,
        similarity_threshold=cfg.duplicate_similarity_threshold,
        analyzer=analyzer,
    )

    if cfg.storage_mode == "aws":
        image_store: ImageStore = S3ImageService(
            bucket_name=cfg.s3_bucket,
            region_name=cfg.aws_region,
            presigned_expiry=cfg.presigned_url_expiry,
        )
        repository: IssueRepository = DynamoDBIssueRepository(
            table_name=cfg.dynamodb_table,
            region_name=cfg.aws_region,
        )
    else:
        image_store = LocalImageStore(cfg.local_data_dir)
        repository = LocalIssueRepository(cfg.local_data_dir)

    return IssueService(
        repository=repository,
        image_store=image_store,
        analyzer=analyzer,
        duplicate_detector=duplicate_detector,
        reject_invalid_images=cfg.reject_invalid_images,
        strict_origin_verification=cfg.strict_origin_verification,
        verify_location_with_geocoder=cfg.verify_location_with_geocoder,
        exif_verified_radius_meters=cfg.exif_verified_radius_meters,
        exif_mismatch_threshold_meters=cfg.exif_mismatch_threshold_meters,
        admin_passcode=cfg.admin_passcode,
    )

