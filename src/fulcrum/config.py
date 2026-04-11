"""fulcrum.yaml parser with environment variable expansion and pathlib handling."""

import os
import re
from pathlib import Path

import yaml

_ENV_VAR_PATTERN = re.compile(r"\$\{([^}]+)}")


def _expand_env_vars(value: str) -> str:
    """Replace ${VAR_NAME} references with environment variable values."""

    def _replacer(match: re.Match) -> str:
        var_name = match.group(1)
        env_value = os.environ.get(var_name)
        if env_value is None:
            raise KeyError(f"Environment variable not set: {var_name}")
        return env_value

    return _ENV_VAR_PATTERN.sub(_replacer, value)


def _expand_recursive(obj: object) -> object:
    """Recursively expand env vars in strings and resolve ~ in path-like values."""
    if isinstance(obj, str):
        expanded = _expand_env_vars(obj)
        if expanded.startswith("~") or expanded.startswith("/"):
            return str(Path(expanded).expanduser())
        return expanded
    if isinstance(obj, dict):
        return {k: _expand_recursive(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_expand_recursive(item) for item in obj]
    return obj


def load_config(path: str | Path = "fulcrum.yaml") -> dict:
    """Load and parse fulcrum.yaml with env var expansion and path resolution.

    Args:
        path: Path to the YAML config file.

    Returns:
        Parsed and expanded configuration dictionary.

    Raises:
        FileNotFoundError: If the config file does not exist.
        KeyError: If a referenced environment variable is not set.
    """
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with config_path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    return _expand_recursive(raw)
