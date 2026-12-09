# tests/failover_demo.py  -- run with:  python -m tests.failover_demo
import logging
import time
import uuid

from app.reliability.failover import create_pool
from app.reliability.idempotency import execute_idempotent
from app.reliability.retry import stats

logging.basicConfig(level=logging.WARNING, format="%(asctime)s  %(message)s")

pool = create_pool(min_size=2, max_size=6)
with pool.connection() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS failover_probe (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        run_id STRING, seq INT, node INT,
        created_at TIMESTAMPTZ DEFAULT now())""")
    user_id = c.execute(
        "INSERT INTO users (full_name, email) VALUES (%s, %s) RETURNING user_id",
        ("Failover Demo", f"failover-{uuid.uuid4().hex[:8]}@example.com"),
    ).fetchone()[0]

run_id = uuid.uuid4().hex[:8]
ok = fail = 0
i = 0
print(f"run_id = {run_id}   (Ctrl+C to stop)")

try:
    while True:
        i += 1
        t0 = time.time()

        def handler(conn, i=i):
            node = conn.execute("SELECT crdb_internal.node_id()").fetchone()[0]
            conn.execute(
                "INSERT INTO failover_probe (run_id, seq, node) VALUES (%s, %s, %s)",
                (run_id, i, node))
            return {"seq": i, "node": node}

        try:
            r = execute_idempotent(pool, user_id, f"{run_id}-{i}", {"seq": i}, handler)
            ok += 1
            ms = (time.time() - t0) * 1000
            print(f"#{i:<4} OK    node {r['response']['node']}   {ms:6.0f} ms")
        except Exception as e:
            fail += 1
            print(f"#{i:<4} FAIL  {type(e).__name__}: {e}")
        time.sleep(0.5)
except KeyboardInterrupt:
    pass

with pool.connection() as c:
    rows = c.execute("SELECT count(*), count(DISTINCT seq) FROM failover_probe WHERE run_id = %s",
                     (run_id,)).fetchone()
print("\n=== Summary ===")
print(f"requests ok={ok}  failed={fail}")
print(f"rows in DB={rows[0]}  distinct seq={rows[1]}  (no duplicates if equal)")
print("retry stats:", stats.as_dict())
pool.close()
