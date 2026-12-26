# 26: Family reads need sign-in

**Priority:** 1

**Blocked by:** 02

**Status:** resolved

**What to build:** The family list, a family's detail and its member list answer 401 without a token. Today anyone can read every family and its members' names without signing in.

Found by the API check of 2026-12-20. The user confirmed on 2026-12-20 that public access is not intended.

- [x] `GET /families/`, `GET /families/{id}` and `GET /families/{id}/members` answer 401 without a token
- [x] Signed-in active users still read them (the mobile app always sends its token)
- [x] Route tests for both

## Answer

The three family reads depend on `get_current_user`, so they answer 401 without a token and 403 `account_not_active` for inactive accounts (ticket 03). Any signed-in active user can still read them.

Tests: `tests/families/test_family_reads_need_sign_in.py` (7). Checked on the local stack: anonymous 401, signed-in student 200.
