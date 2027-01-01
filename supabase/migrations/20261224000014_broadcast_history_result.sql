-- broadcast_history has no updated_at column, so its "touch updated_at" trigger made every
-- UPDATE fail: each broadcast stayed at status 'sending' with 0 sent. completed_at already
-- records when a broadcast finished, so the trigger goes.
drop trigger if exists update_broadcast_history_updated_at on public.broadcast_history;
