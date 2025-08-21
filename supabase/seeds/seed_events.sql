-- Seed script for events table
-- Run AFTER events table migration is applied.
-- Provides a spread of past, current-week, and future events for testing pagination & filtering.

-- Cleanup previous seed rows (identified by title prefix)
DELETE FROM events WHERE title LIKE 'Seed Event %';

-- Insert sample events
INSERT INTO events (title, description, starts_at, ends_at, location)
VALUES
  ('Seed Event Past 3d', 'Past event should not appear in upcoming list', now() - interval '3 day', now() - interval '3 day' + interval '2 hour', 'Auditorium'),
  ('Seed Event Past 1h', 'Recently past event (edge case)', now() - interval '1 hour', now() + interval '30 minute', 'Library'),
  ('Seed Event Today Morning', 'Morning session', date_trunc('day', now()) + interval '9 hour', date_trunc('day', now()) + interval '11 hour', 'Room 101'),
  ('Seed Event Today Afternoon', 'Afternoon session', date_trunc('day', now()) + interval '14 hour', date_trunc('day', now()) + interval '16 hour', 'Room 202'),
  ('Seed Event +1d', 'Tomorrow event', now() + interval '1 day', now() + interval '1 day' + interval '1 hour', 'Hall A'),
  ('Seed Event +2d', 'Two days out', now() + interval '2 day', now() + interval '2 day' + interval '90 minute', 'Hall B'),
  ('Seed Event +5d', 'Five days out', now() + interval '5 day', now() + interval '5 day' + interval '2 hour', 'Gym'),
  ('Seed Event +10d', 'Ten days out', now() + interval '10 day', now() + interval '10 day' + interval '2 hour', 'Cafeteria'),
  ('Seed Event +20d', 'Twenty days out', now() + interval '20 day', now() + interval '20 day' + interval '3 hour', 'Auditorium'),
  ('Seed Event +35d', 'Outside default 30d window (should require extended days param)', now() + interval '35 day', now() + interval '35 day' + interval '2 hour', 'Auditorium');

-- Verify
-- SELECT id, title, starts_at FROM events WHERE title LIKE 'Seed Event %' ORDER BY starts_at;
