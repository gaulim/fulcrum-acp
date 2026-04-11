# Security Rules

## Secrets (never violate)

- Never hardcode tokens, passwords, or API keys in code
- Use environment variable references only: ${FULCRUM_HMAC_SECRET}
- Never commit .env files
- Never put IPs, hostnames, or Tailscale domains in code
- Never include SSH keys or private keys in the repo

## Configuration Files

- fulcrum.yaml must use ${ENV_VAR} references only, never actual values
- .env.example contains key names only (values are placeholders)

## Before Committing

- Verify gitleaks secret scan passes
- Verify bandit Python security static analysis passes
