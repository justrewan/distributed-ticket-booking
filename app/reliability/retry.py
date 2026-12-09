# app/reliability/retry.py
import logging
import random
import threading
import time

from psycopg import errors, OperationalError, InterfaceError
from psycopg_pool import PoolTimeout

log = logging.getLogger("reliability.retry")


class RetryStats:
    """Counters, so the testing member can report the retry count."""

    def __init__(self):
        self._lock = threading.Lock()
        self.serialization_retries = 0
        self.connection_retries = 0
        self.gave_up = 0

    def bump(self, field):
        with self._lock:
            setattr(self, field, getattr(self, field) + 1)

    def as_dict(self):
        return {
            "serialization_retries": self.serialization_retries,
            "connection_retries": self.connection_retries,
            "gave_up": self.gave_up,
        }


stats = RetryStats()


def run_transaction(pool, op, *, max_retries=6, base_delay=0.05, max_delay=2.0):
    """
    Runs op(conn) inside ONE transaction.
    - commit succeeds      -> returns op's result
    - serialization error  -> retries from the start
    - connection problem   -> retries with a fresh connection
    - any other error      -> raised to the caller, no retry
    op must NOT do anything outside the DB (emails, prints...) because it can run many times.
    """
    attempt = 0
    while True:
        attempt += 1
        try:
            # leaving the with-block commits; an exception inside rolls back
            with pool.connection() as conn:
                return op(conn)
        except (errors.SerializationFailure, OperationalError,
                InterfaceError, PoolTimeout) as e:
            kind = ("serialization_retries"
                    if isinstance(e, errors.SerializationFailure)
                    else "connection_retries")
            if attempt >= max_retries:
                stats.bump("gave_up")
                log.error("gave up after %d attempts: %s", attempt, e)
                raise
            stats.bump(kind)
            # exponential backoff with random jitter
            delay = random.uniform(0, min(max_delay, base_delay * 2 ** (attempt - 1)))
            log.warning("retry #%d (%s): %s -> sleeping %.3fs",
                        attempt, kind, type(e).__name__, delay)
            time.sleep(delay)
