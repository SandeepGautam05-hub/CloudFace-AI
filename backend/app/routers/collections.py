from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Collection, CollectionMember, ImageRecord, User
from app.schemas import (
    CollectionCreate,
    CollectionMemberCreate,
    CollectionMemberOut,
    CollectionOut,
    CollectionUpdate,
)
from app.security import (
    get_accessible_collections,
    get_current_user,
    get_optional_user,
    log_audit,
    require_admin,
    user_can_access_collection,
)
from app.services.storage import get_storage
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api/collections", tags=["Collections"])


def _serialize_collection(db: Session, col: Collection, user: User | None) -> CollectionOut:
    storage = get_storage()
    total_images = (
        db.query(func.count(ImageRecord.image_id))
        .filter(ImageRecord.collection_id == col.collection_id)
        .scalar()
        or 0
    )
    indexed_count = (
        db.query(func.count(ImageRecord.image_id))
        .filter(
            ImageRecord.collection_id == col.collection_id,
            ImageRecord.image_status == "indexed",
        )
        .scalar()
        or 0
    )
    face_count = (
        db.query(func.coalesce(func.sum(ImageRecord.face_count), 0))
        .filter(ImageRecord.collection_id == col.collection_id)
        .scalar()
        or 0
    )
    cover_img = (
        db.query(ImageRecord)
        .filter(
            ImageRecord.collection_id == col.collection_id,
            ImageRecord.image_status == "indexed",
        )
        .order_by(ImageRecord.uploaded_at.desc())
        .first()
    )
    cover_url = storage.get_signed_url(cover_img.storage_key) if cover_img else None
    can_manage = bool(user and (user.role == "admin" or col.owner_id == user.user_id))

    return CollectionOut(
        collection_id=col.collection_id,
        collection_name=col.collection_name,
        description=col.description,
        event_date=col.event_date,
        owner_id=col.owner_id,
        visibility=col.visibility,
        created_at=col.created_at,
        image_count=int(total_images),
        indexed_count=int(indexed_count),
        face_count=int(face_count),
        cover_url=cover_url,
        can_manage=can_manage,
    )


@router.get("", response_model=list[CollectionOut])
def list_collections(
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> list[CollectionOut]:
    cols = get_accessible_collections(db, user)
    return [_serialize_collection(db, c, user) for c in cols]


@router.get("/{collection_id}", response_model=CollectionOut)
def get_collection(
    collection_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> CollectionOut:
    col = db.get(Collection, collection_id)
    if not col:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found.")
    can_view, _ = user_can_access_collection(db, user, col)
    if not can_view:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this collection.")
    return _serialize_collection(db, col, user)


@router.post("", response_model=CollectionOut, status_code=status.HTTP_201_CREATED)
def create_collection(
    payload: CollectionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> CollectionOut:
    col = Collection(
        collection_name=payload.collection_name.strip(),
        description=payload.description.strip(),
        event_date=payload.event_date,
        owner_id=user.user_id,
        visibility=payload.visibility,
    )
    db.add(col)
    db.commit()
    db.refresh(col)
    log_audit(
        db,
        action="collection.create",
        resource_type="collection",
        resource_id=col.collection_id,
        user=user,
        details={"name": col.collection_name, "visibility": col.visibility},
    )
    return _serialize_collection(db, col, user)


@router.patch("/{collection_id}", response_model=CollectionOut)
def update_collection(
    collection_id: str,
    payload: CollectionUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CollectionOut:
    col = db.get(Collection, collection_id)
    if not col:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found.")
    if user.role != "admin" and col.owner_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to edit this collection.")

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        if isinstance(v, str):
            v = v.strip()
        setattr(col, k, v)
    db.commit()
    db.refresh(col)
    log_audit(
        db,
        action="collection.update",
        resource_type="collection",
        resource_id=col.collection_id,
        user=user,
        details=updates,
    )
    return _serialize_collection(db, col, user)


@router.delete("/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_collection(
    collection_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    col = db.get(Collection, collection_id)
    if not col:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found.")
    if user.role != "admin" and col.owner_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this collection.")

    storage = get_storage()
    vector_store = get_vector_store()

    # Delete vectors and stored objects
    vector_store.delete_by_collection_id(col.collection_id)
    for img in col.images:
        try:
            storage.delete(img.storage_key)
        except Exception:
            pass

    name = col.collection_name
    db.delete(col)
    db.commit()
    log_audit(
        db,
        action="collection.delete",
        resource_type="collection",
        resource_id=collection_id,
        user=user,
        details={"name": name},
    )


@router.get("/{collection_id}/members", response_model=list[CollectionMemberOut])
def list_collection_members(
    collection_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[CollectionMemberOut]:
    col = db.get(Collection, collection_id)
    if not col:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found.")
    if user.role != "admin" and col.owner_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")

    members = (
        db.query(CollectionMember)
        .filter(CollectionMember.collection_id == collection_id)
        .all()
    )
    return [
        CollectionMemberOut(
            id=m.id,
            collection_id=m.collection_id,
            user_id=m.user_id,
            email=m.user.email,
            full_name=m.user.full_name,
            can_download=m.can_download,
            granted_at=m.granted_at,
        )
        for m in members
    ]


@router.post("/{collection_id}/members", response_model=CollectionMemberOut, status_code=status.HTTP_201_CREATED)
def add_collection_member(
    collection_id: str,
    payload: CollectionMemberCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CollectionMemberOut:
    col = db.get(Collection, collection_id)
    if not col:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found.")
    if user.role != "admin" and col.owner_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")

    target_user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No user found with that email.")

    existing = (
        db.query(CollectionMember)
        .filter(
            CollectionMember.collection_id == collection_id,
            CollectionMember.user_id == target_user.user_id,
        )
        .first()
    )
    if existing:
        existing.can_download = payload.can_download
        db.commit()
        db.refresh(existing)
        member = existing
    else:
        member = CollectionMember(
            collection_id=collection_id,
            user_id=target_user.user_id,
            can_download=payload.can_download,
        )
        db.add(member)
        db.commit()
        db.refresh(member)

    log_audit(
        db,
        action="collection.member.grant",
        resource_type="collection",
        resource_id=collection_id,
        user=user,
        details={"member_email": target_user.email, "can_download": payload.can_download},
    )
    return CollectionMemberOut(
        id=member.id,
        collection_id=member.collection_id,
        user_id=member.user_id,
        email=target_user.email,
        full_name=target_user.full_name,
        can_download=member.can_download,
        granted_at=member.granted_at,
    )


@router.delete("/{collection_id}/members/{member_user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_collection_member(
    collection_id: str,
    member_user_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    col = db.get(Collection, collection_id)
    if not col:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found.")
    if user.role != "admin" and col.owner_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")

    member = (
        db.query(CollectionMember)
        .filter(
            CollectionMember.collection_id == collection_id,
            CollectionMember.user_id == member_user_id,
        )
        .first()
    )
    if member:
        db.delete(member)
        db.commit()
        log_audit(
            db,
            action="collection.member.revoke",
            resource_type="collection",
            resource_id=collection_id,
            user=user,
            details={"member_user_id": member_user_id},
        )
