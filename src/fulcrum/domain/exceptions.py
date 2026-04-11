"""Domain-level exceptions for Fulcrum."""


class ExecutionError(Exception):
    """Raised when a command execution fails."""


class ExecutionTimeout(ExecutionError):
    """Raised when a command execution exceeds its time limit."""


class SupervisorError(Exception):
    """Raised when the supervisor encounters an unrecoverable error."""
