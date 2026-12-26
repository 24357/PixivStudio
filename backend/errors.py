from __future__ import annotations


class AppError(Exception):
    """An expected error that should be shown to the user."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "error",
        status_code: int = 400,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class NotAuthenticatedError(AppError):
    def __init__(self, message: str = "需要先登录 Pixiv") -> None:
        super().__init__(message, code="not_authenticated", status_code=401)


class PixivError(AppError):
    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message, code="pixiv_error", status_code=status_code)

