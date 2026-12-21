from pathlib import Path
from uuid import uuid4
from werkzeug.utils import secure_filename

def ensure_storage_dirs(upload_dir, processed_dir):
    Path(upload_dir).mkdir(parents=True, exist_ok=True)
    Path(processed_dir).mkdir(parents=True, exist_ok=True)

def save_upload(data, original_name, upload_dir):
    safe_name = secure_filename(original_name) or "document.png"
    document_id = uuid4().hex
    suffix = Path(safe_name).suffix.lower() or ".png"
    path = Path(upload_dir) / f"{document_id}{suffix}"
    path.write_bytes(data)
    return document_id, path, safe_name

def processed_path(document_id, processed_dir):
    return Path(processed_dir) / f"{document_id}_enhanced.png"

def bold_variant_path(document_id, processed_dir):
    return Path(processed_dir) / f"{document_id}_bold.png"
