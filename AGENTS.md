# AGENTS.md — Fulcrum ACP

> Agent Control Plane from your palm

## Project Overview

Fulcrum is an Agent Control Plane for remote commanding of AI agents.
See docs/fulcrum-prd.md for full spec, docs/tech-evaluation.md for technical background.
Check docs/adr/ for design change history.

## Rules

- .ai/rules/architecture.md — Layer boundaries and dependency direction
- .ai/rules/security.md — Secret management and security rules
- .ai/rules/git.md — Commit messages and branch naming
- .ai/coding/python.md — Python 3.14 coding rules and best practices

Read and follow all rule documents above.

## Common Commands

- `make ci` — Run all CI checks locally (lint + test + security + markdown + config-check)
- `make test` — Run all tests
- `make lint` — Lint check
- `make format` — Auto-format code
- `make security` — Security scan (bandit + gitleaks)
