"""Image processing: WebP conversion, a thumbnail, and a blurhash placeholder.

Pure functions over bytes in, bytes/values out — no Storage or Firestore access here, so
this is fully unit-testable without any emulator or live bucket.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

import blurhash
from PIL import Image, ImageOps

THUMBNAIL_MAX_DIMENSION = 400
WEBP_QUALITY = 82
# 4x3 blurhash components is the library's own suggested default: enough detail for a
# placeholder, small enough to store as a ~30-character string in Firestore.
BLURHASH_COMPONENTS = (4, 3)


@dataclass(frozen=True, slots=True)
class ProcessedImage:
    original_webp: bytes
    thumbnail_webp: bytes
    width: int
    height: int
    blurhash: str


def process_image(raw: bytes) -> ProcessedImage:
    """Decode `raw`, convert to WebP, generate a thumbnail and a blurhash.

    Raises on data that can't be decoded or encoded — a corrupt or non-image upload must not
    produce a broken asset. ProcessingService logs it and stops; retrying the event couldn't
    help.
    """
    with Image.open(BytesIO(raw)) as opened:
        # Phone cameras store the sensor's orientation in EXIF rather than rotating the
        # pixels; apply it, since the re-encoded WebP carries no EXIF to rotate it later.
        upright = ImageOps.exif_transpose(opened)
        # Transparency isn't only RGBA: palette (P) and greyscale (LA) images carry it too, and
        # a plain RGB conversion would paint their clear areas black.
        decoded = upright.convert("RGBA" if upright.has_transparency_data else "RGB")
        width, height = decoded.size

        original_webp = _to_webp(decoded)

        thumb = decoded.copy()
        thumb.thumbnail(
            (THUMBNAIL_MAX_DIMENSION, THUMBNAIL_MAX_DIMENSION), Image.Resampling.LANCZOS
        )
        thumbnail_webp = _to_webp(thumb)

        hash_source = decoded.copy()
        hash_source.thumbnail((100, 100), Image.Resampling.LANCZOS)  # a tiny sample is enough
        hash_str = blurhash.encode(hash_source, *BLURHASH_COMPONENTS)

    return ProcessedImage(
        original_webp=original_webp,
        thumbnail_webp=thumbnail_webp,
        width=width,
        height=height,
        blurhash=hash_str,
    )


def _to_webp(img: Image.Image) -> bytes:
    buffer = BytesIO()
    img.save(buffer, format="WEBP", quality=WEBP_QUALITY)
    return buffer.getvalue()
