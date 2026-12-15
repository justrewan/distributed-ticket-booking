"""HTTP load test: mixed reads and booking writes against the running API.

Run (API on :8000, cluster + HAProxy up):

    python tests/load_test.py --requests 1000 --workers 50 --write-ratio 0.3

It creates one event with enough seats for every write, so each booking
takes its own seat and should succeed. Before and after the run it reads
each CockroachDB node's metrics (the same numbers the DB Console charts)
and prints how many SQL queries each node handled, to show that all nodes
are used.
"""
import argparse
import random
import re
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import requests


# Admin UI ports of roach1..roach3 (see docker-compose.yml).
NODE_URLS = [f"http://127.0.0.1:{port}/_status/vars" for port in (8080, 8081, 8082)]


def node_metrics():
    """{node_id: {metric: value}} for the SQL metrics we care about."""
    wanted = ("sql_query_count", "sql_conns", "replicas_leaseholders")
    nodes = {}
    for url in NODE_URLS:
        try:
            text = requests.get(url, timeout=5).text
        except requests.RequestException:
            continue  # node is down (e.g. during the failover test)
        for line in text.splitlines():
            m = re.match(r'(\w+)\{.*node_id="(\d+)".*\} (\S+)', line)
            if m and m.group(1) in wanted:
                nodes.setdefault(int(m.group(2)), {})[m.group(1)] = float(m.group(3))
    return nodes


def main():
    p = argparse.ArgumentParser()
    # 127.0.0.1, not localhost: on Windows "localhost" tries IPv6 first and
    # adds ~2 s to every request.
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--requests", type=int, default=1000)
    p.add_argument("--workers", type=int, default=50)
    p.add_argument("--write-ratio", type=float, default=0.3)
    args = p.parse_args()
    base = args.base_url

    # Decide up front which requests are writes, so we create enough seats.
    kinds = ["write" if random.random() < args.write_ratio else "read"
             for _ in range(args.requests)]
    n_writes = kinds.count("write")

    user_ids = [
        requests.post(f"{base}/users", json={
            "name": f"Load user {i}", "email": f"load-{uuid.uuid4().hex}@example.com",
        }).json()["user_id"]
        for i in range(10)
    ]
    event_id = requests.post(f"{base}/events", json={
        "title": "Load test event", "event_date": "2027-06-01T20:00:00Z",
        "venue": "Load test hall", "seat_count": max(n_writes, 1),
    }).json()["event_id"]
    seats = iter(s["seat_id"] for s in
                 requests.get(f"{base}/events/{event_id}/seats").json())
    jobs = [(k, next(seats) if k == "write" else None) for k in kinds]

    def call(job):
        kind, seat_id = job
        t0 = time.perf_counter()
        try:
            if kind == "write":
                r = requests.post(f"{base}/bookings", json={
                    "user_id": random.choice(user_ids), "seat_id": seat_id,
                }, headers={"Idempotency-Key": str(uuid.uuid4())}, timeout=30)
            elif random.random() < 0.5:
                r = requests.get(f"{base}/events", timeout=30)
            else:
                r = requests.get(f"{base}/events/{event_id}/seats", timeout=30)
            status = r.status_code
        except requests.RequestException:
            status = "error"
        return kind, status, (time.perf_counter() - t0) * 1000

    before = node_metrics()
    retry_before = requests.get(f"{base}/reliability/retry-stats").json()
    start = time.perf_counter()
    with ThreadPoolExecutor(args.workers) as ex:
        results = list(ex.map(call, jobs))
    elapsed = time.perf_counter() - start
    after = node_metrics()
    retry_after = requests.get(f"{base}/reliability/retry-stats").json()

    print(f"Requests: {len(results)}  (reads {kinds.count('read')}, "
          f"booking writes {n_writes})  workers: {args.workers}")
    print(f"Elapsed: {elapsed:.2f} s   Throughput: {len(results) / elapsed:.1f} req/s")
    for kind in ("read", "write"):
        lat = sorted(ms for k, _, ms in results if k == kind)
        if lat:
            print(f"{kind:>5} latency ms: avg {sum(lat) / len(lat):.1f}  "
                  f"p95 {lat[int(len(lat) * 0.95) - 1]:.1f}  max {lat[-1]:.1f}")
    print("Status codes:", dict(Counter((k, s) for k, s, _ in results)))
    print("Retries during run:",
          {k: retry_after[k] - retry_before[k] for k in retry_after})

    deltas = {n: after[n]["sql_query_count"] - before[n]["sql_query_count"]
              for n in after if n in before}
    total = sum(deltas.values()) or 1
    print("Per node (SQL queries handled during the run, open SQL connections, "
          "leaseholders):")
    print(f"  nodes reachable: {sorted(after)} of {len(NODE_URLS)}")
    for n in sorted(deltas):
        print(f"  node {n}: {int(deltas[n]):>6} queries ({100 * deltas[n] / total:.1f}%)"
              f"   connections {int(after[n]['sql_conns'])}"
              f"   leaseholders {int(after[n]['replicas_leaseholders'])}")


if __name__ == "__main__":
    main()
