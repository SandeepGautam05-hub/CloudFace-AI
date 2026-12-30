from __future__ import annotations

import logging
from threading import Lock
from typing import Any

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    PointIdsList,
    PointStruct,
    VectorParams,
)

from app.config import settings

logger = logging.getLogger(__name__)


class VectorStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self.collection_name = settings.QDRANT_COLLECTION
        if settings.QDRANT_MODE == "remote":
            logger.info("Connecting to remote Qdrant at %s", settings.QDRANT_URL)
            self.client = QdrantClient(
                url=settings.QDRANT_URL,
                api_key=settings.QDRANT_API_KEY,
                timeout=30.0,
            )
            self.backend_name = "qdrant-remote"
        else:
            logger.info("Opening embedded local Qdrant at %s", settings.QDRANT_PATH)
            self.client = QdrantClient(path=settings.QDRANT_PATH)
            self.backend_name = "qdrant-local"
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        with self._lock:
            existing = {c.name for c in self.client.get_collections().collections}
            if self.collection_name not in existing:
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(
                        size=settings.EMBEDDING_DIM,
                        distance=Distance.COSINE,
                    ),
                )
                logger.info(
                    "Created Qdrant collection '%s' (dim=%d, distance=COSINE)",
                    self.collection_name,
                    settings.EMBEDDING_DIM,
                )

    def upsert_faces(self, points: list[dict[str, Any]]) -> None:
        if not points:
            return
        structs = [
            PointStruct(
                id=p["id"],
                vector=p["vector"].tolist() if isinstance(p["vector"], np.ndarray) else list(p["vector"]),
                payload=p["payload"],
            )
            for p in points
        ]
        with self._lock:
            self.client.upsert(collection_name=self.collection_name, points=structs, wait=True)

    def search(
        self,
        embedding: np.ndarray,
        allowed_collection_ids: list[str],
        threshold: float,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if not allowed_collection_ids:
            return []

        vec = embedding.astype(np.float32).tolist()
        query_filter = Filter(
            must=[
                FieldCondition(
                    key="collection_id",
                    match=MatchAny(any=allowed_collection_ids),
                )
            ]
        )

        with self._lock:
            # Support both newer qdrant-client query_points and older search API
            if hasattr(self.client, "query_points"):
                response = self.client.query_points(
                    collection_name=self.collection_name,
                    query=vec,
                    query_filter=query_filter,
                    score_threshold=threshold,
                    limit=limit,
                    with_payload=True,
                )
                raw_hits = response.points
            else:
                raw_hits = self.client.search(
                    collection_name=self.collection_name,
                    query_vector=vec,
                    query_filter=query_filter,
                    score_threshold=threshold,
                    limit=limit,
                    with_payload=True,
                )

        results: list[dict[str, Any]] = []
        for hit in raw_hits:
            results.append(
                {
                    "id": str(hit.id),
                    "score": float(hit.score),
                    "payload": dict(hit.payload or {}),
                }
            )
        return results

    def delete_by_image_id(self, image_id: str) -> None:
        with self._lock:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=Filter(
                    must=[FieldCondition(key="image_id", match=MatchValue(value=image_id))]
                ),
                wait=True,
            )

    def delete_by_collection_id(self, collection_id: str) -> None:
        with self._lock:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=Filter(
                    must=[FieldCondition(key="collection_id", match=MatchValue(value=collection_id))]
                ),
                wait=True,
            )

    def delete_by_ids(self, point_ids: list[str]) -> None:
        if not point_ids:
            return
        with self._lock:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=PointIdsList(points=point_ids),
                wait=True,
            )

    def count(self) -> int:
        with self._lock:
            try:
                info = self.client.get_collection(self.collection_name)
                return int(info.points_count or 0)
            except Exception:
                return 0


_vector_store: VectorStore | None = None
_vector_store_lock = Lock()


def get_vector_store() -> VectorStore:
    global _vector_store
    if _vector_store is None:
        with _vector_store_lock:
            if _vector_store is None:
                _vector_store = VectorStore()
    return _vector_store
