"""Events and their seats."""
from psycopg import errors

from ._sql import fetchall, fetchone
from .errors import AlreadyExists, NotFound


def create_event(conn, title, event_date, venue, seat_count=0):
    event = fetchone(
        conn,
        "INSERT INTO events (title, event_date, venue) VALUES (%s, %s, %s) "
        "RETURNING event_id, title, event_date, venue",
        (title, event_date, venue),
    )
    if seat_count > 0:
        # Creates seats numbered '1' .. 'seat_count', all available.
        conn.execute(
            "INSERT INTO seats (event_id, seat_number, status) "
            "SELECT %s, g::TEXT, 'AVAILABLE' FROM generate_series(1, %s) AS g",
            (event["event_id"], seat_count),
        )
    return event


def list_events(conn):
    return fetchall(
        conn,
        "SELECT event_id, title, event_date, venue FROM events "
        "ORDER BY event_date",
    )


def get_event(conn, event_id):
    event = fetchone(
        conn,
        "SELECT event_id, title, event_date, venue FROM events "
        "WHERE event_id = %s",
        (event_id,),
    )
    if event is None:
        raise NotFound("event not found")
    return event


def add_seats(conn, event_id, seat_numbers):
    get_event(conn, event_id)  # 404 if the event does not exist
    try:
        for number in seat_numbers:
            conn.execute(
                "INSERT INTO seats (event_id, seat_number, status) "
                "VALUES (%s, %s, 'AVAILABLE')",
                (event_id, number),
            )
    except errors.UniqueViolation:
        raise AlreadyExists("one of these seat numbers already exists")
    return {"event_id": event_id, "added": len(seat_numbers)}


def list_seats(conn, event_id, status=None):
    get_event(conn, event_id)
    if status:
        return fetchall(
            conn,
            "SELECT seat_id, event_id, seat_number, status FROM seats "
            "WHERE event_id = %s AND status = %s ORDER BY seat_number",
            (event_id, status.upper()),
        )
    return fetchall(
        conn,
        "SELECT seat_id, event_id, seat_number, status FROM seats "
        "WHERE event_id = %s ORDER BY seat_number",
        (event_id,),
    )
