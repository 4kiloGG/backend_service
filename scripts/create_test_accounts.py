"""Create the accounts for the people who test the app: one admin, one course manager, one QR moderator,
and students in two batches. Every account gets its own random password.

    export SUPABASE_URL=...  SUPABASE_SERVICE_ROLE_KEY=...
    python scripts/create_test_accounts.py --email team.mailbox@gmail.com

The accounts are team.mailbox+gg-admin@gmail.com, team.mailbox+gg-student1@gmail.com and so on. Gmail delivers
all of them to team.mailbox@gmail.com, so password reset codes arrive there. Use a mailbox the team owns.

The passwords are saved to ~/gibi-test-accounts.csv, readable only by you. Give each tester their own line,
privately. Running the script again keeps the passwords and puts roles, batches and status back;
--reset-passwords gives every account a new one.
"""
import argparse
import csv
import os
import secrets
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from supabase import create_client  # noqa: E402

from utils.ethiopian_calendar import ethiopian_year  # noqa: E402

LOCAL_HOSTS = {"127.0.0.1", "localhost"}
KEPT = "(unchanged)"


def plan_accounts(mailbox: str, students: int, today: date) -> list[dict]:
    """Staff first, then students split between this year's batch and the one before."""
    name, _, domain = mailbox.strip().lower().partition("@")
    if not name or "." not in domain or "+" in name:
        raise ValueError("--email must be a plain address such as team.mailbox@gmail.com")
    newest = ethiopian_year(today)
    people = [("admin", "admin", newest - 2), ("course_manager", "manager", newest - 2), ("qr-moderator", "moderator", newest - 2)]
    people += [("student", f"student{n}", newest - (n - 1) % 2) for n in range(1, students + 1)]
    return [
        {"role": role, "email": f"{name}+gg-{tag}@{domain}", "first_name": "Test", "last_name": tag.capitalize(), "batch_year": batch}
        for role, tag, batch in people
    ]


def find_users(sb, emails: set[str]) -> dict[str, str]:
    """Auth has no search by email, so read every page."""
    found, page = {}, 1
    while users := sb.auth.admin.list_users(page=page, per_page=200):
        found.update({u.email: u.id for u in users if u.email in emails})
        page += 1
    return found


def create_accounts(sb, accounts: list[dict], reset_passwords: bool = False) -> list[dict]:
    existing = find_users(sb, {a["email"] for a in accounts})
    for account in accounts:
        user_id = existing.get(account["email"])
        account["password"] = secrets.token_urlsafe(12)
        if user_id is None:
            user_id = sb.auth.admin.create_user(
                {"email": account["email"], "password": account["password"], "email_confirm": True}
            ).user.id
        elif reset_passwords:
            sb.auth.admin.update_user_by_id(user_id, {"password": account["password"]})
        else:
            account["password"] = KEPT
        # The database gives an active student with a batch their member ID.
        sb.table("students").upsert(
            {
                "user_id": user_id,
                "account_verified": "active",
                "phone": "+251900000000",
                "department": "Test",
                **{k: account[k] for k in ("email", "role", "first_name", "last_name", "batch_year")},
            },
            on_conflict="user_id",
        ).execute()
    return accounts


def save(accounts: list[dict], path: Path) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)  # the mode above is ignored when the file already exists
    with open(fd, "w", newline="") as f:
        writer = csv.DictWriter(f, ["role", "batch_year", "email", "password"], extrasaction="ignore")
        writer.writeheader()
        writer.writerows(accounts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--email", required=True, help="a mailbox the team owns that supports + addresses, such as Gmail")
    parser.add_argument("--students", type=int, default=6, help="how many student accounts (default 6)")
    parser.add_argument("--reset-passwords", action="store_true", help="give accounts that already exist a new password")
    parser.add_argument("--out", type=Path, default=Path.home() / "gibi-test-accounts.csv")
    args = parser.parse_args()

    out = args.out.expanduser().resolve()
    if out.is_relative_to(REPO):
        sys.exit("refusing: the password file must be outside the repository")
    try:
        accounts = plan_accounts(args.email, args.students, date.today())
    except ValueError as error:
        sys.exit(str(error))

    url = os.environ["SUPABASE_URL"]
    host = urlparse(url).hostname or ""
    if host not in LOCAL_HOSTS:
        print(f"This creates {len(accounts)} accounts, one of them an admin, on the hosted project {host}.")
        if input("Type the project name (the part before the first dot) to go on: ").strip() != host.split(".")[0]:
            sys.exit("stopped: nothing was created")

    create_accounts(create_client(url, os.environ["SUPABASE_SERVICE_ROLE_KEY"]), accounts, args.reset_passwords)
    # A second run without new passwords must not wipe the ones saved earlier.
    if any(a["password"] != KEPT for a in accounts):
        if out.exists():
            out.replace(out.with_name(out.name + ".old"))
        save(accounts, out)
        print(f"Passwords saved to {out}")
    for account in accounts:
        print(f"{account['role']:15} batch {account['batch_year']}  {account['email']}")


if __name__ == "__main__":
    main()
