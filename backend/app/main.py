from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from threading import Thread

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import SessionLocal, init_db
from app.models import Collection, User
from app.routers import admin, auth, collections, images, search, storage
from app.security import hash_password
from app.services.face_engine import get_face_engine
from app.services.indexer import get_indexer
from app.services.storage import get_storage
from app.services.vector_store import get_vector_store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("cloudface")


def _seed_demo_data() -> None:
    if not settings.SEED_DEMO_DATA:
        return
    db = SessionLocal()
    try:
        admin_user = db.query(User).filter(User.email == settings.DEMO_ADMIN_EMAIL.lower()).first()
        if not admin_user:
            admin_user = User(
                email=settings.DEMO_ADMIN_EMAIL.lower(),
                full_name="Event Administrator",
                password_hash=hash_password(settings.DEMO_ADMIN_PASSWORD),
                role="admin",
                authentication_status="active",
            )
            db.add(admin_user)
            db.commit()
            db.refresh(admin_user)
            logger.info("Seeded demo admin account: %s", admin_user.email)

        demo_user = db.query(User).filter(User.email == settings.DEMO_USER_EMAIL.lower()).first()
        if not demo_user:
            demo_user = User(
                email=settings.DEMO_USER_EMAIL.lower(),
                full_name="Guest Attendee",
                password_hash=hash_password(settings.DEMO_USER_PASSWORD),
                role="user",
                authentication_status="active",
            )
            db.add(demo_user)
            db.commit()
            logger.info("Seeded demo user account: %s", demo_user.email)

        if db.query(Collection).count() == 0:
            default_cols = [
                Collection(
                    collection_name="Annual Tech Conference 2026",
                    description="Keynotes, workshops, networking sessions, and group portraits.",
                    event_date="2026-11-18",
                    owner_id=admin_user.user_id,
                    visibility="public",
                ),
                Collection(
                    collection_name="Campus Cultural Fest",
                    description="Stage performances, student candids, and award ceremony highlights.",
                    event_date="2026-10-05",
                    owner_id=admin_user.user_id,
                    visibility="public",
                ),
                Collection(
                    collection_name="Private VIP Reception",
                    description="Restricted album accessible only to explicitly authorized members.",
                    event_date="2026-12-12",
                    owner_id=admin_user.user_id,
                    visibility="restricted",
                ),
            ]
            db.add_all(default_cols)
            db.commit()
            logger.info("Seeded %d starter collections.", len(default_cols))
    finally:
        db.close()


def _warmup_face_engine() -> None:
    try:
        get_face_engine().initialize()
    except Exception as exc:
        logger.warning("Face engine background warmup deferred: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting %s", settings.APP_NAME)
    init_db()
    _seed_demo_data()
    get_storage()
    get_vector_store()
    # Warm up ONNX models in background so the API accepts health/auth requests immediately
    Thread(target=_warmup_face_engine, daemon=True, name="face-model-warmup").start()
    yield
    get_indexer().shutdown()
    logger.info("Shutdown complete.")


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description=(
        "AI-Powered Cloud Face Recognition and Photo Retrieval System. "
        "Capture a face, search authorized cloud collections via ArcFace embeddings & Qdrant vector search, "
        "and retrieve matching photographs securely."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(collections.router)
app.include_router(images.router)
app.include_router(search.router)
app.include_router(admin.router)
app.include_router(storage.router)


@app.get("/api/health", tags=["Health"])
def health_check() -> dict:
    engine = get_face_engine()
    vector_store = get_vector_store()
    st = get_storage()
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "model_ready": engine.is_ready,
        "model_name": engine.model_name,
        "storage_backend": st.backend_name,
        "vector_backend": vector_store.backend_name,
        "indexed_vectors": vector_store.count(),
    }
