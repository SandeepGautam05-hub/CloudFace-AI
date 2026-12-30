from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AuditLog, Collection, FaceRecord, ImageRecord, SearchJob, User
from app.schemas import AdminStats, AuditLogOut, ImageOut, UserOut, UserRoleUpdate
from app.security import log_audit, require_admin
from app.services.face_engine import get_face_engine
from app.services.indexer import get_indexer
from app.services.storage import get_storage
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api/admin", tags=["Administration"])


@router.get("/stats", response_model=AdminStats)
def get_admin_stats(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> AdminStats:
    total_collections = db.query(func.count(Collection.collection_id)).scalar() or 0
    total_images = db.query(func.count(ImageRecord.image_id)).scalar() or 0
    indexed_images = (
        db.query(func.count(ImageRecord.image_id)).filter(ImageRecord.image_status == "indexed").scalar() or 0
    )
    queued_images = (
        db.query(func.count(ImageRecord.image_id)).filter(ImageRecord.image_status == "queued").scalar() or 0
    )
    processing_images = (
        db.query(func.count(ImageRecord.image_id)).filter(ImageRecord.image_status == "processing").scalar() or 0
    )
    failed_images = (
        db.query(func.count(ImageRecord.image_id)).filter(ImageRecord.image_status == "failed").scalar() or 0
    )
    total_faces = db.query(func.count(FaceRecord.face_id)).scalar() or 0
    total_users = db.query(func.count(User.user_id)).scalar() or 0
    total_searches = db.query(func.count(SearchJob.request_id)).scalar() or 0
    avg_indexing_ms = db.query(func.avg(ImageRecord.indexing_ms)).filter(ImageRecord.indexing_ms.isnot(None)).scalar()

    vector_store = get_vector_store()
    storage = get_storage()
    engine = get_face_engine()

    db_backend = "postgresql" if settings.DATABASE_URL.startswith("postgresql") else "sqlite"

    return AdminStats(
        total_collections=int(total_collections),
        total_images=int(total_images),
        indexed_images=int(indexed_images),
        queued_images=int(queued_images),
        processing_images=int(processing_images),
        failed_images=int(failed_images),
        total_faces=int(total_faces),
        total_vectors=vector_store.count(),
        total_users=int(total_users),
        total_searches=int(total_searches),
        avg_indexing_ms=round(float(avg_indexing_ms), 1) if avg_indexing_ms is not None else None,
        storage_backend=storage.backend_name,
        vector_backend=vector_store.backend_name,
        database_backend=db_backend,
        model_ready=engine.is_ready,
        model_name=engine.model_name,
    )


@router.get("/jobs", response_model=list[ImageOut])
def list_indexing_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[ImageOut]:
    query = db.query(ImageRecord).order_by(ImageRecord.uploaded_at.desc())
    if status_filter and status_filter != "all":
        query = query.filter(ImageRecord.image_status == status_filter)
    images = query.limit(limit).all()
    storage = get_storage()
    return [
        ImageOut(
            image_id=img.image_id,
            original_filename=img.original_filename,
            collection_id=img.collection_id,
            collection_name=img.collection.collection_name if img.collection else None,
            uploaded_at=img.uploaded_at,
            image_status=img.image_status,
            access_policy=img.access_policy,
            width=img.width,
            height=img.height,
            file_size=img.file_size,
            face_count=img.face_count,
            error_message=img.error_message,
            indexing_ms=img.indexing_ms,
            preview_url=storage.get_signed_url(img.storage_key, filename=img.original_filename),
            download_url=storage.get_signed_url(img.storage_key, download=True, filename=img.original_filename),
            faces=[],
        )
        for img in images
    ]


@router.post("/reindex")
def reindex_failed_or_all(
    only_failed: bool = Query(default=True),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    query = db.query(ImageRecord)
    if only_failed:
        query = query.filter(ImageRecord.image_status == "failed")
    images = query.all()
    indexer = get_indexer()
    for img in images:
        img.image_status = "queued"
        img.error_message = None
    db.commit()
    for img in images:
        indexer.enqueue(img.image_id)
    log_audit(
        db,
        action="admin.reindex",
        resource_type="system",
        user=admin,
        details={"count": len(images), "only_failed": only_failed},
    )
    return {"queued": len(images), "only_failed": only_failed}


@router.get("/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[UserOut]:
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [UserOut.model_validate(u) for u in users]


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user_role(
    user_id: str,
    payload: UserRoleUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> UserOut:
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    target.role = payload.role
    target.authentication_status = payload.authentication_status
    db.commit()
    db.refresh(target)
    log_audit(
        db,
        action="admin.user.update",
        resource_type="user",
        resource_id=target.user_id,
        user=admin,
        details={"role": target.role, "status": target.authentication_status},
    )
    return UserOut.model_validate(target)


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[AuditLogOut]:
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [AuditLogOut.model_validate(l) for l in logs]
