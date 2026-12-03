"""API handlers for AWS Lambda and local development."""

from fixforward.api.lambda_handler import handle_request, lambda_handler

__all__ = ["handle_request", "lambda_handler"]

