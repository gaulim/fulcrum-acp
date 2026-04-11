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

## Pull Requests

- Squash Merge to main
- Security gate must pass
- Delete branch after merge
