# CloudFace AI — Cloud Face Recognition & Photo Retrieval System

Full-stack implementation of the **AI-Powered Cloud Face Recognition and Photo Retrieval System** blueprint.

> **Project Vision:** *Capture a face, search the cloud, and discover the photographs in which that person appears.*

## Architecture & Stack

| Component | Technology | Local Default | Cloud / Production Ready |
| :--- | :--- | :--- | :--- |
| **Frontend** | React 18, Vite, Tailwind CSS v4, Lucide | `http://localhost:5173` | Vercel (`frontend/vercel.json`) |
| **Backend API** | Python 3.12, FastAPI, SQLAlchemy | `http://localhost:8000` | Docker (`backend/Dockerfile`) |
| **Face AI Engine** | InsightFace `buffalo_l` (**SCRFD** + 5-pt alignment + **ArcFace R50** 512-D) via ONNXRuntime + OpenCV | Auto-downloads ONNX pack on startup | CPU or CUDA GPU |
| **Vector Database** | Qdrant (`qdrant-client`) | Embedded local persistence (`backend/data/qdrant`) | Remote Qdrant / Qdrant Cloud |
| **Relational DB** | SQLAlchemy ORM | SQLite (`backend/data/cloudface.db`) | PostgreSQL (`DATABASE_URL`) |
| **Object Storage** | Pluggable `StorageBackend` | Short-lived HMAC-signed local disk URLs | AWS S3 presigned URLs (`STORAGE_BACKEND=s3`) |
| **Auth & Security** | scrypt password hashing, JWT Bearer auth, RBAC, audit logs, search rate limiter | Enabled | Configurable via `.env` |

## Quick Start (Local — Zero Docker Needed)

### 1. Start Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
- Interactive API docs: `http://127.0.0.1:8000/docs`
- On first startup, the backend automatically downloads the official InsightFace `buffalo_l` ONNX models (`det_10g.onnx` and `w600k_r50.onnx`) in the background into `backend/data/models/buffalo_l/`.

### 2. Start Frontend (in a second terminal)
```powershell
cd frontend
npm run dev
```
- Web app: `http://localhost:5173`

### Demo Accounts (seeded automatically when `SEED_DEMO_DATA=true`)
- **Admin:** `admin@cloudface.app` / `Admin@1234` (upload photos, create collections, manage permissions, retry failed jobs, view audit logs)
- **Guest User:** `user@cloudface.app` / `User@1234` (search public collections & any restricted collections granted by an admin)

## Core API Endpoints (Blueprint Section 9)

- `POST /api/search-face` — Accept live-captured or uploaded reference face (in-memory only), search authorized Qdrant embeddings, return deduplicated matches with signed URLs & latency breakdown.
- `POST /api/search-face/detect` — Pre-detect faces in a reference photo so users can pick a specific person from a group reference image.
- `GET /api/search/status/{request_id}` — Check status & metrics of a search request.
- `POST /api/images/upload` — Admin upload & queue background face detection/indexing.
- `GET /api/images/{image_id}` — Retrieve metadata, detected faces, and short-lived signed preview/download URLs.
- `DELETE /api/images/{image_id}` — Cascading deletion of image, `face_records`, and Qdrant vectors.
- `GET /api/collections` — List collections authorized for the current user.

## Cloud Deployment (Docker Compose / AWS S3 / PostgreSQL)

1. Copy `backend/.env.example` to `backend/.env` and configure production secrets, `DATABASE_URL`, `QDRANT_URL`, and `AWS_S3_BUCKET`.
2. Run:
   ```bash
   docker compose up --build -d
   ```

## Evaluation Script (Blueprint Section 14)

Measure Precision, Recall, F1, indexing speed, and query latency on a consented folder-per-person dataset:
```powershell
cd backend
.\.venv\Scripts\python.exe scripts/evaluate.py --dataset ./path/to/dataset --threshold 0.40
```

## Privacy & Security Highlights
- **Camera Consent Gate:** Search requires explicit biometric consent confirmation.
- **No Reference Persistence:** Reference images submitted to `/api/search-face` are decoded and embedded strictly in memory and discarded immediately.
- **Short-Lived Signed URLs:** Local images are served only via HMAC-SHA256 expiring tokens; S3 backend generates expiring presigned URLs.
- **Collection-Level Access Control:** Qdrant searches are pre-filtered to only the `collection_id`s the user is authorized to access.
- **Audit Logging & Rate Limiting:** Sensitive actions and searches are logged; search endpoints enforce per-user/IP rate limits.
