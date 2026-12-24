import io
import logging
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, UploadFile, status
from PIL import Image

from app.core.config import get_settings
from app.services.image_service import ALLOWED_MIME_TYPES as ALLOWED_IMAGE_MIMES, sanitize_image_bytes

logger = logging.getLogger(__name__)

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov"}
ALLOWED_VIDEO_MIMES = {
    "video/mp4",
    "video/quicktime",
    "video/x-m4v",
    "video/mov",
    "application/octet-stream",  # some mobile browsers omit video MIME; verified via container probe
}


def _safe_original_name(name: Optional[str], fallback: str) -> str:
    raw = Path(name or fallback).name
    cleaned = "".join(ch for ch in raw if ch.isalnum() or ch in (" ", ".", "_", "-")).strip()
    return (cleaned or fallback)[:180]


async def validate_and_save_image(upload: UploadFile) -> Tuple[Dict[str, Any], bytes]:
    """Validate, EXIF-strip, and save an uploaded image under a random UUID filename."""
    settings = get_settings()
    orig_name = _safe_original_name(upload.filename, "photo.jpg")
    if upload.content_type and upload.content_type.lower() not in ALLOWED_IMAGE_MIMES:
        # Check extension only if MIME was ambiguous
        ext = Path(orig_name).suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported image format for '{orig_name}'. Allowed: JPG, JPEG, PNG, WebP.",
            )

    raw_bytes = await upload.read(settings.max_upload_bytes + 1)
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Image '{orig_name}' is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image '{orig_name}' exceeds maximum size of {settings.MAX_UPLOAD_MB} MB.",
        )

    sanitized_bytes, norm_mime, ext, _fmt = sanitize_image_bytes(raw_bytes)
    filename = f"{uuid.uuid4().hex}{ext}"
    dest = settings.upload_path / filename
    dest.write_bytes(sanitized_bytes)

    meta = {
        "attachment_type": "image",
        "file_path": filename,
        "original_filename": orig_name,
        "file_size_bytes": len(sanitized_bytes),
        "mime_type": norm_mime,
        "duration_seconds": None,
        "thumbnail_filename": None,
    }
    return meta, sanitized_bytes


def _extract_video_info_and_frames(
    video_path: Path,
    max_frames: int = 4,
) -> Tuple[Optional[float], List[bytes], Optional[bytes], bool]:
    """
    Validate video readability, measure duration, and extract up to `max_frames`
    evenly spaced representative JPEG frames + optional poster thumbnail bytes.

    Returns: (duration_seconds, frame_jpeg_bytes_list, thumbnail_jpeg_bytes, probe_ok)
    """
    duration: Optional[float] = None
    frames_bytes: List[bytes] = []
    thumb_bytes: Optional[bytes] = None
    probe_ok = False

    # 1. Try OpenCV first (fast, in-process, works well for MP4/MOV)
    try:
        import cv2  # type: ignore

        cap = cv2.VideoCapture(str(video_path))
        if cap.isOpened():
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            if fps > 0 and frame_count > 0:
                duration = round(frame_count / fps, 2)

            if frame_count >= 1:
                probe_ok = True
                # Pick evenly spaced positions across the clip (avoiding very first/last black frames)
                if frame_count <= max_frames:
                    indices = [int(i) for i in range(int(frame_count))]
                else:
                    ratios = [0.12, 0.38, 0.64, 0.88] if max_frames == 4 else [
                        (i + 0.5) / max_frames for i in range(max_frames)
                    ]
                    indices = sorted({min(int(frame_count) - 1, max(0, int(r * frame_count))) for r in ratios})

                for idx in indices:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        continue
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    pil_img = Image.fromarray(rgb)
                    if max(pil_img.size) > 1024:
                        pil_img.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
                    buf = io.BytesIO()
                    pil_img.save(buf, format="JPEG", quality=82, optimize=True)
                    jpg = buf.getvalue()
                    frames_bytes.append(jpg)
                    if thumb_bytes is None:
                        thumb_bytes = jpg
            cap.release()
    except Exception as exc:
        logger.warning("OpenCV video probe failed for %s: %s", video_path.name, exc)

    # 2. Fallback duration probe using ffprobe if OpenCV couldn't determine duration
    if duration is None:
        try:
            proc = subprocess.run(
                [
                    "ffprobe",
                    "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    str(video_path),
                ],
                capture_output=True,
                text=True,
                timeout=8,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                duration = round(float(proc.stdout.strip()), 2)
                probe_ok = True
        except Exception:
            pass

    return duration, frames_bytes, thumb_bytes, probe_ok


def extract_frames_from_video_bytes(
    raw_bytes: bytes,
    filename: str,
    max_frames: int = 4,
) -> Tuple[Optional[float], List[bytes], bool]:
    """Extract representative frames from video bytes during /analyze-preview without keeping file permanently."""
    settings = get_settings()
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported video format. Allowed formats: MP4, MOV.",
        )
    temp_path = settings.upload_path / f"_tmp_preview_{uuid.uuid4().hex}{ext}"
    try:
        temp_path.write_bytes(raw_bytes)
        duration, frames, _thumb, probe_ok = _extract_video_info_and_frames(temp_path, max_frames=max_frames)
        if not probe_ok:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not decode the uploaded video file. Please upload a valid MP4 or MOV video.",
            )
        if duration is not None and duration > settings.MAX_VIDEO_DURATION_SECONDS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Video duration ({duration:.0f}s) exceeds maximum limit of {settings.MAX_VIDEO_DURATION_SECONDS} seconds.",
            )
        return duration, frames, probe_ok
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except Exception:
                pass


