# Fulcrum — PoC 구현 PRD

> *Agent Control Plane from your palm*
>
> **버전**: 1.0
> **작성일**: 2026-04-05
> **프로젝트명**: Fulcrum
> **CLI**: `flc`
> **Git 리포**: `fulcrum-acp`
> **목적**: Claude Code에서 구현할 PoC의 완전한 스펙
> **참조**: `tech-evaluation.md` (기술 평가서) 를 반드시 함께 읽을 것

---

## 1. 프로젝트 개요

### 한 문장 정의

Mac Studio 1대에서 여러 Claude Code 인스턴스를 Telegram으로 지휘하고, 오프라인 복원력을 갖추며, config 한 줄로 브로커를 교체하여 멀티 PC로 확장 가능한 에이전트 오케스트레이터.

### 성공 기준

1. Telegram에서 `#mychatbot-1 프로젝트 구조 분석해줘` → Claude Code 실행 → 결과 Telegram 반환
2. 에이전트 크래시 → Supervisor 자동 재시작 → 미처리 명령 재수신 (10초 이내)
3. `fulcrum.yaml`의 `broker.adapter`를 `sqlite` → `redis`로 변경 시 코드 수정 없이 동작
4. `git clone` + `docker compose up`으로 전체 시스템 복원 (30분 이내)

### 기술 스택

- **언어**: Python 3.14+ (asyncio 기반)
- **웹 프레임워크**: FastAPI + uvicorn
- **Telegram**: python-telegram-bot
- **DB**: SQLite (WAL 모드) + aiosqlite
- **Redis**: redis-py (aioredis 통합됨)
- **프로세스 관리**: 자체 Supervisor (asyncio subprocess)
- **배포**: Docker + Docker Compose
- **패키지 관리**: uv

---

## 2. 아키텍처

### 클린 아키텍처 4-레이어

```text
┌──────────────────────────────────────────────────────────┐
│  Adapters (외부 세계 연결 — 교체 가능한 구현체)          │
│                                                          │
│  Interface:   Telegram │ WebSocket │ CLI (flc)           │
│  Messaging:   SQLiteMessage │ RedisMessage               │
│  Executor:    ClaudeCodeExecutor │ Supervisor            │
│  Persistence: SQLitePersistence │ GitSnapshot            │
│  Workspace:   FileWorkspace (external | worktree 선택)   │
└────────────────────────┬─────────────────────────────────┘
                         │ 구현(implements)
┌────────────────────────▼─────────────────────────────────┐
│  Ports (추상 인터페이스 — ABC)                           │
│                                                          │
│  InterfacePort    │ 사용자 입출력                        │
│  MessagePort      │ 메시지 발행/구독                     │
│  ExecutorPort     │ 에이전트 실행                        │
│  PersistencePort  │ 오케스트레이션 상태 저장/조회        │
│  WorkspacePort    │ 에이전트 작업 메모리 (Ralph Loop)    │
└────────────────────────┬─────────────────────────────────┘
                         │ 의존
┌────────────────────────▼─────────────────────────────────┐
│  Use Cases (앱 로직 — Port를 통해서만 외부와 소통)       │
│                                                          │
│  Dispatch     │ 명령 발행 + 결정론적 라우팅              │
│  Orchestrate  │ 에이전트 조율 (실행 위임 + 결과 수집)    │
│  Observe      │ 헬스체크 + 상태 모니터링                 │
│  Recover      │ 크래시 복구 + Ralph Loop 세션 리셋       │
└────────────────────────┬─────────────────────────────────┘
                         │ 의존
┌────────────────────────▼─────────────────────────────────┐
│  Domain (순수 비즈니스 규칙 — 외부 의존성 제로)          │
│                                                          │
│  Command      │ 명령 엔티티 + 상태 전이 규칙             │
│  Agent        │ 에이전트/소대 엔티티                     │
│  Events       │ 도메인 이벤트 (CommandDispatched 등)     │
└──────────────────────────────────────────────────────────┘

※ 의존성은 항상 안쪽(아래)을 향한다.
  Domain은 아무것도 모르고, Adapter는 모든 것을 안다.
```

### 설계 원칙

1. **Port/Adapter 추상화**: 5개 Port 인터페이스. Config 한 줄로 Adapter 교체
2. **결정론적 오케스트레이션**: 라우팅/상태관리에 LLM 토큰 제로
3. **Ralph Loop**: 에이전트 N회 반복 후 세션 리셋 + 외부 메모리 복원
4. **상태 외부화**: 모든 상태는 SQLite + Git에 저장. 컨텍스트 윈도우 비의존
5. **Graceful Degradation**: 메시지 어댑터 장애 시 로컬 큐 폴백
6. **OS 독립**: pathlib, YAML config, Docker. OS API 직접 호출 금지
7. **의존성 방향**: Domain ← Use Cases ← Ports ← Adapters. 안쪽은 바깥을 모른다

---

## 3. 디렉토리 구조

