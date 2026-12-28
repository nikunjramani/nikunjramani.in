"""Raw upload → public WebP derivatives + a media_assets document.

Only `uploads/media/<id>/original.<ext>` is new work; everything written here lands under
public/ with other filenames, so the trigger never re-fires on its own output. Storage
events are at-least-once: a redelivered event finds the asset recorded and stops.
"""

from __future__ import annotations

from PIL import Image

from kernel.logging import get_logger
from kernel.timestamps import now_iso
from shared.generated import MediaAsset
from src.media.bucket import UPLOAD_PATTERN, processed_path, public_url, thumbnail_path
from src.media.processing.image import process_image
from src.media.processing.repository import NewAssetRepository
from src.media.processing.storage import ProcessingStorage

log = get_logger(__name__)

# What Pillow raises for bytes it can't turn into an image: not an image or truncated
# (OSError, which UnidentifiedImageError subclasses), a corrupt PNG chunk (SyntaxError,
# ValueError), or a decompression bomb.
_BAD_IMAGE = (OSError, SyntaxError, ValueError, Image.DecompressionBombError)


class ProcessingService:
    def __init__(
        self,
        repo: NewAssetRepository | None = None,
        storage: ProcessingStorage | None = None,
    ) -> None:
        self._repo = repo if repo is not None else NewAssetRepository()
        self._storage = storage if storage is not None else ProcessingStorage()

    def handle_upload(self, object_name: str, *, uploaded_by: str | None) -> str | None:
        """Process one finalized object; returns the new asset id, or None when it isn't new
        work or was already done."""
        match = UPLOAD_PATTERN.match(object_name)
        if not match:
            return None  # not a raw upload — including our own derivatives
        asset_id = match.group("id")
        if self._repo.exists(asset_id):
            log.info("media already processed", extra={"extra_fields": {"id": asset_id}})
            return None

        # Outside the try: a failed download is worth retrying, unlike a bad image.
        raw = self._storage.download_bytes(object_name)
        try:
            processed = process_image(raw)
        except _BAD_IMAGE as exc:
            # No asset, and nothing to retry — a redelivery would fail the same way (Eventarc
            # retries any error for up to a day).
            log.error(
                "upload is not a usable image",
                extra={"extra_fields": {"id": asset_id, "error": repr(exc)}},
            )
            return None
        self._storage.upload_bytes(
            processed_path(asset_id), processed.original_webp, content_type="image/webp"
        )
        self._storage.upload_bytes(
            thumbnail_path(asset_id), processed.thumbnail_webp, content_type="image/webp"
        )
        asset = MediaAsset(
            url=public_url(processed_path(asset_id)),  # type: ignore[arg-type]
            path=object_name,
            type="image",  # type: ignore[arg-type]
            contentType="image/webp",
            sizeBytes=len(processed.original_webp),
            width=processed.width,
            height=processed.height,
            blurhash=processed.blurhash,
            thumbnailUrl=public_url(thumbnail_path(asset_id)),  # type: ignore[arg-type]
            uploadedBy=uploaded_by,
            uploadedAt=now_iso(),  # type: ignore[arg-type]
        )
        self._repo.create(asset_id, asset)
        log.info("media processed", extra={"extra_fields": {"id": asset_id}})
        return asset_id
