"""Tests for AWS Lambda + API Gateway request routing."""

from __future__ import annotations

import json

from fixforward.api.lambda_handler import handle_request
from fixforward.services.issue_service import IssueService


def test_lambda_handler_rest_and_http_api_v2_routes(
    local_service: IssueService,
    sample_image_b64: str,
) -> None:
    # HTTP API v2 /health
    health_resp = handle_request(
        {"requestContext": {"http": {"method": "GET", "path": "/health"}}, "rawPath": "/health"},
        local_service,
    )
    assert health_resp["statusCode"] == 200
    assert json.loads(health_resp["body"])["status"] == "healthy"

    # REST API v1 POST /issues
    create_payload = {
        "reporter_name": "Dana",
        "description": "Broken streetlight at 500 Market St bus bay",
        "location": {
            "address": "500 Market St",
            "city_zone": "Downtown",
            "latitude": 37.7897,
            "longitude": -122.4014,
            "public_area_type": "transit_hub",
        },
        "image_base64": sample_image_b64,
        "image_filename": "streetlight.jpg",
    }
    create_resp = handle_request(
        {
            "httpMethod": "POST",
            "path": "/prod/issues",
            "body": json.dumps(create_payload),
        },
        local_service,
    )
    assert create_resp["statusCode"] == 201
    created = json.loads(create_resp["body"])
    issue_id = created["issue_id"]

    # GET /issues/{issue_id}
    get_resp = handle_request(
        {"httpMethod": "GET", "path": f"/issues/{issue_id}"},
        local_service,
    )
    assert get_resp["statusCode"] == 200

    # PATCH /issues/{issue_id} without admin header -> 403 Forbidden
    unauth_patch = handle_request(
        {
            "httpMethod": "PATCH",
            "path": f"/issues/{issue_id}",
            "body": json.dumps({"status": "In Progress", "assigned_to": "Unit 7"}),
        },
        local_service,
    )
    assert unauth_patch["statusCode"] == 403

    # POST /auth/login checks admin passcode
    bad_login = handle_request(
        {"httpMethod": "POST", "path": "/auth/login", "body": json.dumps({"passcode": "wrong"})},
        local_service,
    )
    assert bad_login["statusCode"] == 401
    ok_login = handle_request(
        {
            "httpMethod": "POST",
            "path": "/auth/login",
            "body": json.dumps({"passcode": "fixforward-admin"}),
        },
        local_service,
    )
    assert ok_login["statusCode"] == 200

    # PATCH /issues/{issue_id} with valid Admin passcode -> 200 OK
    patch_resp = handle_request(
        {
            "httpMethod": "PATCH",
            "path": f"/issues/{issue_id}",
            "headers": {"X-Admin-Passcode": "fixforward-admin"},
            "body": json.dumps({"status": "In Progress", "assigned_to": "Unit 7"}),
        },
        local_service,
    )
    assert patch_resp["statusCode"] == 200
    assert json.loads(patch_resp["body"])["status"] == "In Progress"

    # GET /analytics
    analytics_resp = handle_request({"httpMethod": "GET", "path": "/analytics"}, local_service)
    assert analytics_resp["statusCode"] == 200
    assert json.loads(analytics_resp["body"])["total_reports"] == 1

    # Validation error -> 400 and missing ID -> 404
    bad_resp = handle_request({"httpMethod": "POST", "path": "/issues", "body": "{}"}, local_service)
    assert bad_resp["statusCode"] == 400
    not_found = handle_request({"httpMethod": "GET", "path": "/issues/FF-NOPE"}, local_service)
    assert not_found["statusCode"] == 404