```text
fulcrum-acp/
│
│ ── 프로젝트 설정 ──
├── pyproject.toml                  # 프로젝트 메타 + [project.scripts] flc 등록
├── fulcrum.yaml                    # 런타임 설정 (단일 진실 소스)
├── docker-compose.yaml             # 전체 스택 기동
├── Dockerfile                      # Agent 이미지
├── .env.example                    # 시크릿 템플릿 (실제 값 없음)
├── .gitignore
├── .editorconfig                   # 에디터 무관 포맷 통일 (들여쓰기, 줄바꿈)
├── .pre-commit-config.yaml         # 사전 커밋 보안 훅
├── bandit.yaml                     # bandit 설정
│
│ ── 프로젝트 문서 ──
├── LICENSE                         # Apache 2.0
├── README.md                       # 면책 문구 포함
├── SECURITY.md                     # 보안 정책
├── CHANGELOG.md                    # 버전별 변경 이력 (Keep a Changelog 형식)
│
│ ── AI 도구 지침 ──
├── AGENTS.md                       # AI 에이전트 공용 지침 (AI 도구 무관)
├── CLAUDE.md                       # Claude Code 전용 (AGENTS.md 참조)
├── .ai/                            # AI 도구 공용 규칙 (Claude, Cursor, Copilot 등)
│   ├── rules/
│   │   ├── architecture.md         # 레이어 경계 + 의존성 방향
│   │   ├── security.md             # 시크릿 금지, .env 규칙
│   │   └── git.md                  # 커밋 메시지, 브랜치 네이밍
│   └── coding/
│       └── python.md               # Python 3.14 코딩 규칙 + 베스트 프랙티스
├── .claude/                        # Claude Code 전용 설정
│   └── settings.json               # 권한 설정
│
│ ── CI/CD ──
├── .github/
│   └── workflows/
│       ├── security.yaml           # 보안 게이트 CI
│       └── test.yaml               # 테스트 CI
│
│ ── 소스 코드 (src 레이아웃) ──
├── src/
│   └── fulcrum/
│       ├── __init__.py             # 패키지 초기화 + __version__
│       ├── __main__.py             # python -m fulcrum 지원
│       ├── py.typed                # 타입 힌트 지원 마커 (빈 파일)
│       ├── main.py                 # 앱 진입점 (어댑터 조립 + 실행)
│                                                          │
│       ├── domain/                 # ① 순수 비즈니스 규칙 (외부 의존성 제로)
│       │   ├── __init__.py
│       │   ├── command.py          # Command 엔티티 + 상태 전이 규칙
│       │   ├── agent.py            # Agent, Squad 엔티티
│       │   └── events.py           # 도메인 이벤트 (CommandDispatched 등)
│                                                          │
│       ├── use_cases/              # ② 애플리케이션 로직 (Port를 통해서만 외부 소통)
│       │   ├── __init__.py
│       │   ├── dispatch.py         # 명령 발행 + 결정론적 라우팅
│       │   ├── orchestrate.py      # 에이전트 조율 (실행 위임 + 결과 수집)
│       │   ├── observe.py          # 헬스체크 + 상태 모니터링
│       │   └── recover.py          # 크래시 복구 + Ralph Loop 세션 리셋
│                                                          │
│       ├── ports/                  # ③ 추상 인터페이스 (ABC)
│       │   ├── __init__.py
│       │   ├── interface_port.py   # 사용자 입출력
│       │   ├── message_port.py     # 메시지 발행/구독
│       │   ├── executor_port.py    # 에이전트 실행
│       │   ├── persistence_port.py # 오케스트레이션 상태 저장/조회
│       │   └── workspace_port.py   # Ralph Loop 메모리 (프로젝트 종속)
│                                                          │
│       └── adapters/               # ④ 구체적 기술 구현 (Port를 구현)
│           ├── __init__.py
│           ├── messaging/
│           │   ├── __init__.py
│           │   ├── sqlite_message.py
│           │   └── redis_message.py
│           ├── persistence/
│           │   ├── __init__.py
│           │   ├── sqlite_persistence.py
│           │   └── git_snapshot.py
│           ├── executor/
│           │   ├── __init__.py
│           │   ├── claude_executor.py
│           │   └── supervisor.py
│           ├── interface/
│           │   ├── __init__.py
│           │   ├── telegram_interface.py
│           │   ├── websocket_interface.py
│           │   └── cli_interface.py
│           ├── workspace/
│           │   ├── __init__.py
│           │   └── file_workspace.py   # WorkspacePort → external 또는 worktree 모드
│           └── factory.py          # Config → 어댑터 조립 (DI 컨테이너)
│
│ ── 테스트 (src 바깥, 독립 실행) ──
├── tests/
│   ├── conftest.py                 # 공용 pytest fixtures
│   ├── domain/                     # 도메인 단위 테스트 (외부 의존성 제로)
│   ├── use_cases/                  # 유스케이스 테스트 (Port를 mock)
│   ├── adapters/                   # 어댑터 통합 테스트
│   └── e2e/                        # 전체 흐름 E2E
│
│ ── 문서 ──
├── docs/
│   ├── fulcrum-prd.md              # 이 문서 (v1.0 동결)
│   ├── tech-evaluation.md          # 기술 평가서
│   ├── architecture.md             # 아키텍처 설명
│   └── adr/                        # 설계 변경 기록 (Architecture Decision Records)
│       └── 000-template.md         # ADR 템플릿
│
└── logs/
    └── .gitkeep
```

---

## 4. 핵심 컴포넌트 스펙

### 4.1 fulcrum.yaml

```yaml
gateway:
  host: "0.0.0.0"
  port: 8443
  auth:
    method: "hmac-sha256"
    secret_env: "FULCRUM_HMAC_SECRET"

telegram:
  enabled: true
  token_env: "FULCRUM_TELEGRAM_TOKEN"
  allowed_chat_ids: []              # 비어있으면 모든 채팅 허용 (개발 모드)

broker:
  adapter: "sqlite"                 # "sqlite" | "redis"
  sqlite:
    path: "${FULCRUM_HOME}/state.db"
    poll_interval_ms: 500
  redis:
    url: "redis://localhost:6379"
    stream_prefix: "fulcrum:cmd"

agents:
  - name: "mychatbot-1"
    squad: "mychatbot"
    worktree: "~/projects/mychatbot"
    model: "opus"
    ralph_loop:
      enabled: true
      reset_after_iterations: 10
      storage: "external"             # "external" (기본값) | "worktree"
                                      # external → ~/.fulcrum/workspaces/{agent-name}/
                                      # worktree → {worktree}/.fulcrum/
      memory_channels: ["git_history", "progress_log", "tasks_json"]
  - name: "mychatbot-2"
    squad: "mychatbot"
    worktree: "~/projects/mychatbot"
    model: "sonnet"

supervisor:
  restart_policy: "on-failure"      # "always" | "on-failure" | "never"
  max_restarts: 5
  health_check_interval_sec: 30
  heartbeat_interval_sec: 15

backup:
  snapshot:
    enabled: true
    method: "git-commit"
    interval_min: 5
    retain_count: 48

logging:
  format: "json"
  level: "INFO"
  output: "logs/fulcrum.jsonl"
```

환경변수 참조: `${VAR_NAME}` 형식. pathlib로 `~` 확장. 실제 시크릿은 `.env` 파일에 저장.

> **참고**: 설정 파일의 키 이름(`broker`, `gateway` 등)은 구체적 구현을 지정하는 곳이므로
> 클린 아키텍처의 추상 레이어 이름(Port/Adapter)과 다른 것이 정상입니다.

#### 저장소 분리 원칙

Fulcrum은 두 종류의 데이터를 **다른 위치**에 저장합니다:

```text
~/.fulcrum/                         ← Fulcrum 자체 데이터
├── state.db                        # 오케스트레이션 상태 (명령 큐, 에이전트 상태, 하트비트)
├── snapshots/                      # state.db Git 스냅샷
└── workspaces/                     # Ralph Loop 메모리 (storage: "external" 일 때)
    └── mychatbot-1/                # ralph_loop.enabled: true 인 에이전트만
        ├── progress.json
        ├── tasks.json
        ├── iteration.json
        └── checkpoints/
```

**storage 모드 2가지**:

| 모드 | 경로 | 기본값 | 적합한 경우 |
| ---- | ---- | :----: | ----------- |
| `external` | `~/.fulcrum/workspaces/{agent-name}/` | ✅ | 남의 리포, 공유 리포, worktree 오염 방지 |
| `worktree` | `{worktree}/.fulcrum/` | — | 내 리포, 진행 상태를 프로젝트와 함께 버전관리 |

기본값이 `external`이므로 **다른 리포를 건드리지 않습니다.**
내 프로젝트에서 worktree 모드를 쓰려면 해당 프로젝트의 `.gitignore`에 `.fulcrum/` 추가를 권장합니다.

### 4.2 Domain 레이어

Domain은 프로젝트의 핵심 비즈니스 규칙입니다. 외부 라이브러리 import 없이 순수 Python만으로 작성합니다.

#### domain/command.py — 명령 엔티티

