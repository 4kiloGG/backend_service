# 20: Admin broadcasts deliver push

**Priority:** 2

**Blocked by:** 02

**Status:** ready-for-agent

**What to build:** Pushes sent through `POST /admin/broadcast/send` and `/quick-send` are delivered, not silently dropped.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [ ] Broadcast routes no longer run synchronous delivery inside the event loop (the `asyncio.run` inside a running loop error is gone)
- [ ] Route test with a stubbed push sender: the push is attempted for each recipient
- [ ] Checked on the local stack: no `broadcast delivery failed` warnings
