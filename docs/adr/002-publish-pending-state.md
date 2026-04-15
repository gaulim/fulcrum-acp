# ADR-002: Publish commands in PENDING state

## 상태

승인

## 날짜

2026-04-12

## 맥락

dispatch.handle()이 command를 DISPATCHED 상태로 publish하고 있었으나,
subscribe()는 PENDING 상태를 폴링하도록 설계되어 있어 오케스트레이션 루프에서
command를 수신하지 못하는 불일치가 존재했다.

```text
기존 흐름:
  dispatch: save(PENDING) → transition(DISPATCHED) → publish(DISPATCHED)
  subscribe: poll(PENDING) → 영원히 매칭 안됨
```

## 결정

dispatch.handle()에서 publish 순서를 변경하여 PENDING 상태로 publish한다.
transition_to(DISPATCHED)는 publish 이후로 이동한다.

```text
변경 흐름:
  dispatch: save(PENDING) → publish(PENDING) → transition(DISPATCHED)
  subscribe: poll(PENDING) → transition(DISPATCHED) → callback(DISPATCHED)
  orchestrate: receive(DISPATCHED) → transition(RUNNING) → execute → DONE/FAILED
```

### 검토한 대안

- **A: subscribe를 DISPATCHED 폴링으로 변경** — orchestrate와 이중 전이 충돌 위험,
  Redis subscribe도 동시 수정 필요.
- **C: Orchestrate에서 전이를 전담** — subscribe 폴링 간격 내 중복 콜백 가능성,
  별도 locking 필요.

옵션 B(현 결정)는 subscribe/orchestrate 변경 없이 dispatch 한 줄만 수정하며,
원래 설계 의도(subscribe가 PENDING을 잡아 DISPATCHED로 전이)를 살린다.

## PRD와의 차이

PRD에 상태 전이 순서가 명시되어 있지 않아 차이 없음.
Sprint 7 항목 8번(오케스트레이션 루프 연결)이 이 결정을 전제로 추가됨.

## 결과

- dispatch.handle() 반환 시 command 상태는 여전히 DISPATCHED (외부 동작 변경 없음)
- subscribe가 PENDING command를 정상 수신하여 오케스트레이션 루프 동작
- 기존 테스트 175개 전부 통과 (publish 시 상태를 직접 검증하는 테스트 없음)
