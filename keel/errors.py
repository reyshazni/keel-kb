"""The one exception type that reaches the user as a message instead of a traceback."""


class KeelError(Exception):
    """A user-facing failure: the CLI prints the message and exits with the code."""

    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code
