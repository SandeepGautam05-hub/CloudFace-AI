from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AuditLog, Collection, CollectionMember, User

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(derived).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_b64, hash_b64 = stored_hash.split("$", 2)
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user_id: str, role: str, email: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "role": role,
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again."
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token."
        ) from exc


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    if not credentials or not credentials.credentials:
        return None
    payload = decode_access_token(credentials.credentials)
    user = db.get(User, payload.get("sub"))
    if not user or user.authentication_status != "active":
        return None
    return user


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return user


def user_can_access_collection(db: Session, user: User | None, collection: Collection) -> tuple[bool, bool]:
    """Return (can_view, can_download) for a user on a collection."""
    if collection.visibility == "public":
        return True, True
    if not user:
        return False, False
    if user.role == "admin" or collection.owner_id == user.user_id:
        return True, True
    membership = (
        db.query(CollectionMember)
        .filter(
            CollectionMember.collection_id == collection.collection_id,
            CollectionMember.user_id == user.user_id,
        )
        .first()
    )
    if membership:
        return True, bool(membership.can_download)
    return False, False


def get_accessible_collections(db: Session, user: User | None) -> list[Collection]:
    all_cols = db.query(Collection).order_by(Collection.created_at.desc()).all()
    if user and user.role == "admin":
        return all_cols
    accessible: list[Collection] = []
    for col in all_cols:
        can_view, _ = user_can_access_collection(db, user, col)
        if can_view:
            accessible.append(col)
    return accessible


def generate_signed_url_token(storage_key: str, download: bool = False, expires_in: int | None = None) -> tuple[str, int]:
    exp = int(time.time()) + (expires_in or settings.SIGNED_URL_EXPIRE_SECONDS)
    dl_flag = "1" if download else "0"
    message = f"{storage_key}|{dl_flag}|{exp}".encode("utf-8")
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return sig, exp


def verify_signed_url_token(storage_key: str, sig: str, exp: int, download: bool = False) -> bool:
    if exp < int(time.time()):
        return False
    dl_flag = "1" if download else "0"
    message = f"{storage_key}|{dl_flag}|{exp}".encode("utf-8")
    expected = hmac.new(settings.SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def log_audit(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    user: User | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    entry = AuditLog(
        user_id=user.user_id if user else None,
        user_email=user.email if user else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
    )
    db.add(entry)
    db.commit()


class SlidingWindowRateLimiter:
    def __init__(self, limit_per_minute: int) -> None:
        self.limit = limit_per_minute
        self.window = 60.0
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded for face search. Please wait a moment and try again.",
                )
            q.append(now)


search_rate_limiter = SlidingWindowRateLimiter(settings.SEARCH_RATE_LIMIT_PER_MINUTE)


def get_client_key(request: Request, user: User | None = None) -> str:
    if user:
        return f"user:{user.user_id}"
    host = request.client.host if request.client else "unknown"
    return f"ip:{host}"
