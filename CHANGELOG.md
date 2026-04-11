# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- CLI tool (`flc`) with `status`, `send`, `restore` subcommands
- Dockerfile (multi-stage, non-root user, healthcheck)
- docker-compose.yaml with optional Redis via profile
- Architecture documentation (`docs/architecture.md`)
- Korean README (`README.ko.md`) with language toggle
- Redis Streams MessagePort adapter (`RedisMessage`)
- Resilience layer: circuit breaker, retry with backoff, bulkhead
- Telegram bot interface with chat ACL and file attachment
- WebSocket interface with HMAC-SHA256 authentication
- Agent execution layer: ClaudeCodeExecutor, Supervisor with restart policy
- Dispatch, Orchestrate, Observe, Recover use cases
- Ralph Loop: periodic session reset with external memory checkpoint
- GitSnapshot: periodic git-commit backup of state database
- FileWorkspace: external memory storage for agents
- SQLiteMessage and SQLitePersistence adapters
- Domain entities: Command (state machine), Agent, Squad, Events
- YAML config loader with environment variable expansion
- Initial project scaffolding
- Clean architecture 4-layer structure (Domain, Use Cases, Ports, Adapters)
- Security gate CI (gitleaks, bandit, pip-audit)
