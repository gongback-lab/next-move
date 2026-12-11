# 핵심 실행 기록 5건

| 기록 | 장면 | 마지막 판단 | 코드 |
| --- | --- | --- | --- |
| [01_new_match](01_new_match/README.md) | 새 공고가 맞으면 초안과 일정을 준비하고, 접수는 승인 대기로 둔다 | act | `NEW_MATCH_PREPARED` |
| [02_duplicate_cross_source](02_duplicate_cross_source/README.md) | 같은 공고가 다른 사이트에서 또 들어오면 조용히 넘긴다 | silent | `DUPLICATE_CROSS_SOURCE` |
| [03_ineligible_student_only](03_ineligible_student_only/README.md) | 자격이 맞지 않으면 추천하지 않는다 | decline | `INELIGIBLE_STUDENT` |
| [04_deadline_moved_earlier](04_deadline_moved_earlier/README.md) | 마감이 앞당겨지면 일정을 다시 잡는다 | act | `DEADLINE_MOVED_EARLIER` |
| [06_approval_rejected](06_approval_rejected/README.md) | 승인하지 않은 건은 보내지 않고, 다시 묻지 않는다 | silent | `APPROVAL_REJECTED` |
