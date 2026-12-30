from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth ---
class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(default="", max_length=120)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    email: str
    full_name: str
    role: str
    authentication_status: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserRoleUpdate(BaseModel):
    role: Literal["user", "admin"]
    authentication_status: Literal["active", "suspended"] = "active"


# --- Collections ---
class CollectionCreate(BaseModel):
    collection_name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=1000)
    event_date: str | None = Field(default=None, max_length=32)
    visibility: Literal["public", "restricted", "private"] = "public"


class CollectionUpdate(BaseModel):
    collection_name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    event_date: str | None = Field(default=None, max_length=32)
    visibility: Literal["public", "restricted", "private"] | None = None


class CollectionMemberCreate(BaseModel):
    email: EmailStr
    can_download: bool = True


class CollectionMemberOut(BaseModel):
    id: str
    collection_id: str
    user_id: str
    email: str
    full_name: str
    can_download: bool
    granted_at: datetime


class CollectionOut(BaseModel):
    collection_id: str
    collection_name: str
    description: str
    event_date: str | None = None
    owner_id: str
    visibility: str
    created_at: datetime
    image_count: int = 0
    indexed_count: int = 0
    face_count: int = 0
    cover_url: str | None = None
    can_manage: bool = False


# --- Images & Faces ---
class BoundingBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class FaceRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    face_id: str
    image_id: str
    bounding_box: dict[str, Any]
    embedding_id: str
    detection_quality: float
    det_score: float


class ImageOut(BaseModel):
    image_id: str
    original_filename: str
    collection_id: str
    collection_name: str | None = None
    uploaded_at: datetime
    image_status: str
    access_policy: str
    width: int
    height: int
    file_size: int
    face_count: int
    error_message: str | None = None
    indexing_ms: float | None = None
    preview_url: str | None = None
    download_url: str | None = None
    faces: list[FaceRecordOut] = []


class ImageUploadResponse(BaseModel):
    image_id: str
    collection_id: str
    original_filename: str
    image_status: str
    message: str


# --- Search ---
class DetectedFacePreview(BaseModel):
    index: int
    bounding_box: dict[str, float]
    det_score: float
    detection_quality: float
    crop_data_url: str | None = None


class SearchMatch(BaseModel):
    image_id: str
    collection_id: str
    collection_name: str
    original_filename: str
    similarity_score: float
    confidence_percent: float
    matched_face_id: str
    bounding_box: dict[str, float]
    image_width: int
    image_height: int
    face_count: int
    uploaded_at: datetime
    preview_url: str
    download_url: str
    can_download: bool = True
    all_faces: list[dict[str, float]] = []


class SearchLatencyMetrics(BaseModel):
    embed_ms: float
    vector_search_ms: float
    resolve_ms: float
    total_ms: float


class SearchResponse(BaseModel):
    request_id: str
    status: str
    threshold: float
    query_faces_detected: int
    selected_face_index: int
    matches: list[SearchMatch]
    searched_collections: list[str]
    latency: SearchLatencyMetrics
    message: str | None = None


class SearchStatusResponse(BaseModel):
    request_id: str
    status: str
    threshold: float
    result_count: int
    embed_ms: float | None = None
    search_ms: float | None = None
    total_ms: float | None = None
    error_message: str | None = None
    result: dict[str, Any] | None = None
    created_at: datetime
    completed_at: datetime | None = None


# --- Admin ---
class AdminStats(BaseModel):
    total_collections: int
    total_images: int
    indexed_images: int
    queued_images: int
    processing_images: int
    failed_images: int
    total_faces: int
    total_vectors: int
    total_users: int
    total_searches: int
    avg_indexing_ms: float | None = None
    storage_backend: str
    vector_backend: str
    database_backend: str
    model_ready: bool
    model_name: str


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    log_id: str
    user_id: str | None = None
    user_email: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    details: dict[str, Any] | None = None
    created_at: datetime
