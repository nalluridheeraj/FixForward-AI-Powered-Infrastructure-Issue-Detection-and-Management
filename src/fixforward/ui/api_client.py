"""Client abstraction allowing the Streamlit UI to talk to API Gateway or local IssueService."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import requests

from fixforward.config import Settings
from fixforward.models import (
    IssueCreateRequest,
    IssueMergeRequest,
    IssueReport,
    IssueUpdateRequest,
    UserRole,
)
from fixforward.services.issue_service import (
    InvalidSubmissionError,
    IssueService,
    PermissionDeniedError,
    create_service_from_settings,
)


class FixForwardClient:
    """Unified client for local/AWS direct service mode or remote API Gateway mode."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._service: IssueService | None = None
        if settings.storage_mode != "api":
            self._service = create_service_from_settings(settings)

    @property
    def is_api_mode(self) -> bool:
        return self.settings.storage_mode == "api" and bool(self.settings.api_base_url)

    def _headers(self, admin_passcode: str = "") -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.settings.api_key:
            headers["x-api-key"] = self.settings.api_key
        if admin_passcode:
            headers["X-Admin-Passcode"] = admin_passcode
        return headers

    def verify_admin_passcode(self, passcode: str) -> bool:
        if self.is_api_mode:
            resp = requests.post(
                self._url("/auth/login"),
                json={"passcode": passcode},
                headers=self._headers(),
                timeout=15,
            )
            return resp.status_code == 200
        assert self._service is not None
        return self._service.authenticate_admin(passcode)

    def _url(self, path: str) -> str:
        return f"{self.settings.api_base_url.rstrip('/')}/{path.lstrip('/')}"

    def health(self) -> dict[str, Any]:
        if self.is_api_mode:
            resp = requests.get(self._url("/health"), headers=self._headers(), timeout=15)
            resp.raise_for_status()
            return resp.json()
        assert self._service is not None
        return {
            "status": "healthy",
            "gemini_live": self._service.analyzer.is_live_enabled,
            "model": self._service.analyzer.model_name,
        }

    def create_issue(self, req: IssueCreateRequest) -> IssueReport:
        if self.is_api_mode:
            resp = requests.post(
                self._url("/issues"),
                json=req.model_dump(mode="json"),
                headers=self._headers(),
                timeout=60,
            )
            if resp.status_code == 422:
                data = resp.json()
                raise InvalidSubmissionError(data.get("error", "Submission rejected"))
            if resp.status_code == 400:
                data = resp.json()
                raise ValueError(data.get("error", "Invalid submission"))
            resp.raise_for_status()
            return IssueReport.model_validate(resp.json())
        assert self._service is not None
        return self._service.create_issue(req)

    def list_issues(
        self,
        status: str | None = None,
        department: str | None = None,
        severity: str | None = None,
        search: str | None = None,
        limit: int = 200,
    ) -> list[IssueReport]:
        if self.is_api_mode:
            params: dict[str, Any] = {"limit": limit}
            if status:
                params["status"] = status
            if department:
                params["department"] = department
            if severity:
                params["severity"] = severity
            if search:
                params["search"] = search
            resp = requests.get(
                self._url("/issues"),
                params=params,
                headers=self._headers(),
                timeout=20,
            )
            resp.raise_for_status()
            payload = resp.json()
            return [IssueReport.model_validate(item) for item in payload.get("items", [])]
        assert self._service is not None
        return self._service.list_issues(
            status=status,
            department=department,
            severity=severity,
            search=search,
            limit=limit,
        )

    def get_issue(self, issue_id: str) -> IssueReport | None:
        if self.is_api_mode:
            resp = requests.get(
                self._url(f"/issues/{issue_id}"),
                headers=self._headers(),
                timeout=15,
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return IssueReport.model_validate(resp.json())
        assert self._service is not None
        return self._service.get_issue(issue_id)

    def update_issue(
        self,
        issue_id: str,
        update: IssueUpdateRequest,
        role: UserRole = UserRole.CITIZEN,
        admin_passcode: str = "",
    ) -> IssueReport:
        if self.is_api_mode:
            resp = requests.patch(
                self._url(f"/issues/{issue_id}"),
                json=update.model_dump(mode="json", exclude_none=True),
                headers=self._headers(admin_passcode=admin_passcode),
                timeout=20,
            )
            if resp.status_code == 403:
                raise PermissionDeniedError(resp.json().get("error", "Admin access required"))
            resp.raise_for_status()
            return IssueReport.model_validate(resp.json())
        assert self._service is not None
        return self._service.update_issue(issue_id, update, role=role)

    def merge_duplicate(
        self,
        duplicate_id: str,
        merge_req: IssueMergeRequest,
        role: UserRole = UserRole.CITIZEN,
        admin_passcode: str = "",
    ) -> IssueReport:
        if self.is_api_mode:
            resp = requests.post(
                self._url(f"/issues/{duplicate_id}/merge"),
                json=merge_req.model_dump(mode="json"),
                headers=self._headers(admin_passcode=admin_passcode),
                timeout=20,
            )
            if resp.status_code == 403:
                raise PermissionDeniedError(resp.json().get("error", "Admin access required"))
            resp.raise_for_status()
            return IssueReport.model_validate(resp.json())
        assert self._service is not None
        return self._service.merge_duplicate(duplicate_id, merge_req, role=role)

    def get_analytics(self) -> dict[str, Any]:
        if self.is_api_mode:
            resp = requests.get(self._url("/analytics"), headers=self._headers(), timeout=20)
            resp.raise_for_status()
            return resp.json()
        assert self._service is not None
        return self._service.get_analytics()

    def load_image_for_display(self, issue: IssueReport) -> bytes | str | None:
        """Return image bytes (local) or presigned URL (S3/API) for st.image."""
        if not issue.image_key and not issue.image_url:
            return None
        if self._service is not None and issue.image_key and self.settings.storage_mode == "local":
            try:
                return self._service.get_image_bytes(issue.image_key)
            except Exception:
                if issue.image_url and Path(issue.image_url).exists():
                    return issue.image_url
        return issue.image_url

