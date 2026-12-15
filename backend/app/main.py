from __future__ import annotations

import io
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

BASE = Path(__file__).resolve().parents[1]
STORAGE = BASE / "storage"
MODELS = BASE / "models"
STORAGE.mkdir(exist_ok=True)
MODELS.mkdir(exist_ok=True)
DB = BASE / "inure.sqlite3"
MAX_BYTES = int(os.getenv("INURE_MAX_UPLOAD_BYTES", str(12 * 1024 * 1024)))
ALLOWED = {"image/jpeg", "image/png"}
TASKS = {"cnmc_all", "wbc"}

app = FastAPI(
    title="INURE Analysis API",
    version="1.0.0",
    description="Research prototype for blood-smear image review. Not for clinical diagnosis.",
)
origins = os.getenv("INURE_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in origins.split(",") if x.strip()],
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)
app.mount("/media", StaticFiles(directory=STORAGE), name="media")


def connect() -> sqlite3.Connection:
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init_db() -> None:
    with connect() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS analyses (
                id TEXT PRIMARY KEY, filename TEXT NOT NULL, task TEXT NOT NULL,
                status TEXT NOT NULL, created_at TEXT NOT NULL, image_path TEXT NOT NULL,
                image_width INTEGER NOT NULL, image_height INTEGER NOT NULL,
                quality_json TEXT NOT NULL, prediction_json TEXT NOT NULL,
                review_status TEXT NOT NULL DEFAULT 'pending', review_label TEXT,
                review_notes TEXT NOT NULL DEFAULT '', reviewed_by TEXT NOT NULL DEFAULT '',
                reviewed_at TEXT
            )"""
        )
        # Migrate databases created by earlier INURE builds.
        existing = {r["name"] for r in c.execute("PRAGMA table_info(analyses)")}
        additions = {
            "review_status": "TEXT NOT NULL DEFAULT 'pending'",
            "review_label": "TEXT",
            "review_notes": "TEXT NOT NULL DEFAULT ''",
            "reviewed_by": "TEXT NOT NULL DEFAULT ''",
            "reviewed_at": "TEXT",
        }
        for name, declaration in additions.items():
            if name not in existing:
                c.execute(f"ALTER TABLE analyses ADD COLUMN {name} {declaration}")


init_db()


def checkpoint_info(filename: str) -> dict[str, Any]:
    path = MODELS / filename
    metrics_path = MODELS / ("training_metrics.json" if filename == "cnmc_resnet18.pt" else "bloodmnist_metrics.json")
    metrics = None
    if metrics_path.exists():
        try:
            metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            metrics = None
    return {
        "installed": path.is_file(),
        "filename": filename,
        "size_bytes": path.stat().st_size if path.is_file() else None,
        "metrics_available": metrics is not None,
        "metrics": metrics,
    }


def model_registry() -> dict[str, Any]:
    return {
        "cnmc_all": {
            "name": "C-NMC ALL-related cell classifier",
            "architecture": "ResNet-18",
            "dataset": "C-NMC 2019",
            "task": "Binary classification of individual-cell crops",
            "classes": ["ALL — leukemic B-lymphoblast", "HEM — normal B-lymphoid precursor"],
            "scope": "Not a general WBC classifier and not a whole-smear detector.",
            **checkpoint_info("cnmc_resnet18.pt"),
        },
        "wbc": {
            "name": "BloodMNIST general blood-cell classifier",
            "architecture": "ResNet-18",
            "dataset": "BloodMNIST / MedMNIST",
            "task": "Eight-class image classification",
            "classes": ["basophil", "eosinophil", "erythroblast", "immature granulocytes", "lymphocyte", "monocyte", "neutrophil", "platelet"],
            "scope": "Separate task from C-NMC; input distribution and label definitions must be checked.",
            **checkpoint_info("wbc_classifier.pt"),
        },
    }


def quality_check(image: Image.Image) -> dict[str, Any]:
    gray = np.asarray(image.convert("L"), dtype=np.float32)
    # Discrete Laplacian variance as a rough focus heuristic; not a clinical quality metric.
    lap = -4 * gray + np.roll(gray, 1, 0) + np.roll(gray, -1, 0) + np.roll(gray, 1, 1) + np.roll(gray, -1, 1)
    brightness = float(gray.mean())
    return {
        "dimensions": f"{image.width} × {image.height}",
        "width": image.width,
        "height": image.height,
        "blur_score_heuristic": round(float(lap.var()), 2),
        "brightness_mean": round(brightness, 2),
        "minimum_resolution": image.width >= 64 and image.height >= 64,
        "brightness_in_range": 15 <= brightness <= 245,
        "note": "Heuristic checks only. They do not establish diagnostic suitability or cell identity.",
    }


def load_checkpoint(filename: str, expected_classes: list[str]):
    import torch
    from torchvision import models

    path = MODELS / filename
    if not path.is_file():
        return None, "No trained checkpoint is installed. No model prediction was generated."
    try:
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        if not isinstance(checkpoint, dict) or "state_dict" not in checkpoint:
            return None, "Checkpoint format is unsupported. Expected a checkpoint with state_dict metadata."
        classes = checkpoint.get("classes")
        if classes != expected_classes:
            return None, f"Checkpoint class mapping mismatch. Expected {expected_classes}; found {classes}."
        model = models.resnet18(weights=None)
        model.fc = torch.nn.Linear(model.fc.in_features, len(expected_classes))
        model.load_state_dict(checkpoint["state_dict"])
        model.eval()
        return (model, checkpoint), None
    except Exception as exc:
        return None, f"Checkpoint could not be loaded: {type(exc).__name__}: {exc}"


def run_classifier(image: Image.Image, filename: str, classes: list[str], scope: str):
    loaded, error = load_checkpoint(filename, classes)
    if error:
        return {"available": False, "reason": error, "scope": scope}
    model, metadata = loaded
    try:
        import torch
        from torchvision import transforms

        size = int(metadata.get("image_size", 224))
        mean = metadata.get("mean", [0.485, 0.456, 0.406])
        std = metadata.get("std", [0.229, 0.224, 0.225])
        transform = transforms.Compose([
            transforms.Resize((size, size)),
            transforms.ToTensor(),
            transforms.Normalize(mean, std),
        ])
        with torch.inference_mode():
            probabilities = torch.softmax(model(transform(image.convert("RGB")).unsqueeze(0)), dim=1)[0].tolist()
        index = int(np.argmax(probabilities))
        return {
            "available": True,
            "label": classes[index],
            "confidence": float(probabilities[index]),
            "class_probabilities": {name: float(probabilities[i]) for i, name in enumerate(classes)},
            "model": "ResNet-18",
            "scope": scope,
            "interpretation_note": "Model score is not a clinical probability or diagnosis. Requires independent validation and professional interpretation.",
        }
    except Exception as exc:
        return {"available": False, "reason": f"Inference failed: {type(exc).__name__}: {exc}", "scope": scope}


def predict(task: str, image: Image.Image) -> dict[str, Any]:
    if task == "cnmc_all":
        return run_classifier(
            image,
            "cnmc_resnet18.pt",
            ["ALL", "HEM"],
            "C-NMC 2019 binary single-cell task: ALL vs HEM",
        )
    return run_classifier(
        image,
        "wbc_classifier.pt",
        ["basophil", "eosinophil", "erythroblast", "immature granulocytes", "lymphocyte", "monocyte", "neutrophil", "platelet"],
        "BloodMNIST eight-class image classification",
    )


def serialize(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "filename": row["filename"],
        "task": row["task"],
        "task_label": "ALL-related cell analysis" if row["task"] == "cnmc_all" else "General blood-cell identification",
        "created_at": row["created_at"],
        "status": row["status"],
        "image_url": "/media/" + row["image_path"],
        "image_width": row["image_width"],
        "image_height": row["image_height"],
        "quality": json.loads(row["quality_json"]),
        "prediction": json.loads(row["prediction_json"]),
        "review": {
            "status": row["review_status"],
            "label": row["review_label"],
            "notes": row["review_notes"],
            "reviewed_by": row["reviewed_by"],
            "reviewed_at": row["reviewed_at"],
        },
    }


@app.get("/")
def root():
    return {"service": "INURE API", "docs": "/docs", "health": "/api/health"}


@app.get("/api/health")
def health():
    registry = model_registry()
    return {
        "status": "ok",
        "service": "INURE API",
        "version": app.version,
        "database": "connected",
        "models": {"cnmc_all": registry["cnmc_all"]["installed"], "wbc": registry["wbc"]["installed"]},
        "disclaimer": "Research prototype only; not a diagnostic system.",
    }


@app.get("/api/models")
def models_info():
    return {"models": model_registry(), "whole_smear_detection": {"available": False, "reason": "No whole-smear detector or segmentation model is included."}}


@app.post("/api/analyze")
async def analyze(file: UploadFile = File(...), task: str = Form(...)):
    if task not in TASKS:
        raise HTTPException(400, "Unknown analysis task.")
    if file.content_type not in ALLOWED:
        raise HTTPException(415, "Upload a JPG or PNG image.")
    data = await file.read(MAX_BYTES + 1)
    if not data:
        raise HTTPException(400, "Uploaded file is empty.")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f"Image exceeds the {MAX_BYTES // (1024 * 1024)} MB upload limit.")
    try:
        with Image.open(io.BytesIO(data)) as raw:
            raw.verify()
        with Image.open(io.BytesIO(data)) as raw:
            image = ImageOps.exif_transpose(raw).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(400, "Invalid or unsupported image file.")
    if image.width > 8000 or image.height > 8000:
        raise HTTPException(400, "Image dimensions exceed the supported 8000-pixel limit.")

    quality = quality_check(image)
    prediction = predict(task, image)
    analysis_id = "IN-" + uuid.uuid4().hex[:10].upper()
    extension = ".png" if file.content_type == "image/png" else ".jpg"
    stored_name = analysis_id + extension
    image.save(STORAGE / stored_name, format="PNG" if extension == ".png" else "JPEG", quality=92)
    created = datetime.now(timezone.utc).isoformat()
    status = "completed" if prediction.get("available") else "model_unavailable"
    safe_filename = Path(file.filename or "microscopy-image").name[:180]
    with connect() as c:
        c.execute(
            """INSERT INTO analyses
            (id, filename, task, status, created_at, image_path, image_width, image_height,
             quality_json, prediction_json) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (analysis_id, safe_filename, task, status, created, stored_name, image.width, image.height,
             json.dumps(quality), json.dumps(prediction)),
        )
    return {
        "id": analysis_id,
        "filename": safe_filename,
        "task": task,
        "task_label": "ALL-related cell analysis" if task == "cnmc_all" else "General blood-cell identification",
        "created_at": created,
        "status": status,
        "image_url": "/media/" + stored_name,
        "image_width": image.width,
        "image_height": image.height,
        "quality": quality,
        "prediction": prediction,
        "review": {"status": "pending", "label": None, "notes": "", "reviewed_by": "", "reviewed_at": None},
    }


