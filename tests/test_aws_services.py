"""Integration tests for Amazon S3 and Amazon DynamoDB services using moto."""

from __future__ import annotations

import boto3
from moto import mock_aws

from fixforward.aws.dynamodb_service import DynamoDBIssueRepository
from fixforward.aws.s3_service import S3ImageService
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


@mock_aws
def test_s3_upload_download_and_presigned_urls(sample_image_bytes: bytes) -> None:
    s3_client = boto3.client("s3", region_name="us-east-1")
    s3_client.create_bucket(Bucket="fixforward-test-bucket")

    service = S3ImageService(
        bucket_name="fixforward-test-bucket",
        region_name="us-east-1",
        s3_client=s3_client,
    )
    key, view_url = service.upload_image(
        issue_id="FF-12345678",
        image_bytes=sample_image_bytes,
        filename="pothole photo.jpg",
        content_type="image/jpeg",
    )

    assert key.startswith("incidents/")
    assert "FF-12345678" in key
    assert "fixforward-test-bucket" in view_url
    assert service.get_image_bytes(key) == sample_image_bytes

    upload_meta = service.create_presigned_upload_url("FF-99999999", "wire.png", "image/png")
    assert upload_meta["issue_id"] == "FF-99999999"
    assert "upload_url" in upload_meta


@mock_aws
def test_dynamodb_crud_and_gsi_queries() -> None:
    dynamo = boto3.resource("dynamodb", region_name="us-east-1")
    dynamo.create_table(
        TableName="fixforward-test-issues",
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "issue_id", "AttributeType": "S"},
            {"AttributeName": "status", "AttributeType": "S"},
            {"AttributeName": "assigned_department", "AttributeType": "S"},
            {"AttributeName": "priority_score", "AttributeType": "N"},
        ],
        KeySchema=[{"AttributeName": "issue_id", "KeyType": "HASH"}],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "status-priority-index",
                "KeySchema": [
                    {"AttributeName": "status", "KeyType": "HASH"},
                    {"AttributeName": "priority_score", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
            {
                "IndexName": "department-priority-index",
                "KeySchema": [
                    {"AttributeName": "assigned_department", "KeyType": "HASH"},
                    {"AttributeName": "priority_score", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
        ],
    )

    repo = DynamoDBIssueRepository(
        table_name="fixforward-test-issues",
        region_name="us-east-1",
        dynamodb_resource=dynamo,
    )
    issue1 = IssueReport(
        issue_id="FF-AAA11111",
        description="Exposed wires",
        location=GeoLocation(address="100 Main St", latitude=37.7749, longitude=-122.4194),
        ai_analysis=AIAnalysis(
            issue_category=IssueCategory.EXPOSED_WIRES,
            title="Exposed wires on Main St",
            summary="Live wires hanging low",
            severity=Severity.CRITICAL,
            confidence=0.92,
            department=Department.ELECTRICAL,
        ),
        priority_score=93,
        priority_tier=PriorityTier.P1,
        status=IssueStatus.TRIAGED,
        assigned_department=Department.ELECTRICAL,
    )
    issue2 = IssueReport(
        issue_id="FF-BBB22222",
        description="Overflowing bin",
        location=GeoLocation(address="200 Elm St"),
        ai_analysis=AIAnalysis(
            issue_category=IssueCategory.OVERFLOWING_GARBAGE,
            title="Overflowing garbage bin",
            summary="Trash spilling onto curb",
            severity=Severity.MEDIUM,
            confidence=0.81,
            department=Department.SANITATION,
        ),
        priority_score=44,
        priority_tier=PriorityTier.P3,
        status=IssueStatus.ASSIGNED,
        assigned_department=Department.SANITATION,
    )

    repo.save_issue(issue1)
    repo.save_issue(issue2)

    fetched = repo.get_issue("FF-AAA11111")
    assert fetched is not None
    assert fetched.location.latitude == 37.7749
    assert fetched.ai_analysis.confidence == 0.92

    triaged = repo.list_issues(status="Triaged")
    assert [i.issue_id for i in triaged] == ["FF-AAA11111"]

    sanitation = repo.list_issues(department="Sanitation & Waste Management")
    assert [i.issue_id for i in sanitation] == ["FF-BBB22222"]

    all_issues = repo.list_issues()
    assert [i.issue_id for i in all_issues] == ["FF-AAA11111", "FF-BBB22222"]

