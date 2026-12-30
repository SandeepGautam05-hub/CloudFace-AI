# Cloud Deployment Guide — CloudFace AI

This project is split into two services so it deploys cleanly and cheaply:

1. **Frontend (`frontend/`)** → **Vercel** (React + Vite static build, free tier)
2. **Backend (`backend/`)** → **Render**, **Railway**, or **Docker/AWS** (Python FastAPI + InsightFace/ArcFace ONNX + Qdrant)

> **Why not Vercel for the backend?** The backend runs ONNXRuntime with the InsightFace `buffalo_l` pack (~182 MB of models, ~600–1200 MB RAM) and stores vector embeddings, which exceeds serverless function size/memory limits.

---

## Step 1: Push This Project to GitHub

From inside `c:\Users\91888\Desktop\New Project`:

```powershell
git init -b main
git add .
git commit -m "Initial CloudFace AI release"
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

---

## Step 2: Deploy the Backend API

### Option A — Render (Recommended, blueprint included)
1. Go to https://dashboard.render.com → **New +** → **Blueprint**.
2. Connect your GitHub repository. Render automatically detects [`render.yaml`](render.yaml).
3. It provisions a Docker web service (`cloudface-ai-api`) with:
   - Health check at `/api/health`
   - Auto-generated `SECRET_KEY`
   - 5 GB persistent disk mounted at `/app/data` (stores SQLite DB, embedded Qdrant index, uploaded photos, and downloaded ONNX models)
4. Wait for the first deploy to finish and copy your backend URL (e.g. `https://cloudface-ai-api.onrender.com`).

> **Note:** On first boot, the backend downloads `buffalo_l` (~182 MB extracted) once into `/app/data/models`. Check `/api/health` until `"model_ready": true`.

### Option B — Railway
1. Go to https://railway.app → **New Project** → **Deploy from GitHub Repo**.
2. Railway automatically detects [`railway.toml`](railway.toml) (`backend/Dockerfile`).
3. Add a **Volume** mounted at `/app/data`.
4. Set environment variables:
   - `ENVIRONMENT=production`
   - `SECRET_KEY=<long random string>`
   - `DATABASE_URL=sqlite:////app/data/cloudface.db`
   - `QDRANT_MODE=local`
   - `QDRANT_PATH=/app/data/qdrant`
   - `STORAGE_BACKEND=local`
   - `LOCAL_STORAGE_PATH=/app/data/storage`
   - `MODELS_DIR=/app/data/models`
   - `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
5. Generate a public domain in Railway Networking settings and copy the URL.

### Option C — Scale to Cloud DB & S3 (Matches Full Blueprint)
In either Render/Railway or Docker Compose (`docker-compose.yml`), swap to managed services with env vars only — no code changes needed:
- **PostgreSQL** (Neon / Supabase / AWS RDS): set `DATABASE_URL=postgresql://...` (automatically normalized to `postgresql+psycopg://`)
- **Qdrant Cloud**: set `QDRANT_MODE=remote`, `QDRANT_URL=...`, `QDRANT_API_KEY=...`
- **AWS S3**: set `STORAGE_BACKEND=s3`, `AWS_REGION=...`, `AWS_S3_BUCKET=...`, `AWS_ACCESS_KEY_ID=...`, `AWS_SECRET_ACCESS_KEY=...`

---

## Step 3: Deploy the Frontend on Vercel

1. Go to https://vercel.com/new and import the same GitHub repository.
2. Configure the project:
   - **Framework Preset:** Vite
   - **Root Directory:** `frontend`
   - **Environment Variable:**
     - `VITE_API_BASE_URL` = `https://<your-backend-url>` *(no trailing slash)*
3. Click **Deploy**.
4. Copy your live Vercel URL (e.g. `https://cloudface-ai.vercel.app`).

---

## Step 4: Connect CORS (Final Step)

Go back to your Render / Railway backend environment variables and set:

```text
CORS_ORIGINS=https://<your-vercel-app>.vercel.app
```

Redeploy the backend (if required). Open your Vercel URL — the status pill in the header should turn green (**ArcFace Ready**).

---

## Production Security Checklist

- Change or disable demo accounts before sharing publicly (`SEED_DEMO_DATA=false` or set strong `DEMO_ADMIN_PASSWORD` / `DEMO_USER_PASSWORD`).
- Use a strong unique `SECRET_KEY` (Render Blueprint auto-generates one).
- Remember live webcam capture (`getUserMedia`) **requires HTTPS**, which both Vercel and Render/Railway provide automatically.
