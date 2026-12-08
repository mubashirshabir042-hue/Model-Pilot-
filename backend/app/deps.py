from fastapi import HTTPException

from .db import fetch_one

WRITE_ROLES = ("admin", "evaluator")


def require_role(user_id: int, roles: tuple[str, ...] = WRITE_ROLES) -> dict:
    """Simple role check (no login system in v1: the UI picks the acting user)."""
    user = fetch_one("SELECT user_id, full_name, role FROM users WHERE user_id = %s", (user_id,))
    if not user:
        raise HTTPException(404, f"User {user_id} not found")
    if user["role"] not in roles:
        raise HTTPException(403, f"{user['full_name']} is a {user['role']}; this action needs: {', '.join(roles)}")
    return user


def not_found(row, what: str):
    if row is None:
        raise HTTPException(404, f"{what} not found")
    return row
