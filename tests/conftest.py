"""Pytest fixtures for FixForward test suite."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import pytest
from PIL import Image

from fixforward.ai.duplicate_detector import DuplicateDetector
from fixforward.ai.gemini_analyzer import GeminiIssueAnalyzer
from fixforward.services.issue_service import IssueService
from fixforward.storage.local_store import LocalImageStore, LocalIssueRepository


@pytest.fixture()
def sample_image_bytes() -> bytes:
    img = Image.new("RGB", (64, 64), color=(180, 60, 40))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture()
def sample_image_b64(sample_image_bytes: bytes) -> str:
    return base64.b64encode(sample_image_bytes).decode("utf-8")


@pytest.fixture()
def local_service(tmp_path: Path) -> IssueService:
    analyzer = GeminiIssueAnalyzer(api_key="")
    detector = DuplicateDetector(
        radius_meters=150.0,
        similarity_threshold=0.60,
        analyzer=analyzer,
    )
    return IssueService(
        repository=LocalIssueRepository(tmp_path),
        image_store=LocalImageStore(tmp_path),
        analyzer=analyzer,
        duplicate_detector=detector,
    )

