import hashlib
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings

ALLOWED_CONTENT_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "application/pdf": ".pdf",
}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}


def _safe_suffix(filename: str, content_type: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext == ".jpeg":
        ext = ".jpg"
    if ext in ALLOWED_EXTENSIONS:
        return ext
    return ALLOWED_CONTENT_TYPES.get(content_type, ".bin")


def validate_upload(file: UploadFile) -> None:
    content_type = (file.content_type or "").lower()
    ext = Path(file.filename or "").suffix.lower()
    if content_type not in ALLOWED_CONTENT_TYPES and ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Allowed formats: jpg, png, pdf.",
        )


async def save_upload(file: UploadFile, subdir: str) -> dict:
    validate_upload(file)
    content = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large. Max size is {settings.max_upload_mb} MB.",
        )

    suffix = _safe_suffix(file.filename or "", (file.content_type or "").lower())
    name = f"{uuid.uuid4().hex}{suffix}"
    dest_dir = settings.upload_path / subdir
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / name
    dest.write_bytes(content)

    return {
        "original_name": file.filename or name,
        "content_type": (file.content_type or "application/octet-stream").lower(),
        "size_bytes": len(content),
        "storage_path": str(dest),
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": content,
    }
