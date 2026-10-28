"""Filesystem helpers for uploaded videos (Phase 2).

Files land under ``data/uploads/{video_id}/<original-filename>`` so each
upload is isolated and later phases can attach frames/overlays beside it.
Writes are streamed in 1 MiB chunks — the full video is never held in RAM
(spec §42).
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from fastapi import UploadFile

from trinetra.config import get_settings

ALLOWED_EXTENSIONS = {".avi", ".mp4", ".mov"}
CHUNK_SIZE = 1024 * 1024  # 1 MiB


def safe_filename(name: str | None) -> str:
    """Basename only — reject path-traversal in the original filename."""
    raw = Path(name or "upload.bin").name
    return raw if raw and raw not in {".", ".."} else "upload.bin"


def extension_of(filename: str) -> str:
    return Path(filename).suffix.lower()


def is_allowed_video(filename: str) -> bool:
    return extension_of(filename) in ALLOWED_EXTENSIONS


def video_dir(video_id: UUID | str) -> Path:
    path = get_settings().uploads_dir / str(video_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


async def save_upload(video_id: UUID | str, upload: UploadFile) -> tuple[Path, int]:
    """Stream ``upload`` to ``data/uploads/{video_id}/{filename}``.

    Returns ``(absolute_path, size_bytes)``.
    """
    filename = safe_filename(upload.filename)
    dest = video_dir(video_id) / filename
    size = 0
    with dest.open("wb") as out:
        while True:
            chunk = await upload.read(CHUNK_SIZE)
            if not chunk:
                break
            out.write(chunk)
            size += len(chunk)
    await upload.close()
    return dest, size
