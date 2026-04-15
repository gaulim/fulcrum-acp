# Fulcrum — Agent Control Plane

[English](README.md) | 한국어

> 손 안의 에이전트 통제소

Fulcrum은 여러 Claude Code 인스턴스를 Telegram으로 지휘하고,
오프라인 복원력과 교체 가능한 메시지 브로커를 갖춘 에이전트 오케스트레이터입니다.

## 주요 기능

- **결정론적 오케스트레이션** — LLM 토큰 제로로 라우팅 및 상태 관리
- **Port/Adapter 아키텍처** — config 한 줄로 SQLite에서 Redis로 교체
- **Ralph Loop** — 주기적 세션 리셋 + 외부 메모리 복원
- **크래시 복구** — 에이전트 자동 재시작 + 미처리 명령 재수신
- **Telegram 인터페이스** — `#에이전트명 메시지`로 폰에서 에이전트 조종

## 빠른 시작

```bash
# 클론
git clone https://github.com/your-username/fulcrum-acp.git
cd fulcrum-acp

# 설치 (Python 3.14+ 및 uv 필요)
uv sync --all-extras

# 테스트 실행
make ci
```

## Docker

```bash
# SQLite 브로커 (기본값)
docker compose up -d

# Redis 브로커 사용 시
docker compose --profile redis up -d
```

## CLI (`flc`)

```bash
# 시스템 상태 확인
flc status

# 에이전트에 명령 전송
flc send coder "프로젝트 구조 분석해줘"

# Git 리포에서 복원 (clone + docker compose up + 헬스체크)
flc restore https://github.com/your-username/fulcrum-acp.git
```

## 설정

모든 설정은 `fulcrum.yaml`에 있습니다.
시크릿은 환경 변수 참조(`${FULCRUM_HMAC_SECRET}`)만 사용하며, 하드코딩하지 않습니다.

메시지 브로커는 한 줄로 교체할 수 있습니다:

```yaml
broker:
  adapter: "sqlite"   # 또는 "redis"
```

## 아키텍처

클린 아키텍처 4레이어:

```text
Adapters → Ports → Use Cases → Domain
```

의존성은 항상 안쪽을 향합니다. Domain은 외부 의존성이 없습니다.

자세한 내용은 [docs/architecture.md](docs/architecture.md),
전체 스펙은 [docs/fulcrum-prd.md](docs/fulcrum-prd.md)를 참고하세요.

## 기술 스택

- Python 3.14+ (asyncio)
- FastAPI + uvicorn
- SQLite (WAL mode) + aiosqlite
- python-telegram-bot
- Redis (선택, 멀티 PC 확장용)
- Docker + Docker Compose

## 라이선스

[Apache License 2.0](LICENSE)

## 면책 조항

이 프로젝트는 [Fulcrum](https://www.fulcrumapp.com/) (모바일 데이터 수집 플랫폼)과 관련이 없습니다.