def _is_valid_mp4_mov_magic(raw_bytes: bytes) -> bool:
    """Quick magic-bytes verification checking ISO BMFF 'ftyp' box header."""
    return len(raw_bytes) >= 12 and raw_bytes[4:8] == b"ftyp"


async def validate_and_save_video(upload: UploadFile) -> Tuple[Dict[str, Any], List[bytes]]:
    """
    Validate MP4/MOV video size, container header, readability, and duration.
    Save video to disk under a UUID filename, generate a poster thumbnail, and extract
    representative JPEG frames for honest Gemini multimodal frame inspection.
    """
    settings = get_settings()
    orig_name = _safe_original_name(upload.filename, "video.mp4")
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported video format for '{orig_name}'. Allowed formats: MP4, MOV.",
        )

    mime = (upload.content_type or "").lower().strip()
    if mime and mime not in ALLOWED_VIDEO_MIMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported video MIME type '{mime}'. Allowed: MP4, MOV.",
        )

    raw_bytes = await upload.read(settings.max_video_bytes + 1)
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Video '{orig_name}' is empty.")
    if len(raw_bytes) > settings.max_video_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Video '{orig_name}' exceeds maximum size of {settings.MAX_VIDEO_MB} MB.",
        )
    if not _is_valid_mp4_mov_magic(raw_bytes):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{orig_name}' is not a valid MP4/MOV video container.",
        )

    filename = f"{uuid.uuid4().hex}{ext}"
    dest = settings.upload_path / filename
    dest.write_bytes(raw_bytes)

    try:
        duration, frames, thumb_bytes, probe_ok = _extract_video_info_and_frames(
            dest, max_frames=settings.VIDEO_FRAMES_TO_ANALYZE
        )
        if not probe_ok:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not read video '{orig_name}'. Please upload a valid playable MP4 or MOV file.",
            )
        if duration is not None and duration > settings.MAX_VIDEO_DURATION_SECONDS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Video duration ({duration:.0f}s) exceeds maximum allowed {settings.MAX_VIDEO_DURATION_SECONDS} seconds.",
            )

        thumb_filename: Optional[str] = None
        if thumb_bytes:
            thumb_filename = f"{uuid.uuid4().hex}_thumb.jpg"
            (settings.upload_path / thumb_filename).write_bytes(thumb_bytes)

        norm_mime = "video/quicktime" if ext == ".mov" else "video/mp4"
        meta = {
            "attachment_type": "video",
            "file_path": filename,
            "original_filename": orig_name,
            "file_size_bytes": len(raw_bytes),
            "mime_type": norm_mime,
            "duration_seconds": duration,
            "thumbnail_filename": thumb_filename,
        }
        return meta, frames
    except HTTPException:
        if dest.exists():
            dest.unlink(missing_ok=True)
        raise
    except Exception as exc:
        if dest.exists():
            dest.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Video validation failed: {type(exc).__name__}",
        )
