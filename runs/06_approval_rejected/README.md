# 06_approval_rejected

확인하려는 장면: 승인하지 않은 건은 보내지 않고, 다시 묻지 않는다

- 판단: **act** / `NEW_MATCH_PREPARED`
  - 이유: 관심 분야와 맞고 아직 신청 전이라 지원 초안과 일정을 준비했습니다. 접수는 승인 대기입니다.
  - 근거: 원문 https://example.org/contest/ai-life-essay
  - 근거: 관심 키워드 1개 일치
  - 근거: 마감 01-10 18:00
  - 근거: 제출물 2항목
  - 만든 파일: draft_contest-ai-life-essay.md, deadline_contest-ai-life-essay.ics
  - 승인 대기: 접수는 사람의 승인 전에는 나가지 않음
  - 도구 호출: 6회
- 판단: **silent** / `APPROVAL_REJECTED`
  - 이유: 승인하지 않으셨으므로 보내지 않았고, 같은 건을 다시 묻지 않습니다.
  - 근거: 승인 ap-contest-ai-life-essay
  - 근거: 거절 기록 저장
  - 도구 호출: 0회
