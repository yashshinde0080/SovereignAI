"""Safe decoding and thumbnail generation for chat image inputs."""

import base64
import binascii
import io
import re

from PIL import Image, UnidentifiedImageError

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_DIMENSION = 10_000
_DATA_URL = re.compile(r"^data:(image/(?:png|jpeg|webp|gif));base64,([A-Za-z0-9+/]*={0,2})$")
_MIME_BY_FORMAT = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp", "GIF": "image/gif"}


def decode_image_data_url(data_url: str, max_pixels: int = MAX_IMAGE_PIXELS):
    """Validate a base64 image data URL and return its first frame as a PIL image."""
    match = _DATA_URL.fullmatch(data_url or "")
    if not match:
        raise ValueError("Images must use a supported base64 data URL")
    mime_type, encoded = match.groups()
    if len(encoded) > ((MAX_IMAGE_BYTES + 2) // 3) * 4:
        raise ValueError("Images must be 10MB or smaller")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Invalid base64 image data") from exc
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Images must be between 1 byte and 10MB")

    try:
        image = Image.open(io.BytesIO(raw))
        image.verify()
        image = Image.open(io.BytesIO(raw))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Image file is malformed or unsupported") from exc

    if _MIME_BY_FORMAT.get(image.format) != mime_type:
        raise ValueError("Image content does not match its MIME type")
    width, height = image.size
    if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION or width * height > max_pixels:
        raise ValueError("Image dimensions exceed the 10000px / 40 megapixel limit")
    image.seek(0)
    return image.convert("RGB")


def image_thumbnail(image: Image.Image, size: tuple[int, int] = (320, 320)) -> bytes:
    """Create a bounded JPEG thumbnail without modifying the source image."""
    preview = image.copy()
    preview.thumbnail(size)
    output = io.BytesIO()
    preview.save(output, format="JPEG", quality=82, optimize=True)
    return output.getvalue()
