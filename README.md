# 다음수 (Next Move)

공고가 하나 들어왔을 때, **지금 할 일이 생기는지** 판단하고, 생기면 바로 쓸 수 있는 초안과 일정을 만들어 두는 개인 비서입니다.
할 일이 없으면 아무 말도 하지 않고, 바깥으로 나가는 접수는 사람의 승인 전에는 하지 않습니다.

- 주최: LangChain KR / 주관: AIFactory — 2026 LangChain Personal Agent Hackathon 출품작
- 엔진: LangChain **Deep Agents** (`src/nextmove/deep_engine.py`), 재현용 결정 경로는 같은 도구를 쓰는 오프라인 엔진(`src/nextmove/engine.py`)
- 실행 기록: [`runs/`](runs/README.md) — 5개 장면, 각각 입력·도구 호출·판단·산출물

## 왜 이 비서인가

공고는 많이 오는데, 사람이 매번 하는 일은 같습니다.

1. 이게 나한테 맞는 공고인가 (나이·재학·지역·관심)
2. 이미 본 공고인가, 다른 사이트에서 또 온 것인가
3. 지금 할 일인가, 마감이 다가오면 하면 되는 일인가
4. 하기로 했으면 무엇을 준비해야 하나

3번에서 대부분의 알림이 실패합니다. 새 공고가 아니고, 내 자격이 아니고, 이미 한 일인데도 알림이 옵니다.
다음수는 그 네 가지를 확인한 뒤에만 말을 겁니다. 말을 걸 때는 "○○ 공고가 올라왔어요"가 아니라
**지원 초안과 캘린더 파일을 이미 만들어 둔 상태**로 겁니다.

## 심사 기준 대응

| 심사 항목 | 이 저장소의 어디 |
| --- | --- |
| 실제 유용성 (30) | `drafts.py` — 초안·캘린더·변경 알림을 파일로 남김. `runs/01_new_match/outbox/` |
| 판단 정확성 (25) | `policy.py` — 중복(같은 출처·다른 출처)·이미 신청·마감·자격·회피·관심·여력의 8단계 관문. `tests/test_policy.py` 14개 |
| 작업 완수 (20) | `tools.py` 읽기 도구 5개 + 쓰기 3개, `deep_engine.py` Deep Agents 그래프, `runs/` 재현 기록 |
| 개인화 (15) | `data/profile.yaml` 한 값만 바꿔도 판단이 달라짐 — `scripts/personalization_demo.py` |
| 통제·추적 (10) | `tracing.py` JSONL 추적, `request_approval` 승인 대기, 거절 기록 후 재질문 없음 |

## 실행

```bash
pip install -e ".[dev]"          # 또는: pip install pyyaml pytest
PYTHONPATH=src python -m nextmove.cli replay --all      # 8개 장면 재생
PYTHONPATH=src python -m pytest -q                     # 17 tests
PYTHONPATH=src python scripts/reference_run.py          # runs/ 재생성
PYTHONPATH=src python scripts/personalization_demo.py   # 개인화 비교
```

Deep Agents 경로(모델 자격 증명 필요):

```bash
export NEXTMOVE_MODEL=anthropic:claude-sonnet-4-5   # 또는 openai:gpt-4.1 등
export ANTHROPIC_API_KEY=...
PYTHONPATH=src python -m nextmove.cli deep scenarios/01_new_match.json
```

모델 자격 증명이 없으면 이 경로는 `DeepEngineUnavailable`로 멈춥니다. 조용히 흉내 내지 않습니다.
재현 심사용 기본 경로는 같은 도구·같은 관문을 쓰는 오프라인 엔진이고, 위 `runs/`가 그 결과입니다.

## 구조

```
src/nextmove/
  models.py       공고·사람·이벤트·판단 객체
  tools.py        읽기 도구(read_source, read_ledger, read_profile, find_same_event) + 쓰기(write_artifact, request_approval)
  policy.py       8단계 관문과 판단 코드
  drafts.py       지원 초안·캘린더(.ics)·변경 알림 생성
  store.py        SQLite 장부: 본 것 / 신청한 것 / 판단 / 승인 대기
  tracing.py      실행 추적 JSONL
  engine.py       오프라인 엔진 (재현용)
  deep_engine.py  Deep Agents 그래프 + 규칙 검증(모델이 제안, 관문이 확인)
data/             사람 프로필, 원문 픽스처
demo/             데모 서버·화면·카드·영상 스크립트
scenarios/        장면 8개 (입력 이벤트)
runs/             핵심 실행 기록 5건 (커밋됨)
tests/            17개 테스트 (관문 14 · Deep Agents 배선 3)
```

## 데이터에 대하여

`data/sources/`의 공고는 **예시 데이터**입니다. 실제 응모를 권유하려는 목적이 아니고, 마감·기관명은 재현을 위해 만든 값입니다.
인물(정민서)도 예시입니다. 실제 사용자 정보는 저장소에 넣지 않았습니다.

## 알려진 한계

- 실시간 수집기(공고 사이트 크롤러, 메일함 연동)는 아직 없습니다. 지금은 이벤트 큐와 원문 픽스처로 동작하고, 같은 자리에 수집기를 붙이면 됩니다.
- 접수 자체는 승인 후에도 사람이 사이트에서 해야 합니다. 자동 접수는 사이트 약관과 본인 인증 문제로 넣지 않았습니다.
- 관심사 일치는 키워드 부분 문자열 기준입니다. 오탐이 보이면 `policy._interest_hits`에 가중치를 두는 것이 다음 작업입니다.
