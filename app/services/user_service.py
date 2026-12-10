"""Users. Every function takes `conn` (a connection inside a transaction)."""
from psycopg import errors

from ._sql import fetchone
from .errors import AlreadyExists, NotFound


def create_user(conn, name, email):
    try:
        return fetchone(
            conn,
            "INSERT INTO users (full_name, email) VALUES (%s, %s) "
            "RETURNING user_id, full_name AS name, email",
            (name, email),
        )
    except errors.UniqueViolation:
        raise AlreadyExists(f"email '{email}' is already registered")


def get_user(conn, user_id):
    user = fetchone(
        conn,
        "SELECT user_id, full_name AS name, email FROM users WHERE user_id = %s",
        (user_id,),
    )
    if user is None:
        raise NotFound("user not found")
    return user
