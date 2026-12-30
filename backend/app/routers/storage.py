from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import Response

from app.security import verify_signed_url_token
from app.services.storage import get_storage

router = APIRouter(prefix="/api/storage", tags=["Signed Storage"])


@router.get("/signed/{storage_key:path}")
def serve_signed_file(
    storage_key: str,
    sig: str = Query(...),
    exp: int = Query(...),
    dl: str = Query(default="0"),
    fn: str | None = Query(default=None),
) -> Response:
    """Serve local storage images strictly via short-lived HMAC-signed URLs."""
    download = dl == "1"
    if not verify_signed_url_token(storage_key, sig, exp, download=download):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Signed image URL is invalid or has expired.",
        )

    storage = get_storage()
    try:
        data = storage.read(storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image file not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage key.") from exc

    media_type, _ = mimetypes.guess_type(storage_key)
    headers: dict[str, str] = {"Cache-Control": "private, max-age=120"}
    if download:
        safe_name = (fn or Path(storage_key).name).replace('"', "").replace("\r", "").replace("\n", "")
        headers["Content-Disposition"] = f'attachment; filename="{safe_name}"'

    return Response(content=data, media_type=media_type or "image/jpeg", headers=headers)