```python
from dataclasses import dataclass, asdict
from enum import Enum
from datetime import datetime, timezone
import uuid, json


class CommandStatus(Enum):
    PENDING = "PENDING"
    DISPATCHED = "DISPATCHED"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"


VALID_TRANSITIONS = {
    CommandStatus.PENDING: {CommandStatus.DISPATCHED},
    CommandStatus.DISPATCHED: {CommandStatus.RUNNING, CommandStatus.PENDING},  # 타임아웃 시 PENDING 복귀
    CommandStatus.RUNNING: {CommandStatus.DONE, CommandStatus.FAILED},
    CommandStatus.FAILED: {CommandStatus.PENDING},  # 재시도
    CommandStatus.DONE: set(),  # 최종 상태
}


@dataclass
class Command:
    id: str
    target_agent: str
    payload: str
    status: CommandStatus
    created_at: str                  # ISO 8601
    trace_id: str
    result: str | None = None
    error: str | None = None
    retry_count: int = 0
    max_retries: int = 3

    @staticmethod
    def create(target: str, payload: str) -> "Command":
        now = datetime.now(timezone.utc).isoformat()
        return Command(
            id=uuid.uuid4().hex,
            target_agent=target,
            payload=payload,
            status=CommandStatus.PENDING,
            created_at=now,
            trace_id=uuid.uuid4().hex[:16],
        )

    def can_retry(self) -> bool:
        return self.status == CommandStatus.FAILED and self.retry_count < self.max_retries

    def transition_to(self, new_status: CommandStatus) -> None:
        if new_status not in VALID_TRANSITIONS.get(self.status, set()):
            raise InvalidTransition(f"{self.status} → {new_status}")
        self.status = new_status

    def to_json(self) -> str:
        d = asdict(self)
        d["status"] = self.status.value
        return json.dumps(d)

    @staticmethod
    def from_json(data: str) -> "Command":
        d = json.loads(data)
        d["status"] = CommandStatus(d["status"])
        return Command(**d)


class InvalidTransition(Exception):
    pass
```

#### domain/agent.py — 에이전트 엔티티

```python
@dataclass
class AgentStatus:
    name: str
    squad: str
    status: str                      # IDLE | RUNNING | UNREACHABLE
    last_heartbeat: str              # ISO 8601
    current_command_id: str | None
    iteration_count: int
    total_commands_processed: int
    total_failures: int
```

#### domain/events.py — 도메인 이벤트

```python
@dataclass
class CommandDispatched:
    command_id: str
    target_agent: str
    trace_id: str

@dataclass
class AgentCrashed:
    agent_name: str
    error: str

@dataclass
class CommandCompleted:
    command_id: str
    result: str
```

### 4.3 Ports 레이어

Port는 "무엇이 필요한지"만 정의하는 추상 인터페이스입니다. 구체적 기술(SQLite, Redis, Telegram 등)을 모릅니다.

#### ports/message_port.py

```python
from abc import ABC, abstractmethod
from typing import Callable, Any
from fulcrum.domain.command import Command, CommandStatus


class MessagePort(ABC):
    """메시지를 보내고 받는다. 방법은 모른다."""

    @abstractmethod
    async def publish(self, channel: str, command: Command) -> None: ...

    @abstractmethod
    async def subscribe(self, channel: str, callback: Callable[[Command], Any]) -> None: ...

    @abstractmethod
    async def update_status(self, command_id: str, status: CommandStatus,
                            result: str = None, error: str = None) -> None: ...
```

#### ports/persistence_port.py

```python
class PersistencePort(ABC):
    """오케스트레이션 상태를 저장하고 조회한다 (~/.fulcrum/state.db).
    Ralph Loop 메모리는 WorkspacePort가 담당."""

    @abstractmethod
    async def save_command(self, command: Command) -> None: ...

    @abstractmethod
    async def find_command(self, command_id: str) -> Command | None: ...

    @abstractmethod
    async def save_agent_status(self, status: AgentStatus) -> None: ...

    @abstractmethod
    async def find_agent_status(self, agent_name: str) -> AgentStatus | None: ...

    @abstractmethod
    async def store_kv(self, key: str, value: dict, ttl: int = 0) -> None: ...

    @abstractmethod
    async def fetch_kv(self, key: str) -> dict | None: ...

    @abstractmethod
    async def snapshot(self) -> None: ...
```

#### ports/workspace_port.py

```python
class WorkspacePort(ABC):
    """에이전트 작업의 Ralph Loop 메모리를 읽고 쓴다.
    storage 모드에 따라 external(~/.fulcrum/workspaces/) 또는 worktree({worktree}/.fulcrum/)에 저장.
    PersistencePort(오케스트레이션 상태)와 분리됨."""

    @abstractmethod
    async def save_progress(self, progress: dict) -> None:
        """현재 진행 상태 저장 (progress.json)"""
        ...

    @abstractmethod
    async def load_progress(self) -> dict | None:
        """마지막 진행 상태 로드"""
        ...

    @abstractmethod
    async def save_tasks(self, tasks: list[dict]) -> None:
        """태스크 목록 저장 (tasks.json)"""
        ...

    @abstractmethod
    async def load_tasks(self) -> list[dict]:
        """태스크 목록 로드"""
        ...

    @abstractmethod
    async def save_checkpoint(self, iteration: int, data: dict) -> None:
        """체크포인트 스냅샷 저장 (checkpoints/checkpoint-NNN.json)"""
        ...

    @abstractmethod
    async def load_latest_checkpoint(self) -> dict | None:
        """가장 최근 체크포인트 로드"""
        ...

    @abstractmethod
    async def get_iteration_count(self) -> int:
        """현재 반복 횟수 조회"""
        ...

    @abstractmethod
    async def set_iteration_count(self, count: int) -> None:
        """반복 횟수 저장"""
        ...
```

#### ports/executor_port.py

```python
class ExecutorPort(ABC):
    """명령을 실행한다. 누가 실행하는지 모른다."""

    @abstractmethod
    async def execute(self, command: Command) -> str: ...
```

#### ports/interface_port.py

```python
class InterfacePort(ABC):
    """사용자와 소통한다. 어떤 채널인지 모른다."""

    @abstractmethod
    async def receive(self) -> str: ...

    @abstractmethod
    async def respond(self, message: str) -> None: ...
```

### 4.4 Use Cases 레이어

Use Case는 애플리케이션 로직입니다. Port를 주입받아 사용하며, 구체적 기술을 모릅니다.

#### use_cases/dispatch.py — 명령 발행 + 라우팅

```python
class DispatchCommand:
    def __init__(self, message_port: MessagePort, persistence_port: PersistencePort):
        self.messages = message_port
        self.persistence = persistence_port

    async def execute(self, raw_input: str, agents: list) -> Command:
        """
        '#에이전트이름 명령내용' 형식 파싱 → Command 생성 → 발행

        '#mychatbot-1 프로젝트 구조 분석해줘'
        → Command(target_agent="mychatbot-1", payload="프로젝트 구조 분석해줘")

        '#소대이름 명령내용' 이면 해당 소대의 IDLE 에이전트에 할당
        에이전트 지정 없으면 → 에러 반환 (자동 라우팅 없음, 결정론적)
        """
        target, payload = self._parse(raw_input, agents)
        command = Command.create(target, payload)
        await self.persistence.save_command(command)
        await self.messages.publish(f"agent:{target}", command)
        return command
```

