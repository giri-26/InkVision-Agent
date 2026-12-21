from pathlib import Path
import warnings
from PIL import Image, UnidentifiedImageError
from services.errors import AppError

_FORMAT_EXTENSIONS = {
    "PNG": {"png"},
    "JPEG": {"jpg", "jpeg"},
    "WEBP": {"webp"},
    "BMP": {"bmp"},
    "TIFF": {"tif", "tiff"},
}


def validate_upload(file_storage, allowed_extensions, max_bytes, max_pixels=40_000_000):
    if not file_storage or not file_storage.filename:
        raise AppError("FILE_REQUIRED", "Choose an image file to upload.", 400)
    filename = Path(file_storage.filename.replace("\\", "/")).name
    if "." not in filename:
        raise AppError("INVALID_FILE_TYPE", "The file must have a supported image extension.", 400)
    extension = filename.rsplit(".", 1)[1].lower()
    if extension not in allowed_extensions:
        raise AppError("INVALID_FILE_TYPE", "This image format is not supported.", 400)
    data = file_storage.read(max_bytes + 1)
    file_storage.seek(0)
    if not data:
        raise AppError("EMPTY_FILE", "The selected file is empty.", 400)
    if len(data) > max_bytes:
        raise AppError("FILE_TOO_LARGE", "The file exceeds the configured upload limit.", 413)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(file_storage.stream) as im:
                image_format = (im.format or "").upper()
                if extension not in _FORMAT_EXTENSIONS.get(image_format, set()):
                    raise AppError("INVALID_IMAGE_FORMAT", "The file contents do not match a supported image format.", 400)
                width, height = im.size
                if width <= 0 or height <= 0 or width * height > max_pixels:
                    raise AppError("IMAGE_TOO_LARGE", f"The image exceeds the {max_pixels:,}-pixel processing limit.", 413)
                im.verify()
    except AppError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, ValueError):
        raise AppError("INVALID_IMAGE", "The uploaded file is not a valid readable image.", 400)
    finally:
        file_storage.seek(0)
    return filename, data
