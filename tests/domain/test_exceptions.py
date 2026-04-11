"""Tests for domain exceptions — zero external dependencies."""

from fulcrum.domain.exceptions import (
    ExecutionError,
    ExecutionTimeout,
    SupervisorError,
)


class TestExceptionHierarchy:
    def test_execution_timeout_is_execution_error(self) -> None:
        assert issubclass(ExecutionTimeout, ExecutionError)

    def test_execution_error_is_exception(self) -> None:
        assert issubclass(ExecutionError, Exception)

    def test_supervisor_error_is_exception(self) -> None:
        assert issubclass(SupervisorError, Exception)

    def test_execution_error_message(self) -> None:
        exc = ExecutionError("something broke")
        assert str(exc) == "something broke"

    def test_execution_timeout_message(self) -> None:
        exc = ExecutionTimeout("timed out after 300s")
        assert str(exc) == "timed out after 300s"
