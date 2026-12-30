from __future__ import annotations

import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from app.config import settings
from app.database import SessionLocal
from app.models import FaceRecord, ImageRecord
from app.services.face_engine import decode_image_bytes, get_face_engine
from app.services.storage import get_storage
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)


class IndexingService:
    """Thread-pool background worker that detects, aligns, embeds, and indexes uploaded photos."""

    def __init__(self, max_workers: int = 2) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="face-indexer")

    def enqueue(self, image_id: str) -> None:
        self._executor.submit(self._process_with_retry, image_id)

    def _process_with_retry(self, image_id: str) -> None:
        attempts = max(1, settings.INDEX_MAX_RETRIES + 1)
        for attempt in range(1, attempts + 1):
            ok = self.process_image_sync(image_id, attempt=attempt)
            if ok:
                return
            if attempt < attempts:
                time.sleep(min(2.0 * attempt, 5.0))

    def process_image_sync(self, image_id: str, attempt: int = 1) -> bool:
        t0 = time.perf_counter()
        db = SessionLocal()
        try:
            image = db.get(ImageRecord, image_id)
            if not image:
                logger.warning("Indexing skipped; image %s not found.", image_id)
                return True

            image.image_status = "processing"
            image.error_message = None
            if attempt > 1:
                image.retry_count = (image.retry_count or 0) + 1
            db.commit()

            storage = get_storage()
            raw_bytes = storage.read(image.storage_key)
            bgr = decode_image_bytes(raw_bytes)
            h, w = bgr.shape[:2]

            engine = get_face_engine()
            detected_faces = engine.detect_and_embed(bgr)

            # Remove any previous face records/vectors before re-indexing (idempotent retries!)
            vector_store = get_vector_store()
            vector_store.delete_by_image_id(image.image_id)
            db.query(FaceRecord).filter(FaceRecord.image_id == image.image_id).delete()
            db.commit()

            qdrant_points = []
            for face in detected_faces:
                face_id = str(uuid.uuid4())
                embedding_id = face_id
                x1, y1, x2, y2 = face.bbox
                record = FaceRecord(
                    face_id=face_id,
                    image_id=image.image_id,
                    bounding_box={"x1": x1, "y1": y1, "x2": x2, "y2": y2},
                    landmarks=[[round(float(p[0]), 1), round(float(p[1]), 1)] for p in face.landmarks.tolist()],
                    embedding_id=embedding_id,
                    detection_quality=face.quality,
                    det_score=face.det_score,
                )
                db.add(record)
                qdrant_points.append(
                    {
                        "id": embedding_id,
                        "vector": face.embedding,
                        "payload": {
                            "face_id": face_id,
                            "image_id": image.image_id,
                            "collection_id": image.collection_id,
                            "quality": face.quality,
                            "det_score": face.det_score,
                        },
                    }
                )

            if qdrant_points:
                vector_store.upsert_faces(qdrant_points)

            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            image.width = int(w)
            image.height = int(h)
            image.face_count = len(detected_faces)
            image.image_status = "indexed"
            image.error_message = None
            image.indexing_ms = elapsed_ms
            db.commit()

            logger.info(
                "Indexed image %s (%s): %d face(s) in %.1f ms",
                image.image_id,
                image.original_filename,
                len(detected_faces),
                elapsed_ms,
            )
            return True
        except Exception as exc:
            logger.exception("Failed to index image %s (attempt %d): %s", image_id, attempt, exc)
            db.rollback()
            try:
                image = db.get(ImageRecord, image_id)
                if image:
                    image.image_status = "failed"
                    image.error_message = str(exc)[:500]
                    db.commit()
            except Exception:
                db.rollback()
            return False
        finally:
            db.close()

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False)


_indexer: IndexingService | None = None


def get_indexer() -> IndexingService:
    global _indexer
    if _indexer is None:
        _indexer = IndexingService(max_workers=settings.INDEX_WORKER_THREADS)
    return _indexer
