# 10: Blog drafts hidden by slug

**Priority:** 1 (security)

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** Opening a blog post by slug returns only published posts to readers; admins can still preview drafts by slug.

Spec: `../spec.md`.

- [ ] By slug: published, not deleted posts for everyone; drafts only for admins; 404 otherwise
- [ ] No `superadmin` check remains in the blog routes
- [ ] Lookup by id stays admin-only
- [ ] Route tests (seam 1) for reader/draft, admin/draft, reader/published and deleted posts
