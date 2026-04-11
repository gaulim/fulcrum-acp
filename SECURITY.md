# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability, **do not open a public issue.**
Please report it privately via:

- GitHub Security Advisories (private reporting)

## Security Practices

- All secrets are managed via environment variables (.env, gitignored)
- Automatic secret scanning on every PR (gitleaks)
- Python security static analysis (bandit)
- Dependency vulnerability scanning (pip-audit)
- Pre-commit hooks block private keys and large files
