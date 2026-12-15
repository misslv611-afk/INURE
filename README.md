# INURE — blood-smear image review research prototype

**Tagline:** See cells more clearly.

INURE is a local-first software prototype for microscopy image intake, basic technical image checks, task-specific model inference when trained weights are installed, analysis history, and human review notes.

> **Safety:** INURE is not a medical device and is not validated for clinical use. It does not diagnose leukemia or any other disease. Do not use its output to make patient-care decisions. A qualified professional and appropriate laboratory workflow remain responsible for interpretation.

## What is included

- React + Vite responsive workspace.
- FastAPI backend with image upload validation and basic quality heuristics.
- SQLite record storage and local image storage.
- Live model registry endpoint (`/api/models`) that reports checkpoint and metrics-file status.
- Separate inference routes for the C-NMC ALL/HEM task and BloodMNIST eight-class task. Each remains unavailable until its compatible checkpoint is trained and installed.
- Searchable analysis history, record deletion, human review notes, and browser-printable report view.
- Training scripts for the two separate research tasks.
- API docs at `/docs` and a health endpoint at `/api/health`.

## Requirements

- Node.js 20 LTS or newer recommended.
- Python 3.11 or 3.12 recommended for the ML environment. The API uses a smaller dependency set and may run on newer Python versions if wheels are available.
- Windows PowerShell instructions are below.

## Run locally on Windows

Open two PowerShell terminals.

### 1. Backend (terminal 1)

```powershell
cd INURE\backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

If Python 3.12 is not installed, install it from python.org and reopen PowerShell. You can use `python -m venv .venv` if your default Python version works with the dependencies.

### 2. Frontend (terminal 2)

```powershell
cd INURE\frontend
npm install
npm run dev
```

Open **http://localhost:5173**. Keep both terminals open.

### API endpoints

| Endpoint | Purpose |
|---|---|
| `GET /` | API welcome response |
| `GET /api/health` | API/database/checkpoint status |
| `GET /api/models` | Model registry and training-metric file status |
| `POST /api/analyze` | Upload image and run the selected task if its model exists |
| `GET /api/analyses` | List records; supports `q`, `task`, and `review_status` query parameters |
| `GET /api/analyses/{id}` | Fetch one record |
| `PATCH /api/analyses/{id}/review` | Save local human review fields |
| `DELETE /api/analyses/{id}` | Delete record and associated stored image |

Interactive API documentation: **http://localhost:8000/docs**.

## Model status and training

No trained weights are shipped in this repository. This is intentional: no dataset was supplied, no training run was performed, and no measured performance results are being fabricated. Until a compatible checkpoint is installed, upload and quality checks work, but model inference is explicitly unavailable.

### Task A — C-NMC 2019 (ALL vs HEM)

This dataset task is binary classification of individual-cell images:

- `ALL`: leukemic B-lymphoblast
- `HEM`: normal B-lymphoid precursor

It is **not** a general white blood cell classifier. Obtain the dataset from the official TCIA collection and follow its terms and prescribed subject-level split guidance: https://www.cancerimagingarchive.net/collection/c-nmc-2019/

Prepare this structure after checking labels and ensuring no subject appears in both splits:

```text
ml/data/cnmc/
  train/
    ALL/  # individual-cell images
    HEM/
  val/
    ALL/
    HEM/
```

Install ML dependencies in a separate Python 3.11/3.12 environment:

```powershell
cd INURE\ml
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python train.py --data-dir data/cnmc --epochs 8 --batch-size 32
```

Optional ImageNet initialization (downloads pretrained weights):

```powershell
python train.py --data-dir data/cnmc --epochs 8 --pretrained
```

The script selects a checkpoint using validation macro-F1 and writes `backend/models/cnmc_resnet18.pt` plus `training_metrics.json`. Do not use a challenge test split for model selection. Confirm the dataset's actual split requirements before training.

### Task B — BloodMNIST (eight classes)

BloodMNIST is a separate eight-class image classification task distributed through MedMNIST: https://medmnist.com/

The training script downloads the official MedMNIST train/validation/test splits when run. Review the dataset's license, terms, image properties and intended scope before use.

```powershell
cd INURE\ml
# Activate the ML environment created above
python train_bloodmnist.py --epochs 8 --batch-size 64
```

Optional ImageNet initialization:

```powershell
python train_bloodmnist.py --epochs 8 --pretrained
```

The script selects by validation macro-F1, then evaluates once on the official test split and writes `backend/models/wbc_classifier.pt` and `bloodmnist_metrics.json`.

**Important:** The BloodMNIST class list and preprocessing must match the saved checkpoint metadata. Dataset performance does not establish performance on images from different microscopes, staining protocols or patient populations.

## Whole-smear analysis is not included

Both included model pipelines classify a single input image/crop. They do not find, count, localize or segment cells in a complete smear field. Whole-smear functionality requires a separate object-detection/segmentation dataset with full-field images and bounding-box or mask annotations, plus its own model, evaluation and UI workflow.

## Data and privacy notes

- This prototype stores images in `backend/storage/` and metadata in `backend/inure.sqlite3`.
- The history and review functions are local and unauthenticated. They are suitable only for controlled demonstrations with non-identifiable sample images.
- Do not expose the backend publicly or upload patient-identifiable data.
- Before multi-user or real laboratory deployment, implement authentication, authorization, encryption in transit and at rest, audit trails, retention/deletion policy, secure backups, monitoring and applicable privacy/regulatory review.

## Current limitations

- No model weights or training metrics are included initially.
- Brightness and blur scores are simple image heuristics, not clinical quality assessment.
- No whole-smear detector, cell segmentation, cell counting, microscope integration or continuous real-time feed.
- Human review fields are not an authenticated electronic signature.
- Browser print is a convenience report, not a validated clinical report format.
- No clinical validation, regulatory clearance or external cohort validation has been performed.

## Troubleshooting

- `npm ERR! enoent package.json`: run npm commands inside `INURE\frontend`, not the project root.
- `uvicorn not recognized`: activate the backend `.venv`, then run `python -m pip install -r requirements.txt` and `python -m uvicorn app.main:app --reload --port 8000`.
- Frontend says service unavailable: keep the backend terminal running and verify `http://localhost:8000/api/health`.
- PowerShell blocks activation: run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again.
- Model unavailable: this is expected until the matching training script has produced the checkpoint in `backend/models/`.

## Project structure

```text
INURE/
  frontend/                 React + Vite application
  backend/                  FastAPI API, SQLite and local image storage
    app/main.py
    models/                  Put trained checkpoints here
    storage/                 Uploaded demo images (git-ignored)
  ml/                       Separate model training pipelines
    train.py                C-NMC ALL/HEM baseline
    train_bloodmnist.py     BloodMNIST eight-class baseline
  research/                 Technical scope and references
```

## Run backend smoke tests

With the backend virtual environment active:

```powershell
pip install -r tests\requirements-test.txt
python -m pytest -q tests
```

The included tests exercise health/model registry, image upload, history retrieval, review saving, deletion and invalid-input handling. They are software smoke tests, not model or clinical validation.
