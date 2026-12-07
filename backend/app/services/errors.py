"""Domain exception types raised by services and translated by HTTP routes."""
from __future__ import annotations


class AppError(Exception):
    def __init__(self, status: int, message: str, code: str = "ERROR"):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code
