from flask import jsonify
from services.errors import AppError

def register_error_handlers(app):
    @app.errorhandler(AppError)
    def handle_app_error(error):
        return jsonify({"status": "error", "error": {"code": error.code, "message": error.message}}), error.status

    @app.errorhandler(413)
    def handle_too_large(_error):
        return jsonify({"status": "error", "error": {"code": "FILE_TOO_LARGE", "message": "The file exceeds the configured upload limit."}}), 413

    @app.errorhandler(404)
    def handle_not_found(_error):
        return jsonify({"status": "error", "error": {"code": "NOT_FOUND", "message": "The requested resource was not found."}}), 404

    @app.errorhandler(500)
    def handle_server_error(_error):
        return jsonify({"status": "error", "error": {"code": "INTERNAL_ERROR", "message": "An unexpected server error occurred."}}), 500
