from flask import Blueprint, current_app, render_template

document_bp = Blueprint("documents", __name__)

@document_bp.get("/")
def home():
    return render_template("index.html",
                           max_upload_mb=current_app.config["MAX_UPLOAD_BYTES"] // (1024 * 1024),
                           allowed_extensions=sorted(current_app.config["ALLOWED_EXTENSIONS"]))