#### use_cases/orchestrate.py — 에이전트 조율

```python
class OrchestrateAgent:
    def __init__(self, message_port: MessagePort, executor_port: ExecutorPort,
                 persistence_port: PersistencePort):
        self.messages = message_port
        self.executor = executor_port
        self.persistence = persistence_port

    async def handle_command(self, command: Command) -> None:
        """명령 수신 → 로컬 저장 → 실행 위임 → 결과 보고"""
        # 크래시 대비: 실행 전에 로컬에 먼저 저장
        await self.persistence.save_command(command)
        command.transition_to(CommandStatus.RUNNING)
        await self.messages.update_status(command.id, CommandStatus.RUNNING)
        try:
            result = await self.executor.execute(command)
            command.transition_to(CommandStatus.DONE)
            await self.persistence.save_command(command)  # 결과 저장
            await self.messages.update_status(command.id, CommandStatus.DONE, result=result)
        except Exception as e:
            command.transition_to(CommandStatus.FAILED)
            await self.persistence.save_command(command)  # 실패 상태 저장
            await self.messages.update_status(command.id, CommandStatus.FAILED, error=str(e))
```

#### use_cases/recover.py — Ralph Loop 세션 리셋

```python
class RecoverAgent:
    def __init__(self, workspace_port: WorkspacePort):
        self.workspace = workspace_port

    async def checkpoint_if_needed(self, agent_config: dict) -> bool:
        """반복 횟수 확인 → 임계치 도달 시 체크포인트 생성 + 리셋"""
        iteration = await self.workspace.get_iteration_count()
        iteration += 1
        await self.workspace.set_iteration_count(iteration)

        threshold = agent_config["ralph_loop"]["reset_after_iterations"]
        if iteration >= threshold:
            # 체크포인트 저장
            progress = await self.workspace.load_progress()
            tasks = await self.workspace.load_tasks()
            await self.workspace.save_checkpoint(iteration, {
                "progress": progress,
                "tasks": tasks,
            })
            # git commit으로 스냅샷
            # → adapters에서 git commit 실행
            await self.workspace.set_iteration_count(0)
            return True  # 세션 리셋 필요
        return False

    async def restore_from_checkpoint(self) -> dict | None:
        """가장 최근 체크포인트에서 복원"""
        return await self.workspace.load_latest_checkpoint()
```

**Ralph Loop 데이터 흐름**:

```text
명령 수신 → orchestrate.handle_command() 실행
         → recover.checkpoint_if_needed() 호출
         → iteration < threshold: 계속 진행
         → iteration >= threshold:
             workspace.save_checkpoint() → storage 모드에 따른 경로에 저장
             workspace.set_iteration_count(0)
             → 다음 명령부터 새 세션으로 실행

복원 시 → recover.restore_from_checkpoint()
       → workspace.load_latest_checkpoint()
       → 진행 상태 + 미완료 태스크 복원
       → 이어서 실행
```

#### use_cases/observe.py — 헬스체크

```text
1. 주기적으로 각 에이전트의 하트비트 확인 (persistence_port.fetch_kv)
2. heartbeat_interval_sec * 2 이상 미수신 시 → UNREACHABLE 상태로 변경
3. 로그 기록 + 알림 (선택)
```

### 4.5 Adapters 레이어

Adapter는 Port를 구현하는 구체적 기술 코드입니다. 교체 가능하며, Config에 따라 선택됩니다.

#### adapters/messaging/sqlite_message.py — MessagePort 구현

- `commands` 테이블: id, target_agent, payload, status, created_at, trace_id, result, error, retry_count
- `subscribe()`: asyncio.sleep(poll_interval_ms/1000)으로 폴링. status=PENDING인 행을 SELECT → DISPATCHED로 UPDATE → callback 호출
- WAL 모드 활성화: `PRAGMA journal_mode=WAL`
- 동시 접근: aiosqlite + 커넥션 풀

#### adapters/messaging/redis_message.py — MessagePort 구현

- `publish()`: XADD로 Redis Stream에 추가
- `subscribe()`: XREADGROUP으로 Consumer Group 구독
- `update_status()`: XADD로 상태 변경 이벤트 발행
- Consumer Group: `fulcrum-agents`, Consumer: agent name

#### adapters/executor/claude_executor.py — ExecutorPort 구현

```python
class ClaudeCodeExecutor(ExecutorPort):
    async def execute(self, command: Command) -> str:
        """Claude Code를 subprocess로 실행하고 결과 반환"""
        proc = await asyncio.create_subprocess_exec(
            "claude",
            "--model", self.model,
            "--print",                   # 비대화형 모드
            "--output-format", "json",
            "-p", command.payload,
            cwd=self.worktree,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(),
            timeout=300                  # 5분 타임아웃
        )
        if proc.returncode != 0:
            raise ExecutionError(stderr.decode())
        return stdout.decode()
```

#### adapters/executor/supervisor.py — 프로세스 감시

```text
1. 에이전트 프로세스를 subprocess로 실행
2. 프로세스 종료 감지 시:
   a. exit code 확인
   b. restart_policy에 따라 재시작 판단
   c. 재시작 횟수 < max_restarts이면 재시작
   d. 초과 시 UNREACHABLE 상태로 변경 + 로그 경고
3. 하트비트 미수신 감지 시:
   a. 프로세스 kill → 재시작
```

#### adapters/interface/telegram_interface.py — InterfacePort 구현

- 메시지 수신 → `#` 접두사 파싱 → Use Case(Dispatch) 호출
- 결과 수신 → Telegram 메시지로 전송 (긴 결과는 파일로 첨부)
- 명령어: `/status` (시스템 상태), `/agents` (에이전트 목록), `/help`
- allowed_chat_ids가 비어있으면 모든 채팅 허용 (개발 모드)

#### adapters/interface/websocket_interface.py — InterfacePort 구현

- FastAPI 앱
- WebSocket 엔드포인트: `/ws` (양방향 통신)
- HTTP 엔드포인트: `POST /api/command` (단방향 명령 발행)
- `GET /api/status` (전체 시스템 상태)
- `GET /api/agents` (에이전트 목록 + 상태)
- HMAC-SHA256 인증 미들웨어

#### adapters/persistence/sqlite_persistence.py — PersistencePort 구현

SQLite 스키마:

```sql
CREATE TABLE commands (
    id TEXT PRIMARY KEY,
    target_agent TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL,
    trace_id TEXT NOT NULL,
    result TEXT,
    error TEXT,
    retry_count INTEGER DEFAULT 0,
    max_retries INTEGER DEFAULT 3,
    updated_at TEXT
);

CREATE TABLE agent_status (
    name TEXT PRIMARY KEY,
    squad TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'IDLE',
    last_heartbeat TEXT,
    current_command_id TEXT,
    iteration_count INTEGER DEFAULT 0,
    total_commands_processed INTEGER DEFAULT 0,
    total_failures INTEGER DEFAULT 0
);

CREATE TABLE kv_store (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    ttl INTEGER DEFAULT 0,
    updated_at TEXT
);

CREATE INDEX idx_commands_status ON commands(status);
CREATE INDEX idx_commands_target ON commands(target_agent);
```

