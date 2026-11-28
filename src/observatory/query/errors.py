from __future__ import annotations


class ReportLookupError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def not_found(resource: str, identifier: str) -> ReportLookupError:
    return ReportLookupError(404, "not_found", f"{resource} not found: {identifier}")
