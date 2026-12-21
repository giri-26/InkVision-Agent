from flask import Flask, render_template
from config import Config
from routes.api_routes import api_bp
from routes.document_routes import document_bp
from routes.errors import register_error_handlers
from services.storage import ensure_storage_dirs
from services.logging_utils import configure_logging

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    app.config["MAX_CONTENT_LENGTH"] = app.config.get("MAX_UPLOAD_BYTES", 10 * 1024 * 1024)
    configure_logging(app.config.get("LOG_LEVEL", "INFO"))
    ensure_storage_dirs(app.config["UPLOAD_DIR"], app.config["PROCESSED_DIR"])
    app.register_blueprint(document_bp)
    app.register_blueprint(api_bp, url_prefix="/api")
    register_error_handlers(app)
    return app

app = create_app()

if __name__ == "__main__":
    # Local development only. Do not expose Flask debug mode to the internet.
    app.run(host="127.0.0.1", port=5000, debug=False)
