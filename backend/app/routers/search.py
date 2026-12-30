from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import ImageRecord, SearchJob, User
from app.schemas import (
    DetectedFacePreview,
    SearchLatencyMetrics,
    SearchMatch,
    SearchResponse,
    SearchStatusResponse,
)
from app.security import (
    get_accessible_collections,
    get_client_key,
    get_optional_user,
    log_audit,
    search_rate_limiter,
    user_can_access_collection,
)
from app.services.face_engine import decode_image_bytes, encode_crop_data_url, get_face_engine
from app.services.storage import get_storage
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api", tags=["Face Search"])


@router.post("/search-face/detect", response_model=list[DetectedFacePreview])
async def detect_reference_faces(
    request: Request,
    file: UploadFile = File(...),
    user: User | None = Depends(get_optional_user),
) -> list[DetectedFacePreview]:
    """Pre-check a reference photo in memory to detect faces and allow user selection if multiple appear."""
    search_rate_limiter.check(get_client_key(request, user))
    raw_bytes = await file.read()
    if not raw_bytes or len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid image size (max {settings.MAX_UPLOAD_SIZE_MB} MB).",
        )
    try:
        bgr = decode_image_bytes(raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    engine = get_face_engine()
    faces = engine.detect_and_embed(bgr, include_crop=False)
    previews: list[DetectedFacePreview] = []
    for idx, f in enumerate(faces):
        x1, y1, x2, y2 = f.bbox
        previews.append(
            DetectedFacePreview(
                index=idx,
                bounding_box={"x1": x1, "y1": y1, "x2": x2, "y2": y2},
                det_score=f.det_score,
                detection_quality=f.quality,
                crop_data_url=encode_crop_data_url(bgr, f.bbox, size=128),
            )
        )
    return previews


@router.post("/search-face", response_model=SearchResponse)
async def search_face(
    request: Request,
    file: UploadFile = File(...),
    collection_ids: str | None = Form(default=None),  # comma-separated optional filter
    threshold: float = Form(default=settings.DEFAULT_SIMILARITY_THRESHOLD),
    selected_face_index: int = Form(default=0),
    consent_confirmed: bool = Form(default=False),
    limit: int = Form(default=settings.MAX_SEARCH_RESULTS),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> SearchResponse:
    """
    Accept a live-captured or uploaded reference face, extract its ArcFace embedding in memory
    (never written to disk), search authorized Qdrant embeddings, and return deduplicated matches.
    """
    search_rate_limiter.check(get_client_key(request, user))

    if not consent_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please confirm biometric search consent before submitting a reference face.",
        )

    if not (0.10 <= threshold <= 0.95):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Similarity threshold must be between 0.10 and 0.95.",
        )

    limit = max(1, min(int(limit), settings.MAX_SEARCH_RESULTS))
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reference image is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Reference image exceeds {settings.MAX_UPLOAD_SIZE_MB} MB limit.",
        )

    request_id = str(uuid.uuid4())
    total_start = time.perf_counter()

    # Determine authorized collections
    accessible_cols = get_accessible_collections(db, user)
    accessible_map = {c.collection_id: c for c in accessible_cols}

    if collection_ids:
        requested = [cid.strip() for cid in collection_ids.split(",") if cid.strip()]
        target_ids = [cid for cid in requested if cid in accessible_map]
        if requested and not target_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to search the selected collection(s).",
            )
    else:
        target_ids = list(accessible_map.keys())

    # Create search job record (for GET /api/search/status/{request_id})
    job = SearchJob(
        request_id=request_id,
        user_id=user.user_id if user else None,
        status="processing",
        threshold=round(float(threshold), 3),
    )
    db.add(job)
    db.commit()

    try:
        # Step 1: Decode & extract reference embedding IN MEMORY ONLY
        t_embed = time.perf_counter()
        try:
            bgr = decode_image_bytes(raw_bytes)
        except ValueError as exc:
            job.status = "failed"
            job.error_message = str(exc)
            db.commit()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        engine = get_face_engine()
        detected_faces = engine.detect_and_embed(bgr)
        embed_ms = round((time.perf_counter() - t_embed) * 1000.0, 2)

        if not detected_faces:
            job.status = "failed"
            job.error_message = "No face detected in the reference image."
            job.embed_ms = embed_ms
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No clear face was detected. Please face the camera in good lighting and try again.",
            )

        if selected_face_index < 0 or selected_face_index >= len(detected_faces):
            selected_face_index = 0

        query_face = detected_faces[selected_face_index]

        # Step 2: Vector similarity search in Qdrant (restricted to authorized collections)
        t_search = time.perf_counter()
        vector_store = get_vector_store()
        # Fetch extra hits because group photos may return multiple faces from the same image
        raw_hits = vector_store.search(
            embedding=query_face.embedding,
            allowed_collection_ids=target_ids,
            threshold=float(threshold),
            limit=min(500, limit * 3),
        )
        vector_search_ms = round((time.perf_counter() - t_search) * 1000.0, 2)

        # Step 3: Deduplicate by image_id (keep highest similarity face per image) & resolve metadata
        t_resolve = time.perf_counter()
        best_by_image: dict[str, dict] = {}
        for hit in raw_hits:
            payload = hit["payload"]
            img_id = payload.get("image_id")
            if not img_id:
                continue
            prev = best_by_image.get(img_id)
            if prev is None or hit["score"] > prev["score"]:
                best_by_image[img_id] = hit

        sorted_hits = sorted(best_by_image.values(), key=lambda h: h["score"], reverse=True)[:limit]
        storage = get_storage()
        matches: list[SearchMatch] = []

        if sorted_hits:
            hit_img_ids = [h["payload"]["image_id"] for h in sorted_hits]
            images = (
                db.query(ImageRecord)
                .filter(ImageRecord.image_id.in_(hit_img_ids), ImageRecord.image_status == "indexed")
                .all()
            )
            image_map = {img.image_id: img for img in images}

            for hit in sorted_hits:
                img_id = hit["payload"]["image_id"]
                face_id = hit["payload"].get("face_id", "")
                img = image_map.get(img_id)
                if not img:
                    continue
                can_view, can_download = user_can_access_collection(db, user, img.collection)
                if not can_view:
                    continue

                matched_face = next((f for f in img.faces if f.face_id == face_id), None)
                bbox = (
                    {k: float(v) for k, v in matched_face.bounding_box.items()}
                    if matched_face
                    else {"x1": 0.0, "y1": 0.0, "x2": 0.0, "y2": 0.0}
                )
                score = round(float(hit["score"]), 4)
                # Friendly display scale while keeping raw cosine similarity score transparent
                confidence_pct = round(max(0.0, min(100.0, ((score - 0.15) / 0.65) * 100.0)), 1)

                matches.append(
                    SearchMatch(
                        image_id=img.image_id,
                        collection_id=img.collection_id,
                        collection_name=img.collection.collection_name,
                        original_filename=img.original_filename,
                        similarity_score=score,
                        confidence_percent=confidence_pct,
                        matched_face_id=face_id,
                        bounding_box=bbox,
                        image_width=img.width,
                        image_height=img.height,
                        face_count=img.face_count,
                        uploaded_at=img.uploaded_at,
                        preview_url=storage.get_signed_url(
                            img.storage_key, download=False, filename=img.original_filename
                        ),
                        download_url=storage.get_signed_url(
                            img.storage_key, download=True, filename=img.original_filename
                        )
                        if can_download
                        else "",
                        can_download=can_download,
                        all_faces=[{k: float(v) for k, v in f.bounding_box.items()} for f in img.faces],
                    )
                )

        resolve_ms = round((time.perf_counter() - t_resolve) * 1000.0, 2)
        total_ms = round((time.perf_counter() - total_start) * 1000.0, 2)

        latency = SearchLatencyMetrics(
            embed_ms=embed_ms,
            vector_search_ms=vector_search_ms,
            resolve_ms=resolve_ms,
            total_ms=total_ms,
        )

        msg = None
        if not target_ids:
            msg = "No authorized collections are available to search."
        elif not matches:
            msg = "No matching photographs met the similarity threshold. Try lowering the threshold slightly."

        response = SearchResponse(
            request_id=request_id,
            status="completed",
            threshold=round(float(threshold), 3),
            query_faces_detected=len(detected_faces),
            selected_face_index=selected_face_index,
            matches=matches,
            searched_collections=target_ids,
            latency=latency,
            message=msg,
        )

        # Persist summary metadata ONLY (never the reference image or embedding!)
        job.status = "completed"
        job.result_count = len(matches)
        job.embed_ms = embed_ms
        job.search_ms = vector_search_ms
        job.total_ms = total_ms
        job.result_json = {
            "match_ids": [m.image_id for m in matches],
            "searched_collections": target_ids,
            "query_faces_detected": len(detected_faces),
        }
        job.completed_at = datetime.now(timezone.utc)
        db.commit()

        log_audit(
            db,
            action="face.search",
            resource_type="search",
            resource_id=request_id,
            user=user,
            details={
                "collections": len(target_ids),
                "threshold": round(float(threshold), 3),
                "matches": len(matches),
                "total_ms": total_ms,
            },
        )
        return response
    except HTTPException:
        raise
    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)[:500]
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Face search failed: {exc}",
        ) from exc


@router.get("/search/status/{request_id}", response_model=SearchStatusResponse)
def get_search_status(
    request_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> SearchStatusResponse:
    job = db.get(SearchJob, request_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Search request not found.")
    if job.user_id and (not user or (user.user_id != job.user_id and user.role != "admin")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to view this search job.")

    return SearchStatusResponse(
        request_id=job.request_id,
        status=job.status,
        threshold=job.threshold,
        result_count=job.result_count,
        embed_ms=job.embed_ms,
        search_ms=job.search_ms,
        total_ms=job.total_ms,
        error_message=job.error_message,
        result=job.result_json,
        created_at=job.created_at,
        completed_at=job.completed_at,
    )