#### adapters/workspace/file_workspace.py — WorkspacePort 구현

storage 모드에 따라 `~/.fulcrum/workspaces/{agent-name}/` 또는 `{worktree}/.fulcrum/`에 JSON 파일로 저장합니다.

```python
class FileWorkspace(WorkspacePort):
    """파일 기반 Ralph Loop 메모리.
    external 모드: ~/.fulcrum/workspaces/{agent_name}/
    worktree 모드: {worktree}/.fulcrum/
    """

    def __init__(self, agent_name: str, worktree: str, storage: str = "external"):
        if storage == "worktree":
            self.base_path = Path(worktree).expanduser() / ".fulcrum"
        else:  # external (기본값)
            self.base_path = Path("~/.fulcrum/workspaces").expanduser() / agent_name
        self.base_path.mkdir(parents=True, exist_ok=True)
        (self.base_path / "checkpoints").mkdir(exist_ok=True)

    async def save_progress(self, progress: dict) -> None:
        await self._write_json("progress.json", progress)

    async def load_progress(self) -> dict | None:
        return await self._read_json("progress.json")

    async def save_tasks(self, tasks: list[dict]) -> None:
        await self._write_json("tasks.json", tasks)

    async def load_tasks(self) -> list[dict]:
        return await self._read_json("tasks.json") or []

    async def save_checkpoint(self, iteration: int, data: dict) -> None:
        filename = f"checkpoints/checkpoint-{iteration:03d}.json"
        await self._write_json(filename, data)

    async def load_latest_checkpoint(self) -> dict | None:
        checkpoints = sorted(
            (self.base_path / "checkpoints").glob("checkpoint-*.json")
        )
        if not checkpoints:
            return None
        return await self._read_json(checkpoints[-1].name)

    async def get_iteration_count(self) -> int:
        data = await self._read_json("iteration.json")
        return data.get("count", 0) if data else 0

    async def set_iteration_count(self, count: int) -> None:
        await self._write_json("iteration.json", {"count": count})
```

#### adapters/factory.py — DI 컨테이너

```python
def create_adapters(config: dict) -> dict:
    """Config를 읽고 적절한 Adapter 인스턴스를 생성하여 반환"""
    adapter_type = config["broker"]["adapter"]

    if adapter_type == "sqlite":
        message_port = SQLiteMessage(config["broker"]["sqlite"])
        persistence_port = SQLitePersistence(config["broker"]["sqlite"])
    elif adapter_type == "redis":
        message_port = RedisMessage(config["broker"]["redis"])
        persistence_port = SQLitePersistence(config["broker"]["sqlite"])  # 상태 저장은 항상 SQLite
    else:
        raise ValueError(f"Unknown adapter: {adapter_type}")

    # 에이전트별 WorkspacePort 생성
    workspace_ports = {}
    for agent in config["agents"]:
        ralph_cfg = agent.get("ralph_loop", {})
        if ralph_cfg.get("enabled", False):
            workspace_ports[agent["name"]] = FileWorkspace(
                agent_name=agent["name"],
                worktree=agent["worktree"],
                storage=ralph_cfg.get("storage", "external"),
            )

    return {
        "message_port": message_port,
        "persistence_port": persistence_port,
        "executor_port": ClaudeCodeExecutor(config["agents"]),
        "workspace_ports": workspace_ports,  # 에이전트별 WorkspacePort
        # interface_port는 진입점(main.py)에서 선택
    }
```

### 4.6 main.py — 앱 진입점

`src/fulcrum/main.py`:

```python
"""Fulcrum ACP — Agent Control Plane from your palm."""
import asyncio
from fulcrum.adapters.factory import create_adapters
from fulcrum.use_cases.dispatch import DispatchCommand
from fulcrum.use_cases.orchestrate import OrchestrateAgent
from fulcrum.use_cases.observe import ObserveAgents
from fulcrum.use_cases.recover import RecoverAgent


async def main():
    config = load_config("fulcrum.yaml")
    adapters = create_adapters(config)

    # Use Case 조립 (Port 주입)
    dispatch = DispatchCommand(adapters["message_port"], adapters["persistence_port"])
    orchestrate = OrchestrateAgent(
        adapters["message_port"], adapters["executor_port"], adapters["persistence_port"]
    )
    observe = ObserveAgents(adapters["persistence_port"])
    recover = {
        name: RecoverAgent(ws_port)
        for name, ws_port in adapters["workspace_ports"].items()
    }

    # Interface 선택 (config에 따라)
    if config["telegram"]["enabled"]:
        from fulcrum.adapters.interface.telegram_interface import TelegramInterface
        interface = TelegramInterface(config["telegram"], dispatch)
    else:
        from fulcrum.adapters.interface.websocket_interface import WebSocketInterface
        interface = WebSocketInterface(config["gateway"], dispatch)

    # 에이전트 구독 시작 + Interface 실행
    for agent_config in config["agents"]:
        await adapters["message_port"].subscribe(
            f"agent:{agent_config['name']}", orchestrate.handle_command
        )

    async with asyncio.TaskGroup() as tg:
        tg.create_task(interface.start())
        tg.create_task(observe.run_loop())


def cli_entry():
    """[project.scripts] 엔트리포인트 (sync wrapper)."""
    asyncio.run(main())

if __name__ == "__main__":
    cli_entry()
```

### 4.6.1 \_\_init\_\_.py — 패키지 초기화

`src/fulcrum/__init__.py`:

```python
"""Fulcrum ACP — Agent Control Plane from your palm."""
__version__ = "0.1.0"
```

### 4.6.2 \_\_main\_\_.py — 모듈 실행 지원

`src/fulcrum/__main__.py`:

```python
"""python -m fulcrum 으로 실행 가능하게 해주는 진입점."""
from fulcrum.main import cli_entry

cli_entry()
```

실행 방법 3가지가 모두 동작:

- `flc` — pip install 후 CLI 명령어 (pyproject.toml [project.scripts])
- `python -m fulcrum` — 모듈 실행 (\_\_main\_\_.py)
- `uv run python src/fulcrum/main.py` — 직접 실행

### 4.6.3 pyproject.toml — 주요 설정

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "fulcrum-acp"
version = "0.1.0"
description = "Agent Control Plane from your palm"
readme = "README.md"
requires-python = ">=3.14"
license = "Apache-2.0"
authors = [{ name = "가울림" }]
dependencies = [
    "fastapi",
    "uvicorn",
    "aiosqlite",
    "python-telegram-bot",
    "pyyaml",
]

[project.optional-dependencies]
redis = ["redis"]
dev = [
    "pytest",
    "pytest-asyncio",
    "ruff",
    "bandit",
    "pip-audit",
    "pre-commit",
]

[project.scripts]
flc = "fulcrum.main:cli_entry"

[tool.hatch.build.targets.wheel]
packages = ["src/fulcrum"]

[tool.ruff]
line-length = 100
target-version = "py314"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "SIM"]

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
```

### 4.6.4 .editorconfig

```ini
# EditorConfig — 에디터 무관 포맷 통일
root = true

