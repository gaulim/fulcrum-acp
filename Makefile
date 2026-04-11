.PHONY: lint format test security markdown config-check ci

HEADER = @echo "\n━━━ $(1) ━━━"

lint:
	$(call HEADER,🔍 Lint)
	@uv run ruff check .
	@uv run ruff format --check .

format:
	@uv run ruff format .
	@uv run ruff check --fix .

test:
	$(call HEADER,🧪 Test)
	@uv run pytest -v

security:
	$(call HEADER,🔒 Bandit)
	@uv run bandit -r src/fulcrum/ -ll
	$(call HEADER,🔒 Gitleaks)
	@gitleaks detect --source . --no-banner

markdown:
	$(call HEADER,📝 Markdown Lint)
	@markdownlint-cli2 "**/*.md"

config-check:
	$(call HEADER,⚙️  Config Check)
	@if grep -rn 'password\|token\|secret\|key' fulcrum.yaml | grep -v '\$${' | grep -v '_env:' | grep -v '#'; then \
		echo "ERROR: Hardcoded secret found in fulcrum.yaml"; \
		exit 1; \
	fi
	@echo "config-check passed"

ci: lint test security markdown config-check
	@echo "\n✅ All CI checks passed"
