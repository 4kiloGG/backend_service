"""Create the four demo accounts on a LOCAL Supabase stack. Refuses any non-local URL."""
import os, sys
from supabase import create_client
url = os.environ["SUPABASE_URL"]; key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
if "127.0.0.1" not in url and "localhost" not in url:
    sys.exit("refusing: seed only runs against a local stack")
sb = create_client(url, key)
PASSWORD = "DevAdmin#2026"
for role, tag in [("admin","admin"),("course_manager","manager"),("qr-moderator","moderator"),("student","student")]:
    email = f"developmenttest33+{tag}@gmail.com"
    existing = [u for u in sb.auth.admin.list_users() if u.email == email]
    uid = existing[0].id if existing else sb.auth.admin.create_user({"email": email, "password": PASSWORD, "email_confirm": True}).user.id
    sb.table("students").upsert({"user_id": uid, "email": email, "role": role, "account_verified": "active",
        "first_name": tag.title(), "last_name": "Demo", "phone": "+251900000000", "academic_year": "3", "batch_year": 2017, "department": "Demo"},
        on_conflict="user_id").execute()
    print("seeded", role, email)
