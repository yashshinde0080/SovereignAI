import base64
import io

import pytest
from PIL import Image

from app.images.processing import decode_image_data_url, image_thumbnail


@pytest.mark.parametrize(
    ("image_format", "mime_type"),
    [("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp"), ("GIF", "image/gif")],
)
def test_supported_image_formats_and_preview(image_format, mime_type):
    source = io.BytesIO()
    Image.new("RGB", (24, 12), "red").save(source, format=image_format)
    data_url = f"data:{mime_type};base64,{base64.b64encode(source.getvalue()).decode()}"

    image = decode_image_data_url(data_url)
    assert image.size == (24, 12)
    assert image.mode == "RGB"
    assert Image.open(io.BytesIO(image_thumbnail(image))).format == "JPEG"


def test_image_decoder_rejects_mime_mismatch_and_invalid_payload():
    source = io.BytesIO()
    Image.new("RGB", (2, 2)).save(source, format="PNG")
    png = base64.b64encode(source.getvalue()).decode()
    with pytest.raises(ValueError, match="MIME type"):
        decode_image_data_url(f"data:image/jpeg;base64,{png}")
    with pytest.raises(ValueError, match="base64 data URL"):
        decode_image_data_url("https://example.invalid/image.png")
