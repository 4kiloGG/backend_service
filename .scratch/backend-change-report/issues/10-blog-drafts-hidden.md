# 10: Blog drafts hidden by slug

**Priority:** 1 (security)

**Blocked by:** 02

**Status:** resolved

**What to build:** Opening a blog post by slug returns only published posts to readers; admins can still preview drafts by slug.

Spec: `../spec.md`.

- [x] By slug: published, not deleted posts for everyone; drafts only for admins; 404 otherwise
- [x] No `superadmin` check remains in the blog routes
- [x] Lookup by id stays admin-only
- [x] Route tests (seam 2, see Answer) for reader/draft, admin/draft, reader/published and deleted posts

## Answer

`GET /blog/posts/{slug}` filters on `status = published` unless the caller is an admin; deleted posts stay 404 for everyone. `superadmin` checks were already removed in ticket 03.

Found a second bug on the way: the blog router's optional-user helper called `get_current_user(request)` directly, so the token argument was never filled and it always returned "no user". Admins could not list drafts with `include_drafts=true` either. Replaced it with `get_optional_user` in `security/authz.py` (no token, a bad token or an inactive account reads as anonymous), used by both the list and the slug route.

Tests: `tests/blog/test_blog_drafts_hidden.py`, 14 tests on seam 2 instead of seam 1, because the `login` fixture overrides `get_current_user` and an optional user can't go through that override. Checked on the local stack: a draft is 404 anonymously, 200 for the admin, and appears in the admin's list.
