"""
Database access for the ticket booking API.

  - pool: a connection pool that points at HAProxy, so node failures are
    survivable.
  - run_transaction(): runs a function in one transaction and retries on
    serialization conflicts and dropped connections (reliability/retry.py).

Idempotent booking requests are handled in reliability/idempotency.py.
"""
import os

from psycopg_pool import ConnectionPool

from reliability import retry

DSN = os.getenv(
    "DATABASE_URL",
    "postgresql://root@localhost:26257/ticket_booking?sslmode=disable",
)

# Short max_lifetime and a health check make the pool drop connections to a
# node that has died instead of handing them to your code.
pool = ConnectionPool(
    DSN,
    min_size=2,
    max_size=20,
    max_lifetime=60,
    check=ConnectionPool.check_connection,
    open=False,
    # Same failover settings as reliability/failover.py: give up quickly on
    # a dead node and detect half-open connections, so retries move on.
    timeout=10,
    reconnect_timeout=30,
    kwargs={
        "connect_timeout": 5,
        "keepalives": 1,
        "keepalives_idle": 10,
        "keepalives_interval": 5,
        "keepalives_count": 3,
    },
)


def open_pool():
    pool.open(wait=True, timeout=30)


def close_pool():
    pool.close()


def run_transaction(fn, **retry_kwargs):
    """Run fn(conn) in one transaction on the shared pool.

    Uses the same retry logic (and retry stats) as the booking path:
    see reliability/retry.py.
    """
    return retry.run_transaction(pool, fn, **retry_kwargs)


if __name__ == "__main__":
    open_pool()
    print(run_transaction(lambda c: c.execute("SELECT version()").fetchone()))
    close_pool()
