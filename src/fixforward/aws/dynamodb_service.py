"""Amazon DynamoDB repository for infrastructure issue persistence."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key

from fixforward.models import IssueReport


def _to_dynamo(value: Any) -> Any:
    """Recursively convert floats to Decimal for DynamoDB compatibility."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, list):
        return [_to_dynamo(item) for item in value]
    if isinstance(value, dict):
        return {k: _to_dynamo(v) for k, v in value.items()}
    return value


def _from_dynamo(value: Any) -> Any:
    """Recursively convert Decimal back to int or float for Pydantic models."""
    if isinstance(value, Decimal):
        if value % 1 == 0:
            return int(value)
        return float(value)
    if isinstance(value, list):
        return [_from_dynamo(item) for item in value]
    if isinstance(value, dict):
        return {k: _from_dynamo(v) for k, v in value.items()}
    return value


class DynamoDBIssueRepository:
    """Persists and queries IssueReport records in Amazon DynamoDB."""

    def __init__(
        self,
        table_name: str,
        region_name: str = "us-east-1",
        dynamodb_resource: Any | None = None,
    ) -> None:
        self.table_name = table_name
        self.region_name = region_name
        resource = dynamodb_resource or boto3.resource("dynamodb", region_name=region_name)
        self.table = resource.Table(table_name)

    def save_issue(self, issue: IssueReport) -> IssueReport:
        """Insert or overwrite an issue item in DynamoDB."""
        item = _to_dynamo(issue.to_storage_dict())
        self.table.put_item(Item=item)
        return issue

    def get_issue(self, issue_id: str) -> IssueReport | None:
        """Fetch a single issue by its primary key."""
        response = self.table.get_item(Key={"issue_id": issue_id})
        item = response.get("Item")
        if not item:
            return None
        return IssueReport.model_validate(_from_dynamo(item))

    def list_issues(
        self,
        status: str | None = None,
        department: str | None = None,
        severity: str | None = None,
        limit: int = 200,
    ) -> list[IssueReport]:
        """Query issues via GSI when filtered by status/department, or scan otherwise."""
        items: list[dict[str, Any]] = []

        if status:
            resp = self.table.query(
                IndexName="status-priority-index",
                KeyConditionExpression=Key("status").eq(status),
                ScanIndexForward=False,
                Limit=limit,
            )
            items = resp.get("Items", [])
        elif department:
            resp = self.table.query(
                IndexName="department-priority-index",
                KeyConditionExpression=Key("assigned_department").eq(department),
                ScanIndexForward=False,
                Limit=limit,
            )
            items = resp.get("Items", [])
        else:
            resp = self.table.scan(Limit=limit)
            items = resp.get("Items", [])
            while "LastEvaluatedKey" in resp and len(items) < limit:
                resp = self.table.scan(
                    ExclusiveStartKey=resp["LastEvaluatedKey"],
                    Limit=limit - len(items),
                )
                items.extend(resp.get("Items", []))

        issues = [IssueReport.model_validate(_from_dynamo(raw)) for raw in items]
        if status:
            issues = [i for i in issues if i.status.value == status]
        if department:
            issues = [i for i in issues if i.assigned_department.value == department]
        if severity:
            issues = [i for i in issues if i.ai_analysis.severity.value == severity]

        issues.sort(key=lambda i: (i.priority_score, i.created_at), reverse=True)
        return issues[:limit]