[*]
charset = utf-8
end_of_line = lf
insert_final_newline = true
trim_trailing_whitespace = true
indent_style = space
indent_size = 4

[*.{yaml,yml,toml,json}]
indent_size = 2

[*.md]
trim_trailing_whitespace = false

[Makefile]
indent_style = tab
```

### 4.6.5 CHANGELOG.md

```markdown
# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Initial project scaffolding
- Clean architecture 4-layer structure (Domain, Use Cases, Ports, Adapters)
- SQLite MessagePort and PersistencePort adapters
- Security gate CI (gitleaks, bandit, pip-audit)
```

### 4.7 AGENTS.md + CLAUDE.md — AI 도구 지침

**AGENTS.md** (프로젝트 루트 — 모든 AI 도구가 읽는 공용 문서):

```markdown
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
- `uv run pytest` — Run all tests
- `uv run ruff check .` — Lint
- `uv run ruff format .` — Format
- `uv run bandit -r src/fulcrum/ -ll` — Security scan
```

**CLAUDE.md** (프로젝트 루트 — Claude Code 전용):

```markdown
# CLAUDE.md

Read AGENTS.md and follow all instructions.
Read all rule documents in .ai/rules/ and .ai/coding/.
```

**.claude/settings.json** (Claude Code 권한 설정):

```json
{
  "permissions": {
    "allow": [
      "Read",
      "Write",
      "Bash(uv run *)",
      "Bash(git *)",
      "Bash(ruff *)",
      "Bash(pytest *)",
      "Bash(bandit *)",
      "Bash(pre-commit *)",
      "Bash(docker *)"
    ],
    "deny": [
      "Bash(rm -rf /)*",
      "Bash(curl * | bash)*"
    ]
  }
}
```

**README.md 면책 문구** (README 하단에 포함):

```markdown
## Disclaimer

