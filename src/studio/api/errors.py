"""Shared Studio storage and authorization exceptions (zero external dependencies)."""


class Unauthorized(Exception):
    pass


class Forbidden(Exception):
    pass


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass
