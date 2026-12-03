"""Smoke test for Streamlit application and local FastAPI gateway wrapper."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from fixforward.api.local_api import app


def test_streamlit_app_renders_without_exceptions(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("FIXFORWARD_STORAGE_MODE", "local")
    monkeypatch.setenv("FIXFORWARD_LOCAL_DATA_DIR", str(tmp_path / "ui_store"))
    from fixforward.config import get_settings

    get_settings.cache_clear()

    app_path = Path(__file__).resolve().parents[1] / "src" / "fixforward" / "ui" / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.run()
    assert not at.exception
    rendered = "\n".join(m.value for m in at.markdown)
    assert "FixForward" in rendered
    assert "Gemini API Key" in rendered
    assert "Viewer (Read-Only)" in rendered
    assert "3.1" not in rendered and "flash-lite" not in rendered

    # Navigate to Operations Queue
    at.sidebar.radio[0].set_value("Operations Queue").run()
    assert not at.exception


def test_local_fastapi_health_endpoint() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"
