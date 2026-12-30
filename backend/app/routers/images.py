from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Collection, ImageRecord, User
from app.schemas import FaceRecordOut, ImageOut, ImageUploadResponse
from app.security import (
    get_current_user,
    get_optional_user,
    log_audit,
    require_admin,
    user_can_access_collection,
)
from app.services.face_engine import decode_image_bytes
from app.services.indexer import get_indexer
from app.services.storage import get_storage
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api", tags=["Images"])

ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _serialize_image(image: ImageRecord, can_download: bool = True, include_faces: bool = False) -> ImageOut:
    storage = get_storage()
    preview_url = storage.get_signed_url(image.storage_key, download=False, filename=image.original_filename)
    download_url = (
        storage.get_signed_url(image.storage_key, download=True, filename=image.original_filename)
        if can_download
        else None
    )
    faces = [FaceRecordOut.model_validate(f) for f in image.faces] if include_faces else []
    return ImageOut(
        image_id=image.image_id,
        original_filename=image.original_filename,
        collection_id=image.collection_id,
        collection_name=image.collection.collection_name if image.collection else None,
        uploaded_at=image.uploaded_at,
        image_status=image.image_status,
        access_policy=image.access_policy,
        width=image.width,
        height=image.height,
        file_size=image.file_size,
        face_count=image.face_count,
        error_message=image.error_message,
        indexing_ms=image.indexing_ms,
        preview_url=preview_url,
        download_url=download_url,
        faces=faces,
    )


@router.post("/images/upload", response_model=ImageUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_image(
    file: UploadFile = File(...),
    collection_id: str = Form(...),
    access_policy: str = Form("inherit"),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> ImageUploadResponse:
    col = db.get(Collection, collection_id)
    if not col:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target collection not found.")

    if access_policy not in {"inherit", "public", "restricted", "private"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid access_policy value.")

    filename = Path(file.filename or "upload.jpg").name
    ext = Path(filename).suffix.lower() or ".jpg"
    if file.content_type not in ALLOWED_CONTENT_TYPES and ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Upload JPEG, PNG, or WebP.",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds max upload size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    # Validate image is readable and grab initial dimensions
    try:
        bgr = decode_image_bytes(raw_bytes)
        height, width = bgr.shape[:2]
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    image_id = str(uuid.uuid4())
    storage_ext = ext if ext in ALLOWED_EXTENSIONS else ".jpg"
    storage_key = f"{settings.AWS_S3_PREFIX}/{collection_id}/{image_id}{storage_ext}"
    content_type = file.content_type if file.content_type in ALLOWED_CONTENT_TYPES else "image/jpeg"

    storage = get_storage()
    storage.save(storage_key, raw_bytes, content_type=content_type)

    record = ImageRecord(
        image_id=image_id,
        original_filename=filename,
        storage_key=storage_key,
        content_type=content_type,
        file_size=len(raw_bytes),
        width=int(width),
        height=int(height),
        collection_id=collection_id,
        uploaded_by=user.user_id,
        image_status="queued",
        access_policy=access_policy,
    )
    db.add(record)
    db.commit()

    get_indexer().enqueue(image_id)
    log_audit(
        db,
        action="image.upload",
        resource_type="image",
        resource_id=image_id,
        user=user,
        details={"filename": filename, "collection_id": collection_id, "size": len(raw_bytes)},
    )

    return ImageUploadResponse(
        image_id=image_id,
        collection_id=collection_id,
        original_filename=filename,
        image_status="queued",
        message="Image uploaded and queued for automatic face detection and indexing.",
    )


@router.get("/collections/{collection_id}/images", response_model=list[ImageOut])
def list_collection_images(
    collection_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> list[ImageOut]:
    col = db.get(Collection, collection_id)
    if not col:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found.")
    can_view, can_download = user_can_access_collection(db, user, col)
    if not can_view:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    images = (
        db.query(ImageRecord)
        .filter(ImageRecord.collection_id == collection_id)
        .order_by(ImageRecord.uploaded_at.desc())
        .all()
    )
    return [_serialize_image(img, can_download=can_download, include_faces=True) for img in images]


@router.get("/images/{image_id}", response_model=ImageOut)
def get_image(
    image_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> ImageOut:
    image = db.get(ImageRecord, image_id)
    if not image:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found.")

    can_view, can_download = user_can_access_collection(db, user, image.collection)
    if not can_view:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this image.")

    return _serialize_image(image, can_download=can_download, include_faces=True)


@router.post("/images/{image_id}/retry", response_model=ImageUploadResponse)
def retry_image_indexing(
    image_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> ImageUploadResponse:
    image = db.get(ImageRecord, image_id)
    if not image:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found.")
    image.image_status = "queued"
    image.error_message = None
    db.commit()

    get_indexer().enqueue(image_id)
    log_audit(
        db,
        action="image.retry",
        resource_type="image",
        resource_id=image_id,
        user=user,
    )
    return ImageUploadResponse(
        image_id=image.image_id,
        collection_id=image.collection_id,
        original_filename=image.original_filename,
        image_status="queued",
        message="Image re-queued for indexing.",
    )


@router.delete("/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_image(
    image_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    image = db.get(ImageRecord, image_id)
    if not image:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found.")
    if user.role != "admin" and image.collection.owner_id != user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this image.",
        )

    storage = get_storage()
    vector_store = get_vector_store()

    # Delete Qdrant embeddings first, then stored file, then DB cascade
    vector_store.delete_by_image_id(image_id)
    try:
        storage.delete(image.storage_key)
    except Exception:
        pass

    filename = image.original_filename
    collection_id = image.collection_id
    db.delete(image)
    db.commit()

    log_audit(
        db,
        action="image.delete",
        resource_type="image",
        resource_id=image_id,
        user=user,
        details={"filename": filename, "collection_id": collection_id},
    )
