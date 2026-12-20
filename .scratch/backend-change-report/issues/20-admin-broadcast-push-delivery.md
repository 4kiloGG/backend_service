# 20: Admin broadcasts deliver push

**Priority:** 2

**Blocked by:** 02

**Status:** resolved

**What to build:** Pushes sent through `POST /admin/broadcast/send` and `/quick-send` are delivered, not silently dropped.

Found by the API check of 2026-12-20 (every Swagger endpoint against the local stack).

- [x] Broadcast routes no longer run synchronous delivery inside the event loop (the `asyncio.run` inside a running loop error is gone)
- [x] Route test with a stubbed push sender: the push is attempted for each recipient
- [x] Checked on the local stack: no `broadcast delivery failed` warnings

## Answer

The five broadcast routes were `async def` but awaited nothing, so their synchronous delivery code ran inside the event loop, where both the push channel and the in-app channel call `asyncio.run` and fail. The failure was only logged, so broadcasts answered 200 while dropping **both** the push and the in-app notification (the in-app loss wasn't visible in the API check). The routes are now plain `def`, so FastAPI runs them in a worker thread. This also stops their synchronous database calls from blocking the event loop.

`tests/fakes/supabase.py` gained `not_` (negates the next filter). Tests: `tests/notifications/test_admin_broadcast_delivery.py` (send and quick-send, push and in-app senders stubbed). Checked on the local stack: broadcast to the demo student 200, the in-app notification stored, no delivery warnings in the log.

Other `async def` routes that reach notification code (`/notifications/*`, `/push/test`) await their async service, so they don't have this problem.
