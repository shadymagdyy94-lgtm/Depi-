"""
Manage dashboard users (config/users.yaml — never committed).

  python dashboard/manage_users.py init                         # create the demo users of access.yaml, random passwords
  python dashboard/manage_users.py list
  python dashboard/manage_users.py add <username> "<Full Name>" <department> <role>   # prints a new password
  python dashboard/manage_users.py set-role <username> <role>
  python dashboard/manage_users.py set-contact <username> <email|-> <phone|->   # recovery e-mail / phone (+20...); "-" clears
  python dashboard/manage_users.py reset <username>             # new random password
  python dashboard/manage_users.py disable <username> | enable <username> | delete <username>
"""
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import account  # noqa: E402
from auth import CONFIG, load_access, load_users, save_users  # noqa: E402

CRED = CONFIG / "initial_credentials.txt"


def new_password() -> str:
    """12 random letters + digits that always pass account.policy_errors (has a letter AND a digit)."""
    alphabet = string.ascii_letters + string.digits
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(12))
        if not account.policy_errors("x" * 20, pw):
            return pw


def check(department: str, role: str) -> None:
    a = load_access()
    if department not in a["departments"]:
        sys.exit(f"unknown department {department!r}; known: {', '.join(a['departments'])}")
    if role not in a["roles"]:
        sys.exit(f"unknown role {role!r}; known: {', '.join(a['roles'])}")


def main(argv):
    if not argv:
        sys.exit(__doc__)
    cmd, args = argv[0], argv[1:]
    users = load_users()
    if cmd == "init":
        lines = []
        for d in load_access()["demo_users"]:
            if d["username"] in users:
                continue
            check(d["department"], d["role"])
            pw = new_password()
            users[d["username"]] = {"name": d["name"], "department": d["department"], "role": d["role"],
                                    "password": "", "active": True}
            save_users(users)
            account.set_password(d["username"], pw, must_change=True)
            users = load_users()
            lines.append(f"{d['username']:<12} {pw}   ({d['role']}, {d['department']})")
        save_users(users)
        if lines:
            with CRED.open("a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        print(f"{len(lines)} users created; passwords in {CRED}")
    elif cmd == "list":
        for k, u in sorted(users.items()):
            print(f"{k:<12} {u['name']:<24} {u['department']:<14} {u['role']:<18} {'active' if u.get('active', True) else 'disabled':<9}"
                  f" email={'yes' if u.get('email') else 'no'} phone={'yes' if u.get('phone') else 'no'}"
                  f"{' MUST-CHANGE' if u.get('must_change') else ''}")
    elif cmd == "add" and len(args) == 4:
        name, dept, role = args[1], args[2], args[3]
        check(dept, role)
        if args[0] in users:
            sys.exit(f"{args[0]} exists")
        pw = new_password()
        users[args[0].lower()] = {"name": name, "department": dept, "role": role, "password": "", "active": True}
        save_users(users)
        account.set_password(args[0].lower(), pw, must_change=True)     # issued password: changed at first sign-in
        print(f"{args[0]} created, password: {pw} (must be changed at first sign-in)")
    elif cmd == "set-role" and len(args) == 2:
        u = users[args[0]]
        check(u["department"], args[1])
        u["role"] = args[1]
        save_users(users)
        print("ok")
    elif cmd == "reset" and len(args) == 1:
        pw = new_password()
        account.set_password(args[0], pw, must_change=True)
        print(f"new password for {args[0]}: {pw} (must be changed at first sign-in)")
    elif cmd == "set-contact" and len(args) == 3:
        u = users[args[0]]
        for field, value in (("email", args[1]), ("phone", args[2])):
            if value == "-":
                u.pop(field, None)
            elif field == "email" and "@" not in value:
                sys.exit("bad e-mail")
            elif field == "phone" and not (value.startswith("+") and value[1:].isdigit()):
                sys.exit("phone must be international format, e.g. +201001234567")
            else:
                u[field] = value
        save_users(users)
        print("ok")
    elif cmd in ("disable", "enable") and len(args) == 1:
        users[args[0]]["active"] = cmd == "enable"
        save_users(users)
        print("ok")
    elif cmd == "delete" and len(args) == 1:
        users.pop(args[0])
        save_users(users)
        print("ok")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
