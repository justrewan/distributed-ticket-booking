# app/reliability/failover.py
import os
from dotenv import load_dotenv
from psycopg_pool import ConnectionPool

load_dotenv()  # reads the .env file into environment variables


def create_pool(conninfo=None, min_size=2, max_size=10):
    conninfo = conninfo or os.getenv(
        "DATABASE_URL",
        "postgresql://root@localhost:26257/ticket_booking?sslmode=disable",
    )
    pool = ConnectionPool(
        conninfo,
        min_size=min_size,
        max_size=max_size,
        open=False,
        check=ConnectionPool.check_connection,  # test a connection before handing it out
        max_lifetime=300,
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
    pool.open(wait=True, timeout=30)
    return pool
