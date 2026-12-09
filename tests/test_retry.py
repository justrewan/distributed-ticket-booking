from contextlib import contextmanager

import pytest
from psycopg import errors

from app.reliability.retry import run_transaction


class FakePool:
    @contextmanager
    def connection(self):
        yield object()


def test_retries_then_succeeds():
    calls = {"n": 0}

    def op(conn):
        calls["n"] += 1
        if calls["n"] < 3:
            raise errors.SerializationFailure("restart transaction")
        return "ok"

    assert run_transaction(FakePool(), op, base_delay=0) == "ok"
    assert calls["n"] == 3


def test_gives_up_after_max_retries():
    def op(conn):
        raise errors.SerializationFailure("restart transaction")

    with pytest.raises(errors.SerializationFailure):
        run_transaction(FakePool(), op, max_retries=3, base_delay=0)


def test_other_errors_are_not_retried():
    calls = {"n": 0}

    def op(conn):
        calls["n"] += 1
        raise ValueError("business error")

    with pytest.raises(ValueError):
        run_transaction(FakePool(), op, base_delay=0)
    assert calls["n"] == 1
