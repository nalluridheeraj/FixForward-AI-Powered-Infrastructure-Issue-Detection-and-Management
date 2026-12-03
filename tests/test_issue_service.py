"""End-to-end orchestration tests for IssueService."""

import pytest

from fixforward.models import (
    Department,
    GeoLocation,
    IssueCreateRequest,
    IssueStatus,
    IssueUpdateRequest,
    PublicAreaType,
    UserRole,
)
from fixforward.services.issue_service import IssueService, PermissionDeniedError


def test_issue_lifecycle_duplicate_auto_merge_and_analytics(
    local_service: IssueService,
    sample_image_b64: str,
) -> None:
    first = local_service.create_issue(
        IssueCreateRequest(
            reporter_name="Alice",
            description="Deep pothole near school crosswalk on Oakridge Ave",
            location=GeoLocation(
                address="412 Oakridge Ave",
                city_zone="North Ward",
                latitude=37.7815,
                longitude=-122.4112,
                public_area_type=PublicAreaType.SCHOOL_ZONE,
            ),
            image_base64=sample_image_b64,
            image_filename="pothole.jpg",
        )
    )
    assert first.image_key is not None
    assert first.assigned_department == Department.ROADS
    initial_score = first.priority_score

    # Second report at almost identical location with auto_merge_duplicates=True
    second = local_service.create_issue(
        IssueCreateRequest(
            reporter_name="Bob",
            description="Deep pothole near school crosswalk on Oakridge Ave",
            location=GeoLocation(
                address="414 Oakridge Ave",
                city_zone="North Ward",
                latitude=37.78155,
                longitude=-122.41122,
                public_area_type=PublicAreaType.SCHOOL_ZONE,
            ),
            image_base64=sample_image_b64,
            image_filename="pothole2.jpg",
            auto_merge_duplicates=True,
        )
    )

    assert second.status == IssueStatus.DUPLICATE
    assert second.duplicate_of == first.issue_id

    updated_first = local_service.get_issue(first.issue_id)
    assert updated_first is not None
    assert updated_first.duplicate_count == 1
    assert updated_first.priority_score > initial_score

    # Non-admin (citizen) cannot update status
    with pytest.raises(PermissionDeniedError):
        local_service.update_issue(
            first.issue_id,
            IssueUpdateRequest(status=IssueStatus.RESOLVED, actor="alice"),
            role=UserRole.CITIZEN,
        )

    # Admin assigns and resolves canonical issue
    resolved = local_service.update_issue(
        first.issue_id,
        IssueUpdateRequest(
            status=IssueStatus.RESOLVED,
            assigned_to="Crew Alpha",
            resolution_notes="Patched with hot-mix asphalt",
            actor="supervisor",
        ),
        role=UserRole.ADMIN,
    )
    assert resolved.status == IssueStatus.RESOLVED
    assert resolved.assigned_to == "Crew Alpha"
    assert len(resolved.history) >= 4

    analytics = local_service.get_analytics()
    assert analytics["total_reports"] == 2
    assert analytics["duplicates_merged"] == 1
    assert analytics["resolved_incidents"] == 1
    assert analytics["open_incidents"] == 0

