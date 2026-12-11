# 04_deadline_moved_earlier

확인하려는 장면: 마감이 앞당겨지면 일정을 다시 잡는다

- 판단: **act** / `NEW_MATCH_PREPARED`
  - 이유: 관심 분야와 맞고 아직 신청 전이라 지원 초안과 일정을 준비했습니다. 접수는 승인 대기입니다.
  - 근거: 원문 https://example.net/notice/9021
  - 근거: 이벤트의 마감(2026-12-30T18:00:00+09:00)과 원문을 대조해 원문 기준으로 확정
  - 근거: 관심 키워드 2개 일치
  - 근거: 마감 12-30 18:00
  - 근거: 제출물 2항목
  - 만든 파일: draft_contest-daily-automation.md, deadline_contest-daily-automation.ics
  - 승인 대기: 접수는 사람의 승인 전에는 나가지 않음
  - 도구 호출: 6회
- 판단: **act** / `DEADLINE_MOVED_EARLIER`
  - 이유: 마감이 앞당겨졌습니다. 준비 일정을 당겨야 합니다.
  - 근거: 원문 https://example.net/notice/9021
  - 근거: 마감 12-30 18:00 → 12-18 18:00
  - 만든 파일: change_contest-daily-automation.md
  - 도구 호출: 3회
