"""Create (or reset) the demo sign-in accounts in Supabase Auth and link them to seeded teachers.

Needs SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the environment or in .env.local. Writes the
accounts and their fresh passwords to seed/README.md, which is what the demo logins point to.

Run after the migration and seed.sql: python3 seed/create_accounts.py
"""

import secrets

from supabase_admin import ROOT, call

ACCOUNTS = [
    ("principal@demo.classact.app", "principal", "Principal: sees the whole demo school"),
    ("teacher01@demo.classact.app", "teacher", "Teacher: sees only their own rehearsals"),
]


def find_user(email: str) -> str | None:
    listing = call("GET", "/auth/v1/admin/users?per_page=1000")
    users = listing.get("users", []) if isinstance(listing, dict) else []
    return next((u["id"] for u in users if u.get("email") == email), None)


def main() -> None:
    rows = []
    for email, role, note in ACCOUNTS:
        password = secrets.token_urlsafe(12)
        attrs = {"password": password, "email_confirm": True, "app_metadata": {"role": role}}
        user_id = find_user(email)
        if user_id:
            call("PUT", f"/auth/v1/admin/users/{user_id}", attrs)
        else:
            created = call("POST", "/auth/v1/admin/users", {"email": email, **attrs})
            assert isinstance(created, dict)
            user_id = created["id"]
        call("PATCH", f"/rest/v1/teachers?email=eq.{email}", {"user_id": user_id})
        rows.append(f"| {email} | `{password}` | {note} |")
        print(f"ok {email}")

    readme = (ROOT / "seed" / "README.md").read_text()
    start, end = "<!-- accounts:start -->", "<!-- accounts:end -->"
    table = "\n".join(["| Email | Password | What you see |", "| --- | --- | --- |", *rows])
    before, _, rest = readme.partition(start)
    _, _, after = rest.partition(end)
    (ROOT / "seed" / "README.md").write_text(f"{before}{start}\n{table}\n{end}{after}")


if __name__ == "__main__":
    main()
