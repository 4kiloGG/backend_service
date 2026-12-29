# 13: Own quiz attempts

**Priority:** 3

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** Students list their own attempts at a quiz.

Spec: `../spec.md`.

- [ ] `GET /courses/quizzes/{quiz_id}/attempts/me`: the caller's attempts, newest first, with score, max score and submitted time
- [ ] The existing attempts list stays staff-only
- [ ] Route tests (seam 1): own attempts only, never another student's
