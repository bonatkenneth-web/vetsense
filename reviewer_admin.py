"""Interactive local account administration; passwords are never command-line arguments."""

from __future__ import annotations

import argparse
import getpass
from pathlib import Path

from auth_review import (
    ROLES,
    bootstrap_administrator,
    create_account,
    login,
    logout,
    assign_case_for_review,
    assign_contribution_case_for_review,
    revoke_case_assignment,
    revoke_contribution_case_assignment,
    set_account_active,
)


def _read_new_password() -> str:
    password = getpass.getpass("New password (minimum 12 characters): ")
    confirmation = getpass.getpass("Confirm new password: ")
    if password != confirmation:
        raise ValueError("Passwords did not match.")
    return password


def _admin_login(database: Path) -> tuple[str, str]:
    username = input("Administrator username: ").strip()
    password = getpass.getpass("Administrator password: ")
    token, principal = login(database, username, password)
    if principal.role != "administrator":
        logout(database, token)
        raise PermissionError("An administrator account is required.")
    return token, principal.user_id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/vetsense.db"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("bootstrap-admin", help="Create the first local administrator only")
    add_user = commands.add_parser("create-account", help="Create a role-scoped account")
    add_user.add_argument("username")
    add_user.add_argument("role", choices=sorted(ROLES))
    disable_user = commands.add_parser("disable-account", help="Disable an account and revoke its sessions")
    disable_user.add_argument("user_id")
    enable_user = commands.add_parser("enable-account", help="Enable an existing account")
    enable_user.add_argument("user_id")
    assign = commands.add_parser("assign-case", help="Assign a legacy case to an active veterinarian")
    assign.add_argument("observation_id", type=int)
    assign.add_argument("reviewer_user_id")
    revoke = commands.add_parser("revoke-assignment", help="Revoke an existing case assignment")
    revoke.add_argument("assignment_id")
    contribution_assign = commands.add_parser(
        "assign-contribution-case", help="Assign a synchronized contribution case UUID to a veterinarian"
    )
    contribution_assign.add_argument("case_id")
    contribution_assign.add_argument("reviewer_user_id")
    contribution_revoke = commands.add_parser(
        "revoke-contribution-assignment", help="Revoke a contribution-case assignment"
    )
    contribution_revoke.add_argument("assignment_id")
    args = parser.parse_args()

    try:
        if args.command == "bootstrap-admin":
            username = input("Initial administrator username: ").strip()
            user_id = bootstrap_administrator(args.db, username, _read_new_password())
            print(f"Initial administrator created: {user_id}")
            return

        if args.command == "create-account":
            token, _ = _admin_login(args.db)
            try:
                user_id = create_account(args.db, token, args.username, _read_new_password(), args.role)
                print(f"Account created with role {args.role}: {user_id}")
            finally:
                logout(args.db, token)
            return

        token, _ = _admin_login(args.db)
        try:
            if args.command in {"enable-account", "disable-account"}:
                set_account_active(args.db, token, args.user_id, args.command == "enable-account")
                print(f"Account {args.user_id} {'enabled' if args.command == 'enable-account' else 'disabled'}.")
            elif args.command == "assign-case":
                assignment_id = assign_case_for_review(args.db, token, args.observation_id, args.reviewer_user_id)
                print(f"Case assigned. Assignment reference: {assignment_id}")
            elif args.command == "revoke-assignment":
                revoke_case_assignment(args.db, token, args.assignment_id)
                print("Case assignment revoked.")
            elif args.command == "assign-contribution-case":
                assignment_id = assign_contribution_case_for_review(args.db, token, args.case_id, args.reviewer_user_id)
                print(f"Contribution case assigned. Assignment reference: {assignment_id}")
            else:
                revoke_contribution_case_assignment(args.db, token, args.assignment_id)
                print("Contribution-case assignment revoked.")
        finally:
            logout(args.db, token)
    except (ValueError, PermissionError, OSError) as error:
        parser.exit(2, f"Account operation failed: {error}\n")


if __name__ == "__main__":
    main()
