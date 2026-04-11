# Python 3.14 Coding Rules

## Version

- Python 3.14+ required
- Do NOT use `from __future__ import annotations`
  (Deferred annotation evaluation is the default since Python 3.14)

## Type Hints

- Type hints required on all function signatures (parameters + return)
- Use PEP 695 type syntax: `type Vec[T] = Iterable[tuple[T, T]]`
- Use `X | None` instead of `Optional[X]`
- Use `X | Y` instead of `Union[X, Y]`
- Use lowercase built-in generics: `dict[str, Any]` (never `typing.Dict`)

## Data Classes

- Use @dataclass for data containers
- Use @dataclass(frozen=True) for immutable data
- NamedTuple only for simple return values

## Async

- All I/O-bound operations must use async/await
- Use asyncio.TaskGroup (not asyncio.gather)
- Wrap sync blocking calls with asyncio.to_thread()

## Error Handling

- Never use broad `except Exception` — catch specific exceptions only
- Define custom exceptions in domain/
- Use exception chaining: `raise NewError() from original_error`

## Strings

- Use f-strings by default
- Use lazy formatting for logging: `logger.info("count=%d", count)`
- Python 3.14 t-strings may be considered for complex templates

## Imports

- Order: standard library → third-party → local (isort/ruff auto-sorts)
- No wildcard imports (`from x import *`)
- No circular imports — following architecture boundaries prevents this naturally

## Naming

- Variables/functions: snake_case
- Classes: PascalCase
- Constants: UPPER_SNAKE_CASE
- Private: _leading_underscore
- Modules: short snake_case

## Formatter/Linter

- ruff format (formatting)
- ruff check (linting)
- Line length: 100 characters
- Indentation: 4 spaces

## Testing

- pytest + pytest-asyncio
- Test functions: start with test_
- Async tests: @pytest.mark.asyncio
- domain/ tests must have zero external dependencies
- Use mocks only in use_cases/ tests to substitute Ports

## Documentation

- Docstrings required on all public classes/functions
- Google-style docstrings
- English only (for code comments and docstrings)
