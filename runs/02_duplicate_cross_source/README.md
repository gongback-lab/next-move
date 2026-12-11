# 02_duplicate_cross_source

확인하려는 장면: 같은 공고가 다른 사이트에서 또 들어오면 조용히 넘긴다

- 판단: **act** / `NEW_MATCH_PREPARED`
  - 이유: 관심 분야와 맞고 아직 신청 전이라 지원 초안과 일정을 준비했습니다. 접수는 승인 대기입니다.
  - 근거: 원문 https://example.org/contest/youth-ai-2027
  - 근거: 관심 키워드 1개 일치
  - 근거: 마감 12-24 18:00
  - 근거: 제출물 3항목
  - 만든 파일: draft_contest-youth-ai-2027.md, deadline_contest-youth-ai-2027.ics
  - 승인 대기: 접수는 사람의 승인 전에는 나가지 않음
  - 도구 호출: 6회
- 판단: **silent** / `DUPLICATE_CROSS_SOURCE`
  - 이유: 같은 공고가 이미 다른 출처(aifactory)로 들어와 있습니다.
  - 근거: 원문 https://example.net/notice/8812
  - 근거: 동일 지문: contest-youth-ai-2027
  - 도구 호출: 3회
