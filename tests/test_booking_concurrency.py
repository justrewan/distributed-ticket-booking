
# Real-schema concurrency tests (db/schema.sql must be loaded first).

import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.reliability.failover import create_pool
from app.reliability.idempotency import execute_idempotent
from app.reliability.retry import stats
from app.services import booking_service
from app.services.errors import SeatUnavailable


@pytest.fixture(scope="module")
def pool():
    p = create_pool(min_size=4, max_size=25)
    yield p
    p.close()


def make_users(pool, n):
    users = []
    with pool.connection() as c:
        for i in range(n):
            users.append(c.execute(
                """
                INSERT INTO users (full_name, email)
                VALUES (%s, %s)
                RETURNING user_id
                """,
                (f"Load user {i}", f"{uuid.uuid4().hex}@example.com"),
            ).fetchone()[0])
    return users


def make_event_with_seats(pool, n_seats):
    with pool.connection() as c:
        event_id = c.execute(
            """
            INSERT INTO events (title, event_date, venue)
            VALUES (%s, now() + interval '30 days', %s)
            RETURNING event_id
            """,
            ("Concurrency test", "Test hall"),
        ).fetchone()[0]

        seat_ids = [
            c.execute(
                """
                INSERT INTO seats (event_id, seat_number)
                VALUES (%s, %s)
                RETURNING seat_id
                """,
                (event_id, f"T{n}"),
            ).fetchone()[0]
            for n in range(1, n_seats + 1)
        ]

    return event_id, seat_ids


def try_book(pool, user_id, event_id, seat_id, key=None):
    key = key or str(uuid.uuid4())

    # Match the actual API request body.
    payload = {
        "user_id": str(user_id),
        "seat_id": str(seat_id),
    }

    try:
        execute_idempotent(
            pool,
            user_id,
            key,
            payload,
            lambda conn: booking_service.create_booking(
                conn,
                user_id,
                seat_id,
                key,
            ),
            max_retries=15,
        )
        return "booked"

    except SeatUnavailable:
        return "taken"


def test_20_users_same_seat_only_one_wins(pool):
    users = make_users(pool, 20)
    event_id, (seat_id,) = make_event_with_seats(pool, 1)

    with ThreadPoolExecutor(20) as ex:
        results = Counter(
            ex.map(
                lambda u: try_book(pool, u, event_id, seat_id),
                users,
            )
        )

    with pool.connection() as c:
        confirmed = c.execute(
            """
            SELECT count(*)
            FROM bookings
            WHERE seat_id = %s AND status = 'CONFIRMED'
            """,
            (seat_id,),
        ).fetchone()[0]

        status = c.execute(
            "SELECT status FROM seats WHERE seat_id = %s",
            (seat_id,),
        ).fetchone()[0]

    print("results:", dict(results), "| retry stats:", stats.as_dict())

    assert results["booked"] == 1
    assert results["taken"] == 19
    assert confirmed == 1
    assert status == "BOOKED"


def test_same_request_retried_10_times_books_once(pool):
    (user_id,) = make_users(pool, 1)
    event_id, (seat_id,) = make_event_with_seats(pool, 1)

    key = str(uuid.uuid4())

    payload = {
        "user_id": str(user_id),
        "seat_id": str(seat_id),
    }

    def attempt(_):
        return execute_idempotent(
            pool,
            user_id,
            key,
            payload,
            lambda conn: booking_service.create_booking(
                conn,
                user_id,
                seat_id,
                key,
            ),
            max_retries=15,
        )

    with ThreadPoolExecutor(10) as ex:
        results = list(ex.map(attempt, range(10)))

    with pool.connection() as c:
        confirmed = c.execute(
            """
            SELECT count(*)
            FROM bookings
            WHERE seat_id = %s AND status = 'CONFIRMED'
            """,
            (seat_id,),
        ).fetchone()[0]

    print("retry stats:", stats.as_dict())

    assert len({
        str(r["response"]["booking_id"])
        for r in results
    }) == 1

    assert sum(
        1 for r in results if r["replayed"] is False
    ) == 1

    assert confirmed == 1


def test_20_users_5_seats_no_double_booking(pool):
    users = make_users(pool, 20)
    event_id, seat_ids = make_event_with_seats(pool, 5)

    with ThreadPoolExecutor(20) as ex:
        results = Counter(
            ex.map(
                lambda i: try_book(
                    pool,
                    users[i],
                    event_id,
                    seat_ids[i % 5],
                ),
                range(20),
            )
        )

    with pool.connection() as c:
        rows = c.execute(
            """
            SELECT seat_id, count(*)
            FROM bookings
            WHERE event_id = %s AND status = 'CONFIRMED'
            GROUP BY seat_id
            """,
            (event_id,),
        ).fetchall()

    print("results:", dict(results), "| retry stats:", stats.as_dict())

    assert results["booked"] == 5
    assert results["taken"] == 15
    assert len(rows) == 5
    assert all(count == 1 for _, count in rows)
