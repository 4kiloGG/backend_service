-- Storage buckets the API uploads to. Until now they were created by hand in the dashboard,
-- so a fresh database had none and every upload failed. Names match the MEDIA_BUCKET and
-- PROFILE_BUCKET defaults in core/config.py. Safe to run more than once.

insert into storage.buckets (id, name, public)
values
    ('media', 'media', true),
    ('profile-images', 'profile-images', true)
on conflict (id) do nothing;
