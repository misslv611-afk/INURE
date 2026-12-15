"""Smoke tests for the local INURE API. Run: pip install pytest httpx && pytest -q"""
import io
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.main import app  # noqa: E402

client = TestClient(app)


def image_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (128, 128), (120, 80, 100)).save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def test_health_and_model_registry():
    assert client.get("/api/health").status_code == 200
    payload = client.get("/api/models").json()
    assert "cnmc_all" in payload["models"]
    assert "wbc" in payload["models"]


def test_upload_review_and_delete():
    response = client.post(
        "/api/analyze",
        files={"file": ("smoke.png", image_bytes(), "image/png")},
        data={"task": "cnmc_all"},
    )
    assert response.status_code == 200
    record = response.json()
    assert record["status"] in {"completed", "model_unavailable"}
    assert record["quality"]["width"] == 128
    assert record["prediction"]["available"] is False or record["prediction"]["available"] is True

    analysis_id = record["id"]
    review = client.patch(
        f"/api/analyses/{analysis_id}/review",
        json={"status": "reviewed", "label": "inconclusive", "notes": "Smoke test", "reviewed_by": "Test"},
    )
    assert review.status_code == 200
    assert review.json()["review"]["status"] == "reviewed"
    assert client.get(f"/api/analyses/{analysis_id}").status_code == 200
    assert client.delete(f"/api/analyses/{analysis_id}").status_code == 200
    assert client.get(f"/api/analyses/{analysis_id}").status_code == 404


def test_rejects_invalid_task_and_file_type():
    bad_task = client.post(
        "/api/analyze",
        files={"file": ("smoke.png", image_bytes(), "image/png")},
        data={"task": "not-a-task"},
    )
    assert bad_task.status_code == 400
    bad_type = client.post(
        "/api/analyze",
        files={"file": ("note.txt", b"hello", "text/plain")},
        data={"task": "cnmc_all"},
    )
    assert bad_type.status_code == 415
