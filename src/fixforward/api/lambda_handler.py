"""AWS Lambda + API Gateway backend handler for FixForward."""

from __future__ import annotations

import base64
import json
import logging
from typing import Any

from pydantic import ValidationError

from fixforward.ai.verifier import InvalidImageError
from fixforward.models import IssueCreateRequest, IssueMergeRequest, IssueUpdateRequest, UserRole
from fixforward.services.issue_service import (
    InvalidSubmissionError,
    IssueService,
    PermissionDeniedError,
    create_service_from_settings,
)

logger = logging.getLogger(__name__)

_DEFAULT_SERVICE: IssueService | None = None


def _get_service() -> IssueService:
    global _DEFAULT_SERVICE
    if _DEFAULT_SERVICE is None:
        _DEFAULT_SERVICE = create_service_from_settings()
    return _DEFAULT_SERVICE


def _cors_headers() -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET,POST,PATCH,OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Api-Key,X-Admin-Passcode",
    }


def _resolve_caller_role(event: dict[str, Any], service: IssueService) -> UserRole:
    """Authenticate admin credentials from request headers; defaults to read-only citizen."""
    raw_headers = event.get("headers") or {}
    headers = {str(k).lower(): str(v) for k, v in raw_headers.items()}
    passcode = headers.get("x-admin-passcode", "")
    if not passcode:
        auth = headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            passcode = auth[7:].strip()
    if service.authenticate_admin(passcode):
        return UserRole.ADMIN
    return UserRole.CITIZEN


def _response(status_code: int, body: Any) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": _cors_headers(),
        "body": json.dumps(body, default=str),
    }


def _extract_method_and_path(event: dict[str, Any]) -> tuple[str, str]:
    """Support both API Gateway REST API (v1) and HTTP API (v2) event shapes."""
    if "requestContext" in event and "http" in event["requestContext"]:
        http_ctx = event["requestContext"]["http"]
        method = http_ctx.get("method", "GET").upper()
        path = event.get("rawPath") or http_ctx.get("path", "/")
        return method, path

    method = event.get("httpMethod", "GET").upper()
    path = event.get("path") or event.get("rawPath") or "/"
    return method, path


def _parse_body(event: dict[str, Any]) -> dict[str, Any]:
    raw_body = event.get("body")
    if not raw_body:
        return {}
    if event.get("isBase64Encoded"):
        raw_body = base64.b64decode(raw_body).decode("utf-8")
    if isinstance(raw_body, dict):
        return raw_body
    return json.loads(raw_body)


def handle_request(event: dict[str, Any], service: IssueService) -> dict[str, Any]:
    """Route an API Gateway event to the FixForward IssueService."""
    method, path = _extract_method_and_path(event)
    # Strip optional stage prefix such as /prod or /dev if present before /issues or /health
    for prefix in ("/prod", "/dev", "/stage", "/v1"):
        if path.startswith(prefix + "/") or path == prefix:
            path = path[len(prefix) :] or "/"
            break

    if method == "OPTIONS":
        return _response(200, {"ok": True})

    query_params = event.get("queryStringParameters") or {}

    try:
        # GET /health
        if method == "GET" and path == "/health":
            return _response(
                200,
                {
                    "status": "healthy",
                    "gemini_live": service.analyzer.is_live_enabled,
                    "model": service.analyzer.model_name,
                },
            )

        # GET /analytics
        if method == "GET" and path == "/analytics":
            return _response(200, service.get_analytics())

        # POST /auth/login
        if method == "POST" and path == "/auth/login":
            body = _parse_body(event)
            passcode = str(body.get("passcode", ""))
            if service.authenticate_admin(passcode):
                return _response(200, {"authenticated": True, "role": UserRole.ADMIN.value})
            return _response(401, {"error": "Invalid administrator passcode"})

        # POST /issues/upload-url
        if method == "POST" and path == "/issues/upload-url":
            body = _parse_body(event)
            filename = body.get("filename", "issue.jpg")
            content_type = body.get("content_type", "image/jpeg")
            return _response(200, service.request_upload_url(filename, content_type))

        # POST /issues
        if method == "POST" and path == "/issues":
            body = _parse_body(event)
            req = IssueCreateRequest.model_validate(body)
            issue = service.create_issue(req)
            return _response(201, issue.to_storage_dict())

        # GET /issues
        if method == "GET" and path == "/issues":
            limit_raw = query_params.get("limit", "200")
            try:
                limit = max(1, min(1000, int(limit_raw)))
            except ValueError:
                limit = 200
            issues = service.list_issues(
                status=query_params.get("status"),
                department=query_params.get("department"),
                severity=query_params.get("severity"),
                search=query_params.get("search"),
                limit=limit,
            )
            return _response(200, {"items": [i.to_storage_dict() for i in issues], "count": len(issues)})

        # Routes with /issues/{issue_id}
        parts = [p for p in path.split("/") if p]
        if len(parts) == 2 and parts[0] == "issues":
            issue_id = parts[1]
            if method == "GET":
                issue = service.get_issue(issue_id)
                if issue is None:
                    return _response(404, {"error": f"Issue '{issue_id}' not found"})
                return _response(200, issue.to_storage_dict())

            if method == "PATCH":
                caller_role = _resolve_caller_role(event, service)
                body = _parse_body(event)
                update_req = IssueUpdateRequest.model_validate(body)
                updated = service.update_issue(issue_id, update_req, role=caller_role)
                return _response(200, updated.to_storage_dict())

        if len(parts) == 3 and parts[0] == "issues" and parts[2] == "merge" and method == "POST":
            caller_role = _resolve_caller_role(event, service)
            dup_id = parts[1]
            body = _parse_body(event)
            merge_req = IssueMergeRequest.model_validate(body)
            canonical = service.merge_duplicate(dup_id, merge_req, role=caller_role)
            return _response(200, canonical.to_storage_dict())

        return _response(404, {"error": f"Route not found: {method} {path}"})

    except PermissionDeniedError as exc:
        return _response(403, {"error": str(exc)})
    except InvalidSubmissionError as exc:
        return _response(
            422,
            {
                "error": str(exc),
                "verification": exc.verification.model_dump(mode="json")
                if exc.verification
                else None,
            },
        )
    except InvalidImageError as exc:
        return _response(400, {"error": str(exc)})
    except ValidationError as exc:
        return _response(400, {"error": "Validation failed", "details": exc.errors()})
    except json.JSONDecodeError as exc:
        return _response(400, {"error": f"Invalid JSON body: {exc}"})
    except KeyError as exc:
        return _response(404, {"error": str(exc).strip("'")})
    except ValueError as exc:
        return _response(400, {"error": str(exc)})
    except Exception as exc:  # pragma: no cover - defensive runtime catch
        logger.exception("Unhandled Lambda error")
        return _response(500, {"error": "Internal server error", "detail": str(exc)})


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    """AWS Lambda entrypoint configured in template.yaml."""
    return handle_request(event, _get_service())