@app.get("/api/analyses")
def list_analyses(q: str = "", task: str = "", review_status: str = ""):
    clauses, params = [], []
    if q.strip():
        clauses.append("(filename LIKE ? OR id LIKE ?)")
        params.extend([f"%{q.strip()}%", f"%{q.strip()}%"])
    if task in TASKS:
        clauses.append("task=?")
        params.append(task)
    if review_status in {"pending", "reviewed", "flagged"}:
        clauses.append("review_status=?")
        params.append(review_status)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with connect() as c:
        rows = c.execute(f"SELECT * FROM analyses{where} ORDER BY created_at DESC LIMIT 250", params).fetchall()
    return {"items": [serialize(row) for row in rows], "count": len(rows)}


@app.get("/api/analyses/{analysis_id}")
def get_analysis(analysis_id: str):
    with connect() as c:
        row = c.execute("SELECT * FROM analyses WHERE id=?", (analysis_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Analysis not found.")
    return serialize(row)


@app.patch("/api/analyses/{analysis_id}/review")
def update_review(analysis_id: str, payload: dict[str, Any]):
    status = payload.get("status", "reviewed")
    if status not in {"pending", "reviewed", "flagged"}:
        raise HTTPException(400, "Review status must be pending, reviewed or flagged.")
    label = payload.get("label")
    notes = str(payload.get("notes", ""))[:4000]
    reviewer = str(payload.get("reviewed_by", ""))[:120]
    reviewed_at = datetime.now(timezone.utc).isoformat() if status != "pending" else None
    with connect() as c:
        cur = c.execute(
            "UPDATE analyses SET review_status=?, review_label=?, review_notes=?, reviewed_by=?, reviewed_at=? WHERE id=?",
            (status, str(label)[:120] if label else None, notes, reviewer, reviewed_at, analysis_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Analysis not found.")
        row = c.execute("SELECT * FROM analyses WHERE id=?", (analysis_id,)).fetchone()
    return serialize(row)


@app.delete("/api/analyses/{analysis_id}")
def delete_analysis(analysis_id: str):
    with connect() as c:
        row = c.execute("SELECT image_path FROM analyses WHERE id=?", (analysis_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Analysis not found.")
        c.execute("DELETE FROM analyses WHERE id=?", (analysis_id,))
    try:
        (STORAGE / row["image_path"]).unlink(missing_ok=True)
    except OSError:
        pass
    return {"deleted": True, "id": analysis_id}


@app.exception_handler(Exception)
async def unexpected_error_handler(request, exc: Exception):
    # Keep details in server logs; do not leak internals to API clients.
    print(f"Unhandled INURE API error: {type(exc).__name__}: {exc}")
    return JSONResponse(status_code=500, content={"detail": "Unexpected server error. Check the backend terminal for details."})
