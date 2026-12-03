"""Local filesystem storage backend for running FixForward without AWS credentials."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fixforward.models import IssueReport


class LocalImageStore:
    """Stores uploaded issue images on the local filesystem."""

    def __init__(self, base_dir: Path) -> None:
        self.images_dir = Path(base_dir) / "images"
        self.images_dir.mkdir(parents=True, exist_ok=True)

    def upload_image(
        self,
        issue_id: str,
        image_bytes: bytes,
        filename: str = "issue.jpg",
        content_type: str = "image/jpeg",
    ) -> tuple[str, str]:
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", filename or "issue.jpg")[:80]
        rel_key = f"{issue_id}_{safe_name}"
        target = self.images_dir / rel_key
        target.write_bytes(image_bytes)
        return rel_key, str(target.resolve())

    def get_image_bytes(self, key: str) -> bytes:
        target = self.images_dir / Path(key).name
        if not target.exists():
            # Also support nested relative keys
            alt = self.images_dir / key
            if alt.exists():
                return alt.read_bytes()
            raise FileNotFoundError(f"Local image not found for key: {key}")
        return target.read_bytes()

    def create_presigned_view_url(self, key: str) -> str:
        return str((self.images_dir / key).resolve())

    def create_presigned_upload_url(
        self,
        issue_id: str,
        filename: str = "issue.jpg",
        content_type: str = "image/jpeg",
    ) -> dict[str, Any]:
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", filename or "issue.jpg")[:80]
        key = f"{issue_id}_{safe_name}"
        return {
            "issue_id": issue_id,
            "s3_key": key,
            "upload_url": f"local://{self.images_dir.resolve()}/{key}",
            "expires_in": 900,
        }


class LocalIssueRepository:
    """JSON-backed local repository mirroring DynamoDBIssueRepository."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.db_file = self.base_dir / "issues.json"
        if not self.db_file.exists():
            self.db_file.write_text("{}", encoding="utf-8")

    def _read_all(self) -> dict[str, dict[str, Any]]:
        raw = self.db_file.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else {}

    def _write_all(self, data: dict[str, dict[str, Any]]) -> None:
        self.db_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def save_issue(self, issue: IssueReport) -> IssueReport:
        data = self._read_all()
        data[issue.issue_id] = issue.to_storage_dict()
        self._write_all(data)
        return issue

    def get_issue(self, issue_id: str) -> IssueReport | None:
        data = self._read_all()
        raw = data.get(issue_id)
        if not raw:
            return None
        return IssueReport.model_validate(raw)

    def list_issues(
        self,
        status: str | None = None,
        department: str | None = None,
        severity: str | None = None,
        limit: int = 200,
    ) -> list[IssueReport]:
        data = self._read_all()
        issues = [IssueReport.model_validate(item) for item in data.values()]
        if status:
            issues = [i for i in issues if i.status.value == status]
        if department:
            issues = [i for i in issues if i.assigned_department.value == department]
        if severity:
            issues = [i for i in issues if i.ai_analysis.severity.value == severity]
        issues.sort(key=lambda i: (i.priority_score, i.created_at), reverse=True)
        return issues[:limit]

