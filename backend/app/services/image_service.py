import io
import math
import uuid
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from app.core.config import get_settings

ALLOWED_MIME_TYPES = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

ALLOWED_PIL_FORMATS = {"JPEG", "PNG", "WEBP"}


async def validate_and_save_upload(upload: UploadFile) -> Tuple[str, str, bytes, str]:
    """
    Validate image type, size, and integrity; strip EXIF metadata by re-encoding;
    store safely under a random UUID filename.

    Returns: (saved_filename, normalized_mime_type, sanitized_bytes, pil_format)
    """
    settings = get_settings()

    if upload.content_type and upload.content_type.lower() not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image type. Allowed formats: JPEG, PNG, WebP.",
        )

    raw_bytes = await upload.read(settings.max_upload_bytes + 1)
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded image is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds maximum size limit of {settings.MAX_UPLOAD_MB} MB.",
        )

    sanitized_bytes, norm_mime, ext, fmt = sanitize_image_bytes(raw_bytes)
    filename = f"{uuid.uuid4().hex}{ext}"
    dest = settings.upload_path / filename
    dest.write_bytes(sanitized_bytes)
    return filename, norm_mime, sanitized_bytes, fmt


def sanitize_image_bytes(raw_bytes: bytes) -> Tuple[bytes, str, str, str]:
    """Verify image integrity with Pillow, orient, cap dimensions, and strip EXIF metadata."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_PIL_FORMATS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid image file content. Upload a valid JPEG, PNG, or WebP photo.",
                )
            img.verify()

        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            max_dim = 1600
            if max(img.size) > max_dim:
                img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

            out = io.BytesIO()
            if fmt == "PNG":
                img.save(out, format="PNG", optimize=True)
                return out.getvalue(), "image/png", ".png", "PNG"
            if fmt == "WEBP":
                img.convert("RGB").save(out, format="WEBP", quality=86)
                return out.getvalue(), "image/webp", ".webp", "WEBP"

            # JPEG
            img.convert("RGB").save(out, format="JPEG", quality=86, optimize=True)
            return out.getvalue(), "image/jpeg", ".jpg", "JPEG"
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not decode uploaded image. Please choose a valid photo.",
        )


def generate_demo_incident_image(dest_path: Path, category: str, title: str, area: str) -> None:
    """
    Create a clean illustrative visual card representing a Karachi water incident
    for clearly labeled evaluation/demo records.
    """
    if dest_path.exists():
        return
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    w, h = 960, 600
    img = Image.new("RGB", (w, h), (225, 238, 250))
    draw = ImageDraw.Draw(img)

    # Sky gradient
    for y in range(250):
        t = y / 250.0
        if category == "flooded_street":
            r = int(125 + 65 * t)
            g = int(156 + 60 * t)
            b = int(190 + 48 * t)
        else:
            r = int(162 + 65 * t)
            g = int(206 + 38 * t)
            b = int(242 + 12 * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    # Stylized Karachi skyline blocks
    buildings = [
        (30, 120, 110, 260, (132, 152, 176)),
        (115, 90, 195, 260, (112, 134, 158)),
        (210, 140, 285, 260, (148, 165, 184)),
        (310, 105, 420, 260, (120, 142, 166)),
        (450, 130, 540, 260, (138, 156, 175)),
        (560, 80, 650, 260, (108, 129, 152)),
        (670, 125, 765, 260, (128, 147, 168)),
        (780, 95, 920, 260, (116, 136, 160)),
    ]
    for x1, y1, x2, y2, color in buildings:
        draw.rectangle([x1, y1, x2, y2], fill=color)
        for wy in range(y1 + 14, y2 - 14, 22):
            for wx in range(x1 + 12, x2 - 14, 20):
                draw.rectangle([wx, wy, wx + 8, wy + 12], fill=(224, 236, 248))

    # Sidewalk / curb
    draw.rectangle([0, 255, w, 285], fill=(176, 184, 194))
    for cx in range(0, w, 64):
        draw.rectangle([cx, 275, cx + 32, 285], fill=(242, 199, 68))

    # Asphalt road
    draw.rectangle([0, 285, w, h], fill=(64, 74, 88))
    for dy in range(320, h, 70):
        draw.line([(0, dy), (w, dy)], fill=(72, 82, 96), width=2)

    # Dashed lane line
    for lx in range(20, w, 90):
        draw.rectangle([lx, 412, lx + 48, 420], fill=(215, 222, 230))

    # Category-specific water visuals
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)

    if category == "flooded_street":
        od.rectangle([0, 315, w, h], fill=(38, 118, 186, 188))
        for ry in range(335, h - 10, 28):
            for rx in range(20, w - 40, 140):
                shift = (ry * 3) % 80
                od.arc([rx + shift, ry, rx + shift + 110, ry + 18], 10, 170, fill=(190, 226, 252, 145), width=3)
    elif category == "broken_pipeline":
        # Exposed pipe on curb
        od.rectangle([150, 265, 520, 305], fill=(92, 102, 114, 255))
        od.ellipse([485, 260, 525, 310], fill=(40, 48, 56, 255))
        # Gushing water spray
        for i in range(18):
            angle = -0.3 + i * 0.08
            ex = 505 + int(230 * math.cos(angle))
            ey = 285 + int(190 * math.sin(angle)) + i * 4
            od.line([(505, 285), (ex, ey)], fill=(125, 206, 255, 195), width=5)
        od.ellipse([360, 340, 890, 540], fill=(32, 122, 204, 175))
        od.ellipse([430, 375, 810, 495], fill=(122, 198, 250, 110))
    elif category == "water_leakage":
        od.rectangle([220, 272, 268, 306], fill=(110, 120, 132, 255))
        od.polygon([(240, 290), (260, 290), (490, 510), (140, 520)], fill=(38, 138, 214, 165))
        od.ellipse([110, 415, 720, 555], fill=(36, 126, 202, 175))
        for r in range(3):
            od.ellipse([240 + r * 35, 430 + r * 12, 420 + r * 40, 505 + r * 12], outline=(196, 232, 255, 140), width=3)
    elif category == "water_accumulation":
        od.ellipse([130, 340, 830, 535], fill=(42, 118, 182, 180))
        od.ellipse([220, 370, 740, 495], fill=(92, 168, 224, 120))
        od.ellipse([310, 395, 590, 455], fill=(198, 232, 252, 95))
    else:
        od.ellipse([190, 355, 780, 530], fill=(48, 126, 190, 165))
        od.line([(260, 420), (690, 435)], fill=(196, 228, 252, 150), width=4)

    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    img = img.filter(ImageFilter.SMOOTH)

    # Bottom clean info strip
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, h - 78, w, h], fill=(11, 45, 92))
    draw.rectangle([0, h - 78, 10, h], fill=(14, 165, 233))

    # Top-left DEMO badge
    draw.rounded_rectangle([24, 22, 310, 62], radius=8, fill=(11, 45, 92))
    draw.text((40, 34), "DEMO ILLUSTRATION · PAANI ALERT", fill=(255, 255, 255))

    cat_label = category.replace("_", " ").upper()
    draw.text((28, h - 62), f"{area}  ·  {cat_label}", fill=(125, 211, 252))
    draw.text((28, h - 36), title[:68], fill=(255, 255, 255))

    img.save(dest_path, format="JPEG", quality=88)
