"""Local FastAPI server wrapping the Lambda handler for local API Gateway testing."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from fixforward.api.lambda_handler import handle_request
from fixforward.services.issue_service import create_service_from_settings

app = FastAPI(title="FixForward Local API Gateway Emulator", version="0.1.0")
_service = create_service_from_settings()


@app.api_route("/{full_path:path}", methods=["GET", "POST", "PATCH", "OPTIONS"])
async def proxy_to_lambda(full_path: str, request: Request) -> JSONResponse:
    raw_body = await request.body()
    event: dict[str, Any] = {
        "httpMethod": request.method,
        "path": "/" + full_path.lstrip("/"),
        "queryStringParameters": dict(request.query_params),
        "body": raw_body.decode("utf-8") if raw_body else None,
        "isBase64Encoded": False,
    }
    resp = handle_request(event, _service)
    import json

    return JSONResponse(
        status_code=resp["statusCode"],
        content=json.loads(resp["body"]),
        headers={k: v for k, v in resp["headers"].items() if k.lower() != "content-type"},
    )

