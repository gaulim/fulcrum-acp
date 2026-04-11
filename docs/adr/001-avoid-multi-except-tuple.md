# ADR-001: multi-except 튜플 구문 사용 금지

## 상태

승인

## 날짜

2026-04-12

## 맥락

Sprint 3 구현 중 `except (json.JSONDecodeError, AttributeError):` 구문을 사용했으나,
`ruff format` (target-version = "py314") 이 괄호를 자동 제거하여
`except json.JSONDecodeError, AttributeError:` 로 변환하는 현상을 발견했다.

이 구문은 Python 2의 comma-syntax로, Python 3에서는 `SyntaxError`이다.
`ruff check`도 이 문제를 감지하지 못해 CI에서 잡히지 않고 런타임에 실패할 수 있다.

## 결정

이 프로젝트에서 `except (ExcA, ExcB):` 튜플 구문을 사용하지 않는다.

대안:

1. `except Exception:` -- 넓은 catch가 허용되는 경우
2. 개별 `except` 블록으로 분리
3. 공통 베이스 클래스가 있으면 그것을 사용

## PRD와의 차이

PRD 섹션 4.9 (Python 코딩 규칙) 에 명시되지 않은 추가 제약이다.
향후 ruff 업데이트로 버그가 수정되면 이 ADR을 폐기할 수 있다.

## 결과

- 모든 기여자가 multi-except 튜플 대신 위 대안을 사용해야 한다
- 기존 코드에서 해당 패턴이 발견되면 리팩토링 대상이다
- ruff 버전 업데이트 시 이 이슈의 해결 여부를 확인한다
