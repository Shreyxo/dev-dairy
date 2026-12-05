import io
import uuid
from urllib.parse import urlparse
from django.core.files.base import ContentFile
from PIL import Image, ImageOps


MAX_IMAGE_BYTES = 5 * 1024 * 1024


def process_uploaded_image(uploaded_file, prefix='img', max_size=(1280, 1280), max_bytes=MAX_IMAGE_BYTES):
    """Validate and re-encode an uploaded raster image to strip payloads/EXIF."""
    if not uploaded_file:
        return None, None
    if uploaded_file.size > max_bytes:
        return None, 'Image must be under 5MB'

    try:
        raw_bytes = uploaded_file.read()
        verify_img = Image.open(io.BytesIO(raw_bytes))
        verify_img.verify()

        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)
        img.thumbnail(max_size, Image.Resampling.LANCZOS)

        out = io.BytesIO()
        if img.mode in ('RGBA', 'LA', 'P'):
            if img.mode == 'P':
                img = img.convert('RGBA')
            img.save(out, format='PNG', optimize=True)
            ext = 'png'
            out_content_type = 'image/png'
        else:
            if img.mode != 'RGB':
                img = img.convert('RGB')
            img.save(out, format='JPEG', quality=85, optimize=True)
            ext = 'jpg'
            out_content_type = 'image/jpeg'

        processed = ContentFile(out.getvalue(), name=f'{prefix}_{uuid.uuid4().hex[:10]}.{ext}')
        processed.content_type = out_content_type
        return processed, None
    except Exception:
        return None, 'File must be a valid image (JPEG, PNG, GIF, or WebP)'


def sanitize_external_url(raw_url):
    """Allow only http/https external URLs; return normalized string or None if invalid."""
    cleaned = (raw_url or '').strip()
    if not cleaned:
        return ''
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ('http', 'https') or not parsed.netloc:
        return None
    return cleaned
