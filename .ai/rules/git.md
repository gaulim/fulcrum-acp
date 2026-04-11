# Git Rules

## Branches

- GitHub Flow: `feat/*` | `fix/*` | `chore/*` → PR → main
- Never push directly to main

## Commit Messages (Conventional Commits)

- Format: `type: Capitalized subject` (subject always starts with uppercase)
- No Co-Authored-By or Signed-off-by footers
- feat: Add new feature
- fix: Fix bug description
- chore: Update config, docs, CI, refactoring
- test: Add/Modify tests
- docs: Add/Modify documentation
- Split commits semantically — one concern per commit
- Dependency changes (pyproject.toml, uv.lock, etc.) must be a separate commit

## ADR (Architecture Decision Records)

- Record when: trade-off exists and alternative choices were also reasonable
- Skip when: change is self-evident (DRY refactor, rename, typo) or has no architectural impact
- Location: `docs/adr/NNN-title.md` (use 000-template.md)

## Pull Requests

- Run `make ci` locally and confirm all checks pass before creating a PR
- Squash Merge to main
- Security gate must pass
- Delete branch after merge
