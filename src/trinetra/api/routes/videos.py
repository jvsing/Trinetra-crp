"""Video upload / read endpoints (spec §40)."""

from __future__ import annotations

from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, UploadFile
from sqlmodel import Session

from trinetra.api.errors import ApiError, not_found
from trinetra.api.schemas.video import VideoReadResponse, VideoUploadResponse
from trinetra.api import persistence, storage
from trinetra.pipeline.video import VideoValidationError, probe_video

router = APIRouter(prefix="/videos", tags=["videos"])


@router.post(
    "/upload",
    response_model=VideoUploadResponse,
    summary="Upload a microscopy video (AVI / MP4 / MOV); validated and probed with OpenCV",
)
async def upload_video(
    file: UploadFile = File(..., description="AVI, MP4, or MOV video."),
    session: Session = Depends(persistence.get_session),
) -> VideoUploadResponse:
    """Stream the file to ``data/uploads/{video_id}/``, then decode it to extract real metadata.

    Files that cannot be decoded are deleted and rejected with 422 (spec §41).
    """
    filename = storage.safe_filename(file.filename)
    if not storage.is_allowed_video(filename):
        raise ApiError(
            status_code=415,
            code="unsupported_media_type",
            message="Unsupported video format. Please upload an AVI, MP4, or MOV file.",
            detail={"filename": filename, "allowed": sorted(storage.ALLOWED_EXTENSIONS)},
        )

    video_id = uuid4()
    dest, size_bytes = await storage.save_upload(video_id, file)
    if size_bytes <= 0:
        dest.unlink(missing_ok=True)
        raise ApiError(status_code=400, code="empty_upload",
                       message="The uploaded file is empty. Please choose a valid video.")
    try:
        info = probe_video(dest, filename)
    except VideoValidationError as exc:
        dest.unlink(missing_ok=True)
        raise ApiError(status_code=422, code=exc.code, message=exc.message) from exc

    row = persistence.create_video(
        session,
        video_id=video_id,
        filename=filename,
        stored_path=str(dest),
        size_bytes=size_bytes,
        duration_s=info.duration_s,
        width=info.width,
        height=info.height,
        fps=info.fps,
        frame_count=info.frame_count,
        codec=info.codec,
    )
    return VideoUploadResponse(video_id=UUID(row.id), metadata=persistence.video_to_metadata(row))


@router.get("/{video_id}", response_model=VideoReadResponse, summary="Fetch an uploaded video and its metadata")
def get_video(video_id: UUID, session: Session = Depends(persistence.get_session)) -> VideoReadResponse:
    row = persistence.get_video(session, video_id)
    if row is None:
        raise not_found("Video", video_id)
    return VideoReadResponse(video=persistence.video_to_metadata(row), file_path=row.stored_path)
