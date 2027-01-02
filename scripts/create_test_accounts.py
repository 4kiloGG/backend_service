"""Create the accounts for the people who test the app, through the running backend: one admin, one course
manager, one QR moderator, and students in two batches. Every account gets its own random password.

    python scripts/create_test_accounts.py --email team.mailbox@gmail.com

It asks for the email and password of someone who is already an admin and uses the same routes as the app,
so it needs no Supabase keys. The accounts are team.mailbox+gg-manager@gmail.com and so on. Google delivers
them all to team.mailbox@gmail.com, so password reset codes arrive there. Use --admin-email to make a real
person the admin instead of a test account.

Passwords are saved to ~/gibi-test-accounts.csv, readable only by you. Give each tester their own line,
privately. Running the script again adds what is missing and puts roles back; it never changes a password.
"""
import argparse
import csv
import getpass
import os
import secrets
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import httpx

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from utils.ethiopian_calendar import ethiopian_year  # noqa: E402

LIVE_API = "https://backend-service-0duc.onrender.com"
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
ROLE_ROUTE = "/admin/students/{student_id}/role"
COLUMNS = ["api", "role", "batch_year", "email", "password"]


class Stop(Exception):
    """Something the person running the script has to sort out first."""


def plan_accounts(mailbox: str, students: int, today: date, admin_email: str = "", admin_name: str = "") -> list[dict]:
    """Staff first, then students split between this year's batch and the one before."""
    name, _, domain = mailbox.strip().lower().partition("@")
    if not name or "." not in domain or "+" in name:
        raise Stop("--email must be a plain address such as team.mailbox@gmail.com")
    newest = ethiopian_year(today)
    people = [("admin", "admin", newest - 2), ("course_manager", "manager", newest - 2), ("qr-moderator", "moderator", newest - 2)]
    people += [("student", f"student{n}", newest - (n - 1) % 2) for n in range(1, students + 1)]
    accounts = [
        {"role": role, "email": f"{name}+gg-{tag}@{domain}", "first_name": "Test", "last_name": tag.capitalize(), "batch_year": batch}
        for role, tag, batch in people
    ]
    if admin_email:
        first, _, last = admin_name.strip().partition(" ")
        if not first or not last.strip():
            raise Stop("--admin-email also needs --admin-name with a first and last name")
        accounts[0].update(email=admin_email.strip().lower(), first_name=first, last_name=last.strip())
    return accounts


def ask(api, method: str, path: str, **kwargs) -> dict:
    response = api.request(method, path, **kwargs)
    if response.status_code >= 400:
        raise Stop(f"{method} {path} answered {response.status_code}: {response.text[:300]}")
    return response.json()


def sign_in(api, email: str, password: str) -> None:
    session = ask(api, "POST", "/auth/login", json={"email": email, "password": password})
    if session["role"] != "admin":
        raise Stop(f"{email} is not an admin")
    api.headers["Authorization"] = f"Bearer {session['access_token']}"


def find_account(api, account: dict) -> dict | None:
    """The student list doesn't show emails, so look at everyone with the same name."""
    name = f"{account['first_name']} {account['last_name']}"
    for person in ask(api, "GET", "/students/", params={"search": name, "limit": 1000})["items"]:
        found = ask(api, "GET", f"/admin/students/{person['id']}/account")
        if (found["email"] or "").lower() == account["email"]:
            return found
    return None


def ensure_account(api, account: dict) -> bool:
    """Create the account if it's missing and give it its role. True when it was created."""
    found = find_account(api, account)
    if found is None:
        account["password"] = secrets.token_urlsafe(12)
        fields = ("email", "password", "first_name", "last_name", "batch_year")
        body = {"phone": "+251900000000", "department": "Test", **{k: account[k] for k in fields}}
        student_id, role = ask(api, "POST", "/admin/students", json=body)["student_id"], "student"
    else:
        student_id, role = found["student_id"], found["role"]
        if found["account_status"] == "pending":
            raise Stop(f"{account['email']} waits for approval: approve it in the app, then run this again")
        if found["account_status"] == "disabled":
            ask(api, "POST", f"/admin/students/{student_id}/enable", json={"reason": "Test account"})
    account["student_id"] = student_id
    account["needs_role"] = role != account["role"]
    return found is None


def give_role(api, account: dict) -> None:
    if account["needs_role"]:
        ask(api, "PATCH", f"/admin/students/{account['student_id']}/role", json={"role": account["role"], "reason": "Test account"})


def save(api_url: str, account: dict, path: Path) -> None:
    """Add one account to the file, keeping the others. Called after each account, so no password is lost."""
    rows = []
    if path.exists():
        with open(path, newline="") as f:
            rows = [r for r in csv.DictReader(f) if (r.get("api"), r.get("email")) != (api_url, account["email"])]
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)  # the mode above is ignored when the file already exists
    with open(fd, "w", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows([*rows, {"api": api_url, **account}])


def create_accounts(api, api_url: str, accounts: list[dict], out: Path) -> None:
    for account in accounts:
        created = ensure_account(api, account)
        if created:
            save(api_url, account, out)
        give_role(api, account)
        print(f"{'created' if created else 'already there':14} {account['role']:15} batch {account['batch_year']}  {account['email']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--email", required=True, help="a Google mailbox you can read; the test accounts are + addresses of it")
    parser.add_argument("--admin-email", default="", help="make this person the admin instead of a test account")
    parser.add_argument("--admin-name", default="", help="their first and last name")
    parser.add_argument("--students", type=int, default=6, help="how many student accounts (default 6)")
    parser.add_argument("--api", default=LIVE_API, help=f"the backend to use (default {LIVE_API})")
    parser.add_argument("--out", type=Path, default=Path.home() / "gibi-test-accounts.csv")
    args = parser.parse_args()

    out = args.out.expanduser().resolve()
    url = args.api.rstrip("/")
    where = urlparse(url)
    try:
        if out.is_relative_to(REPO):
            raise Stop("the password file must be outside the repository")
        if where.scheme != "https" and where.hostname not in LOCAL_HOSTS:
            raise Stop("--api must start with https://")
        accounts = plan_accounts(args.email, args.students, date.today(), args.admin_email, args.admin_name)
        with httpx.Client(base_url=url, timeout=90) as api:  # a sleeping Render server needs up to a minute
            if ROLE_ROUTE not in ask(api, "GET", "/openapi.json")["paths"]:
                raise Stop(f"{url} doesn't have the new release yet")
            print(f"{url}\nThese accounts will be created if they are missing:")
            for account in accounts:
                print(f"  {account['role']:15} {account['email']}")
            print("\nSign in as someone who is already an admin.")
            sign_in(api, input("Email: ").strip(), getpass.getpass("Password (not shown): "))
            create_accounts(api, url, accounts, out)
    except (Stop, httpx.HTTPError) as error:
        sys.exit(f"stopped: {error}")
    print(f"Passwords of new accounts are in {out}")


if __name__ == "__main__":
    main()
