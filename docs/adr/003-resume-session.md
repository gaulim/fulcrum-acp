# ADR-003: Claude Code 세션 이어가기 (--resume)

## 상태

승인

## 날짜

2026-04-14

## 맥락

Telegram에서 연속 대화 시 이전 맥락을 인지하지 못함.
현재 claude_executor.py가 매 명령마다 새 subprocess를 생성하기 때문.

## 결정

Claude Code CLI의 --resume 플래그로 에이전트별 세션을 유지한다.

수정 대상:

1. ports/executor_port.py -- reset_session() 추상 메서드 추가
2. adapters/executor/claude_executor.py -- session_id 관리 + --resume + fallback
3. agent_status 테이블에 session_id 컬럼 추가 (프로세스 재시작 대비)
4. use_cases/recover.py -- Ralph Loop 리셋 시 executor.reset_session() 호출

핵심 규칙:

- resume 실패 시 새 세션으로 fallback
- Ralph Loop 리셋 시 session_id 삭제 (의도적 망각)
- session_id는 PersistencePort(agent_status 테이블)에 영속화

## PRD와의 차이

PRD 4.5 claude_executor.py에 --resume 로직 추가.
PRD 4.3 ExecutorPort에 reset_session() 추가.

## 결과

- Telegram에서 연속 대화 시 이전 컨텍스트 유지
- Ralph Loop 리셋 시점에서 의도적 망각 정상 동작
- Fulcrum 재시작 후에도 session_id 복원 가능
