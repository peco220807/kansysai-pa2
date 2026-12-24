class AppError(Exception):
    """Error in the BE-06 format: {"error": {"code", "message", "details"}}."""

    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        self.status, self.code, self.message, self.details = status, code, message, details or {}


def not_found() -> AppError:
    return AppError(404, "not_found", "Not found.")