This project is not affiliated with [Fulcrum](https://www.fulcrumapp.com/) (mobile data collection platform).
```

### 4.8 AI 규칙 (.ai/rules/)

`.ai/` 디렉토리는 Claude Code뿐만 아니라 Cursor, Copilot, Codex 등 어떤 AI 도구에서도 참조 가능한 범용 구조입니다.

#### .ai/rules/architecture.md

```markdown
# Architecture Boundary Rules

## Import Rules (must fix if violated)

domain/ files — allowed imports:
- Standard library only (dataclasses, enum, typing, uuid, json, datetime)
- Other modules within domain/

domain/ files — forbidden imports:
- Any module from ports/, use_cases/, adapters/
- External libraries (aiosqlite, redis, fastapi, etc.)

use_cases/ files — allowed imports:
- domain/ modules
- ports/ modules (ABC interfaces)

use_cases/ files — forbidden imports:
- Any module from adapters/
- Direct external library imports

ports/ files — allowed imports:
- Standard library (abc, typing)
- domain/ modules

adapters/ files — allowed imports:
- Everything (including external libraries)

## Creating New Files
- Always place in the correct layer directory
- SQL, HTTP, filesystem, and other technology-specific code goes in adapters/ only
- Business rules (state transitions, validation, etc.) go in domain/ only
```

#### .ai/rules/security.md

```markdown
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
```

#### .ai/rules/git.md

```markdown
# Git Rules

## Branches
- GitHub Flow: feat/* | fix/* | chore/* → PR → main
- Never push directly to main

## Commit Messages (Conventional Commits)
- feat: new feature
- fix: bug fix
- chore: config, docs, CI, refactoring
- test: add/modify tests
- docs: documentation only

## Pull Requests
- Squash Merge to main
- Security gate must pass
- Delete branch after merge
```

### 4.9 Python 코딩 규칙 (.ai/coding/python.md)

```markdown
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
```

### 4.10 ADR 운영 방침

PRD는 v1.0으로 동결합니다. 구현 중 설계 변경이 필요하면 `docs/adr/`에 Architecture Decision Record를 추가합니다.

#### docs/adr/000-template.md

```markdown
# ADR-NNN: [제목]

## 상태
제안 | 승인 | 폐기

## 날짜
YYYY-MM-DD

## 맥락
왜 이 결정이 필요한가?

## 결정
무엇을 결정했는가?

## PRD와의 차이
PRD의 어느 섹션이 어떻게 달라지는가?

## 결과
이 결정으로 인해 예상되는 영향은?
```

**Claude Code 세션 시작 시 프롬프트**:

```text
docs/fulcrum-prd.md를 읽고, docs/adr/ 폴더도 확인해서 변경사항을 반영한 뒤
Sprint N을 이어서 진행해줘.
```

---

## 5. 구현 순서 (스프린트별)

### Sprint 1: 기반 + 보안 기초 + AI 지침

1. GitHub Public 리포 생성 (`fulcrum-acp`) + Apache 2.0 LICENSE
2. `.gitignore`, `.env.example`, `SECURITY.md`, `README.md` (면책 문구 포함) 배치
3. `.editorconfig`, `CHANGELOG.md` 배치
4. `.pre-commit-config.yaml` + `pre-commit install`
5. `.github/workflows/security.yaml` (보안 게이트 CI)
6. main 브랜치 보호 규칙 설정 (PR 필수, CI 통과 필수, Squash Merge)
7. `feat/sprint-1-domain` 브랜치 생성 → 이후 모든 작업은 `feat/*` → PR → `main`
8. `AGENTS.md` + `CLAUDE.md` 생성
9. `.ai/rules/architecture.md`, `.ai/rules/security.md`, `.ai/rules/git.md` 생성
10. `.ai/coding/python.md` 생성
11. `.claude/settings.json` (권한 설정)
12. `docs/adr/000-template.md` (ADR 템플릿)
13. `pyproject.toml` 설정 (hatchling, Python 3.14+, [project.scripts] flc 등록, ruff, pytest)
14. `src/fulcrum/__init__.py` + `__main__.py` + `py.typed` 생성
15. `fulcrum.yaml` 파서 (환경변수 확장, pathlib 처리)
16. Domain 레이어: `src/fulcrum/domain/command.py`, `agent.py`, `events.py`
17. Ports 레이어: `src/fulcrum/ports/message_port.py`, `persistence_port.py`
18. Adapters: `src/fulcrum/adapters/messaging/sqlite_message.py`, `persistence/sqlite_persistence.py`
19. `src/fulcrum/adapters/factory.py`
20. **테스트**: `tests/domain/` (순수 도메인 로직) + `tests/adapters/` (어댑터 통합)
21. **보안 체크**: 첫 PR에서 gitleaks + bandit + config-check 통과 확인

### Sprint 2: Agent

1. `src/fulcrum/ports/executor_port.py` — 에이전트 실행 추상 인터페이스
2. `src/fulcrum/adapters/executor/claude_executor.py` — Claude Code subprocess 실행 + 결과 파싱
3. `src/fulcrum/adapters/executor/supervisor.py` — 프로세스 감시 + 자동 재시작
4. `src/fulcrum/use_cases/orchestrate.py` — 에이전트 조율 (실행 위임 + 결과 수집)
5. 수동 테스트: CLI에서 직접 명령 발행 → Agent 수신 → Claude Code 실행 확인
6. **테스트**: `tests/use_cases/` + `tests/adapters/executor/` — 크래시 시뮬레이션 + 자동 재시작

### Sprint 3: Interface + 라우팅

1. `src/fulcrum/ports/interface_port.py` — 사용자 입출력 추상 인터페이스
2. `src/fulcrum/use_cases/dispatch.py` — 명령 발행 + 결정론적 라우팅 (`#에이전트 명령` 파싱)
3. `src/fulcrum/adapters/interface/websocket_interface.py` — FastAPI WebSocket + HTTP API
4. HMAC-SHA256 인증 미들웨어 (adapters 레이어에서 처리)
5. **테스트**: `tests/e2e/test_command_flow.py` — WebSocket → MessagePort → Executor → 결과 반환

### Sprint 4: Telegram

1. `src/fulcrum/adapters/interface/telegram_interface.py` — InterfacePort 구현
2. `/status`, `/agents`, `/help` 명령어
3. 긴 결과 → 파일 첨부 처리
4. **주의**: Telegram 토큰은 `.env`에만. 커밋 전 gitleaks 확인
5. **E2E 테스트**: 실제 Telegram에서 전체 흐름 확인

### Sprint 5: 복원력

1. `src/fulcrum/ports/workspace_port.py` — Ralph Loop 메모리 추상 인터페이스
2. `src/fulcrum/adapters/workspace/file_workspace.py` — WorkspacePort → external/worktree 모드 구현
3. `src/fulcrum/use_cases/recover.py` — Ralph Loop 세션 리셋 + 체크포인트 복원
4. `src/fulcrum/use_cases/observe.py` — 헬스체크 + 하트비트 모니터링
5. `src/fulcrum/adapters/persistence/git_snapshot.py` — Git 기반 스냅샷 (5분 간격)
6. 크래시 시나리오 테스트:
   - Agent 프로세스 kill → Supervisor 재시작 → 명령 재수신
   - SQLite 파일 삭제 → 스냅샷 복원
   - Ralph Loop 체크포인트 복원 → 미완료 태스크 이어서 실행
   - 전체 시스템 재시작 → 미처리 명령 자동 처리
7. **테스트**: `tests/use_cases/test_recover.py` + `tests/adapters/workspace/`

### Sprint 6: Redis 확장

1. `src/fulcrum/adapters/messaging/redis_message.py` — MessagePort → Redis Streams 구현
2. Config에서 `adapter: redis`로 변경 후 동일 테스트 통과 확인
3. **테스트**: 동일 테스트를 SQLite/Redis 양쪽 어댑터로 실행

### Sprint 7: 배포 + 마무리

1. `Dockerfile` — Python + claude CLI + 의존성
2. `docker-compose.yaml` — 전체 스택 (redis 선택적)
3. `src/fulcrum/adapters/interface/cli_interface.py` — `flc status`, `flc send`, `flc restore`
4. `flc restore` — git clone + docker compose up + 헬스체크
5. `docs/architecture.md` — 아키텍처 문서
6. README.md
7. **최종 보안 감사**: 전체 리포 대상 gitleaks full scan + bandit 전체 스캔
8. `src/fulcrum/server.py` — 오케스트레이션 루프 연결 (Supervisor subscribe → Orchestrate → 결과 반환)

---

## 6. 테스트 전략

| 테스트 유형 | 대상 | 위치 | 방법 |
| ---------- | ---- | ---- | ---- |
| 도메인 단위 | Command 상태 전이, 엔티티 로직 | `tests/domain/` | 순수 Python, 외부 의존성 제로 |
| 유스케이스 단위 | Dispatch, Orchestrate, Recover | `tests/use_cases/` | Port를 mock으로 주입 |
| 어댑터 통합 | SQLiteMessage, RedisMessage, ClaudeExecutor | `tests/adapters/` | 실제 SQLite/Redis + subprocess mock |
| E2E | Telegram → Dispatch → MessagePort → Executor → 결과 반환 | `tests/e2e/` | 실제 Telegram Bot + 테스트 채널 |
| 복원력 | 크래시, 재시작, 복원 | `tests/e2e/` | subprocess kill + 상태 검증 |
| 어댑터 호환 | SQLite/Redis 동일 동작 | `tests/adapters/` | 동일 테스트를 양쪽 어댑터로 실행 |

---

## 7. 제약사항 / 주의사항

1. **Claude Code CLI 의존**: `claude` 명령이 PATH에 있어야 함. `--print` 모드 사용
2. **Telegram Bot 토큰**: BotFather에서 생성 필요. `.env`에 저장
3. **Git worktree**: 에이전트별 worktree가 사전 생성되어 있어야 함
4. **동시 실행 제한**: Mac Studio의 Claude Code 동시 세션 수는 계정 플랜에 따라 제한
5. **비용**: 각 에이전트가 독립 Claude Code 세션 → 토큰 비용 병렬 증가

---

## 8. 리포지토리 정책

### 공개 원칙

- **리포지토리**: GitHub Public (`fulcrum-acp`)
- **라이선스**: Apache 2.0
- **원칙**: 처음부터 공개. 보안 게이트를 통과한 코드만 main에 병합.

### 브랜치 전략 — GitHub Flow

```text
main (보호됨, 항상 배포 가능)
 ├── feat/sprint-1-domain
 ├── feat/sprint-2-agent
 ├── feat/sprint-3-interface
 ├── fix/security-hmac-leak
 └── chore/docker-compose
```

**워크플로우**:

1. `main`에서 브랜치 생성 (`feat/`, `fix/`, `chore/`)
2. 작업 후 PR 생성 → 보안 게이트 자동 실행
3. 게이트 통과 시 **Squash Merge**로 main에 병합
4. 병합된 브랜치 즉시 삭제

**브랜치 접두사 규칙**:

- `feat/` — 새 기능, 스프린트 작업
- `fix/` — 버그 수정, 보안 패치
- `chore/` — 설정, 문서, CI, 리팩토링

**왜 GitHub Flow인가**:

- 1인 개발에서 `develop` 브랜치는 main과 동일한 브랜치를 하나 더 관리하는 오버헤드만 추가
- 기여자가 늘어나 통합 테스트가 필요해지면 그때 `develop` 도입 가능
- Squash Merge로 Claude Code의 다수 커밋을 PR 단위 하나의 깔끔한 커밋으로 유지

**main 브랜치 보호 규칙**:

- PR 필수 (직접 push 금지)
- 보안 스캔 통과 필수 (GitHub Actions)
- 시크릿 탐지 통과 필수

**병합 조건 (전부 충족해야 병합)**:

1. `gitleaks` 시크릿 스캔 — PASS
2. `bandit` Python 보안 정적 분석 — HIGH/CRITICAL 이슈 0건
3. `pip-audit` 의존성 취약점 — CRITICAL 0건
4. `.env`, 키, 토큰, 비밀번호 등 시크릿 흔적 — 0건
5. `fulcrum.yaml`에 실제 값 대신 `${ENV_VAR}` 참조만 존재

### 언어 정책

| 대상 | 언어 | 이유 |
| ---- | ---- | ---- |
| **README.md** | 영문 | 오픈소스 표준. 외부 첫인상 |
| **AGENTS.md** | 영문 | AI 도구 성능 최적화 + 기여자 접근성 |
| **.ai/rules/**, **.ai/coding/** | 영문 | AI 도구가 읽는 규칙. 영문이 해석 정확도 높음 |
| **코드 주석 / docstring** | 영문 | 코드와 자연스럽게 통합. 오픈소스 표준 |
| **커밋 메시지** | 영문 | Conventional Commits. git log 가독성 |
| **fulcrum-prd.md** | 한국어 | 핵심 작업 문서. 모국어로 빠른 판단 |
| **tech-evaluation.md** | 한국어 | 내부 참조 문서 |
| **docs/adr/** | 한국어 | 설계 판단은 모국어로 |

- 한국어 문서의 영문 번역본은 외부 기여자가 실제로 나타났을 때 추가
- 이중 문서 유지는 1인 개발에서 지속 불가능하므로 단일 언어 원칙

---

## 9. 보안 설계

### 9.1 시크릿 관리 — 절대 규칙

**리포에 절대 들어가면 안 되는 것**:

| 항목 | 보관 위치 | 리포에 들어가는 형태 |
| ---- | -------- | ----------------- |
| API 토큰 (Telegram, 기타) | `.env` (gitignored) | `.env.example`에 키 이름만 |
| HMAC 시크릿 | `.env` | `fulcrum.yaml`에 `${FULCRUM_HMAC_SECRET}` |
| SSH 키 | `~/.ssh/` | 절대 불가 |
| 호스트명/IP | `.env` | `fulcrum.yaml`에 `${FULCRUM_HOST}` |
| Tailscale 도메인 | `.env` | 절대 불가 |
| DB 파일 (state.db) | `.fulcrum/` (gitignored) | 스키마만 `adapters/persistence/` 코드에 |

**`.env.example`** (리포에 포함, 실제 값 없음):

```bash
# === Fulcrum 환경변수 ===
# 이 파일을 .env로 복사한 뒤 실제 값을 입력하세요.
# .env 파일은 절대 커밋하지 마세요.

FULCRUM_HMAC_SECRET=your-secret-here
FULCRUM_TELEGRAM_TOKEN=your-telegram-bot-token
FULCRUM_HOME=~/.fulcrum
FULCRUM_HOST=0.0.0.0
FULCRUM_PORT=8443
```

### 9.2 .gitignore

```gitignore
# === 시크릿 ===
.env
.env.*
!.env.example

# === 런타임 데이터 ===
.fulcrum/
*.db
*.db-wal
*.db-shm
logs/*.jsonl

# === Python ===
__pycache__/
*.pyc
.venv/
dist/
*.egg-info/

# === OS ===
.DS_Store
Thumbs.db

# === IDE ===
.idea/
.vscode/
*.swp
```

### 9.3 사전 커밋 보안 게이트

**`.pre-commit-config.yaml`**:

```yaml
repos:
  - repo: https://github.com/gitleaks/gitleaks
    rev: v8.18.0
    hooks:
      - id: gitleaks            # 시크릿 탐지

  - repo: https://github.com/PyCQA/bandit
    rev: 1.7.7
    hooks:
      - id: bandit              # Python 보안 정적 분석
        args: ["-c", "bandit.yaml"]

  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.5.0
    hooks:
      - id: detect-private-key  # 개인키 탐지
      - id: check-added-large-files  # 대용량 파일 방지
        args: ['--maxkb=500']
```

### 9.4 GitHub Actions CI — 보안 파이프라인

**`.github/workflows/security.yaml`**:

```yaml
name: Security Gate
on:
  pull_request:
    branches: [main]

jobs:
  secrets-scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: gitleaks/gitleaks-action@v2

  code-security:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.14"
      - run: pip install bandit pip-audit
      - run: bandit -r src/fulcrum/ -ll  # LOW 이상 보고
      - run: pip-audit                                           # 의존성 취약점

  config-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: 하드코딩된 시크릿 패턴 검사
        run: |
          # fulcrum.yaml에 실제 값이 있는지 검사
          if grep -rn "password\|token\|secret\|key" fulcrum.yaml | grep -v '\${' | grep -v '#'; then
            echo "ERROR: fulcrum.yaml에 하드코딩된 시크릿 발견"
            exit 1
          fi
          # .env 파일이 PR에 포함되었는지 검사
          if git diff origin/main...HEAD --name-only | grep -E '^\.env$|\.env\.'; then
            echo "ERROR: .env 파일이 PR에 포함됨"
            exit 1
          fi
```

### 9.5 SECURITY.md (리포 루트)

```markdown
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
```

### 9.6 리포 디렉토리에 추가되는 파일

```text
fulcrum-acp/
├── .env.example                    # 시크릿 템플릿 (실제 값 없음)
├── .gitignore                      # 시크릿 + 런타임 데이터 제외
├── .editorconfig                   # 에디터 무관 포맷 통일
├── .pre-commit-config.yaml         # 사전 커밋 보안 훅
├── .github/
│   └── workflows/
│       ├── security.yaml           # 보안 게이트 CI
│       └── test.yaml               # 테스트 CI
├── AGENTS.md                       # AI 에이전트 공용 지침
├── CLAUDE.md                       # Claude Code 전용 (AGENTS.md 참조)
├── .ai/
│   ├── rules/
│   │   ├── architecture.md
│   │   ├── security.md
│   │   └── git.md
│   └── coding/
│       └── python.md
├── .claude/
│   └── settings.json               # Claude Code 권한 설정
├── SECURITY.md                     # 보안 정책
├── LICENSE                         # Apache 2.0
├── README.md                       # 면책 문구 포함
├── CHANGELOG.md                    # 버전별 변경 이력
├── bandit.yaml                     # bandit 설정
├── pyproject.toml                  # [project.scripts] flc 등록
│
├── src/fulcrum/                    # 소스 코드 (src 레이아웃)
│   ├── __init__.py
│   ├── __main__.py
│   ├── py.typed
│   ├── domain/
│   ├── use_cases/
│   ├── ports/                      # workspace_port.py 포함
│   └── adapters/                   # workspace/ 포함
├── tests/
├── docs/
│   └── adr/                        # 설계 변경 기록
└── logs/
```

---

## 10. 미래 확장 경로

이 PoC 이후 확장할 수 있는 방향 (tech-evaluation.md Phase 2-4 참조):

- **멀티 PC**: RedisAdapter + Tailscale → 2대 이상 PC에서 에이전트 분산
- **GNAP 어댑터**: Git 리포 기반 브로커로 인프라 제로 크로스 머신
- **웹 대시보드**: React SPA + WebSocket으로 시각적 관제
- **GitAgent 표준**: 에이전트 정의를 GitAgent 형식으로 이식성 확보
- **AST Symbol Lock**: Wit 패턴으로 함수 단위 병렬 작업
- **A2A 프로토콜**: 크로스 벤더 에이전트 핸드오프
