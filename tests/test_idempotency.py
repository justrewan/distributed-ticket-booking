# Runs against the REAL team schema (db/schema.sql must be loaded first).
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.reliability.failover import create_pool
from app.reliability.idempotency import execute_idempotent, IdempotencyKeyReused
from app.reliability.retry import stats


def new_user(pool):
    with pool.connection() as c:
        return c.execute(
            "INSERT INTO users (full_name, email) VALUES (%s, %s) RETURNING user_id",
            ("Idem Test", f"{uuid.uuid4().hex}@example.com"),
        ).fetchone()[0]


@pytest.fixture(scope="module")
def pool():
    p = create_pool()
    with p.connection() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS idem_test (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid())""")
    yield p
    p.close()


@pytest.fixture(scope="module")
def user_id(pool):
    return new_user(pool)


def count_rows(pool):
    with pool.connection() as c:
        return c.execute("SELECT count(*) FROM idem_test").fetchone()[0]


def handler(conn):
    row = conn.execute("INSERT INTO idem_test DEFAULT VALUES RETURNING id").fetchone()
    return {"id": str(row[0])}


def test_same_key_twice_creates_one_row(pool, user_id):
    before = count_rows(pool)
    key, body = str(uuid.uuid4()), {"seat": 1}
    r1 = execute_idempotent(pool, user_id, key, body, handler)
    r2 = execute_idempotent(pool, user_id, key, body, handler)
    assert r1["replayed"] is False
    assert r2["replayed"] is True
    assert r1["response"] == r2["response"]
    assert count_rows(pool) == before + 1


def test_same_key_different_body_is_rejected(pool, user_id):
    key = str(uuid.uuid4())
    execute_idempotent(pool, user_id, key, {"seat": 1}, handler)
    with pytest.raises(IdempotencyKeyReused):
        execute_idempotent(pool, user_id, key, {"seat": 2}, handler)


def test_different_keys_create_different_rows(pool, user_id):
    before = count_rows(pool)
    execute_idempotent(pool, user_id, str(uuid.uuid4()), {"seat": 1}, handler)
    execute_idempotent(pool, user_id, str(uuid.uuid4()), {"seat": 1}, handler)
    assert count_rows(pool) == before + 2


def test_same_key_for_different_users_is_independent(pool):
    u1, u2 = new_user(pool), new_user(pool)
    before = count_rows(pool)
    key, body = str(uuid.uuid4()), {"seat": 1}
    r1 = execute_idempotent(pool, u1, key, body, handler)
    r2 = execute_idempotent(pool, u2, key, body, handler)
    assert r1["replayed"] is False and r2["replayed"] is False
    assert r1["response"] != r2["response"]
    assert count_rows(pool) == before + 2


def test_ten_parallel_requests_same_key_create_one_row(pool, user_id):
    before = count_rows(pool)
    key, body = str(uuid.uuid4()), {"seat": 9}
    with ThreadPoolExecutor(10) as ex:
        results = list(ex.map(
            lambda _: execute_idempotent(pool, user_id, key, body, handler, max_retries=12),
            range(10)))
    assert len({r["response"]["id"] for r in results}) == 1
    assert sum(1 for r in results if r["replayed"] is False) == 1
    assert count_rows(pool) == before + 1
    print("retry stats:", stats.as_dict())
