"""Bookings: create, read, list, cancel.

HOW WE PREVENT DOUBLE BOOKING
-----------------------------
The seat is claimed with ONE atomic statement:

    UPDATE seats SET status='BOOKED' WHERE seat_id=? AND status='AVAILABLE'

If two users try the same seat at the same moment, CockroachDB (SERIALIZABLE
isolation) lets only one of them win. The loser either updates 0 rows
(-> SeatUnavailable / HTTP 409) or gets a serialization error, which
db.run_transaction() retries automatically; on the retry the seat is already
'BOOKED', so the loser gets SeatUnavailable.

TEAM NOTE (Member 4): idempotency is NOT implemented here. Wrap or extend
create_booking() with the idempotency_keys logic; the `idempotency_key`
argument is already passed down from the API for that purpose.
"""
from ._sql import fetchall, fetchone
from .errors import BookingNotActive, NotFound, SeatUnavailable

_BOOKING_COLUMNS = "booking_id, user_id, event_id, seat_id, status, created_at, cancelled_at"


def create_booking(conn, user_id, seat_id, idempotency_key=None):
    # 1) the user must exist
    if fetchone(conn, "SELECT 1 AS ok FROM users WHERE user_id = %s", (user_id,)) is None:
        raise NotFound("user not found")

    # 2) claim the seat atomically (this is the anti-double-booking step)
    seat = fetchone(
        conn,
        "UPDATE seats SET status = 'BOOKED' "
        "WHERE seat_id = %s AND status = 'AVAILABLE' "
        "RETURNING seat_id, event_id",
        (seat_id,),
    )
    if seat is None:
        # distinguish "no such seat" from "seat already taken"
        if fetchone(conn, "SELECT 1 AS ok FROM seats WHERE seat_id = %s", (seat_id,)) is None:
            raise NotFound("seat not found")
        raise SeatUnavailable("seat is already booked")

    # 3) record the booking
    return fetchone(
        conn,
        f"INSERT INTO bookings (user_id, event_id, seat_id, status) "
        f"VALUES (%s, %s, %s, 'CONFIRMED') RETURNING {_BOOKING_COLUMNS}",
        (user_id, seat["event_id"], seat["seat_id"]),
    )


def get_booking(conn, booking_id):
    booking = fetchone(
        conn,
        f"SELECT {_BOOKING_COLUMNS} FROM bookings WHERE booking_id = %s",
        (booking_id,),
    )
    if booking is None:
        raise NotFound("booking not found")
    return booking


def list_user_bookings(conn, user_id):
    if fetchone(conn, "SELECT 1 AS ok FROM users WHERE user_id = %s", (user_id,)) is None:
        raise NotFound("user not found")
    return fetchall(
        conn,
        f"SELECT {_BOOKING_COLUMNS} FROM bookings "
        f"WHERE user_id = %s ORDER BY created_at DESC",
        (user_id,),
    )


def cancel_booking(conn, booking_id):
    booking = fetchone(
        conn,
        f"UPDATE bookings SET status = 'CANCELLED', cancelled_at = now() "
        f"WHERE booking_id = %s AND status = 'CONFIRMED' "
        f"RETURNING {_BOOKING_COLUMNS}",
        (booking_id,),
    )
    if booking is None:
        if fetchone(conn, "SELECT 1 AS ok FROM bookings WHERE booking_id = %s", (booking_id,)) is None:
            raise NotFound("booking not found")
        raise BookingNotActive("booking is already cancelled")

    # free the seat again
    conn.execute(
        "UPDATE seats SET status = 'AVAILABLE' WHERE seat_id = %s",
        (booking["seat_id"],),
    )
    return booking
