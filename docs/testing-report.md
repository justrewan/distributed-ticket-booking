# Testing and Performance Report
## Distributed Ticket Booking System

**Database:** CockroachDB v23.1.28  
**Cluster Configuration:** 3 CockroachDB Nodes  
**Load Balancer:** HAProxy  
**Backend:** FastAPI + Python

---

## 1. Concurrent Booking Tests

Concurrent booking tests were performed to verify that multiple users attempting to book the same seat do not cause double booking.

| Test Scenario | Result |
|---|---|
| 20 users competing for one seat | 1 booked, 19 rejected |
| Same booking request retried 10 times | Only one booking created |
| 20 users competing for 5 seats | 5 booked, 15 rejected |

**Result:** All 3 tests passed.

Serialization retries were triggered during concurrent transactions, and no transaction gave up.

Evidence: `results/concurrency_results.txt`

## 2. Idempotency Tests

Five tests were performed to verify reliable request handling.

- Repeating the same request with the same key creates only one record.
- Reusing the same key with a different request body is rejected.
- Different keys create separate records.
- The same key used by different users is handled independently.
- Ten parallel requests with the same key create only one record.

**Result:** 5 out of 5 tests passed.

Evidence: `results/idempotency_results.txt`

## 3. Transaction Retry Tests

Three unit tests verified the retry mechanism:

- Successful retry after serialization failures.
- Giving up after reaching the maximum retry limit.
- Avoiding retries for unrelated errors.

**Result:** 3 out of 3 tests passed.

Evidence: `results/retry_results.txt`

### API Error Handling Tests

Five tests in `tests/test_api.py` run the API in-process:

- A booking by an unknown user returns 404.
- Cancelling a booking twice returns 200 both times.
- A late repeated cancel does not free a seat that was booked again.
- Cancelling an unknown booking returns 404.
- A blank user name returns 422.

**Result:** 5 out of 5 tests passed.

## 4. Node Failure and Recovery Test

The three-node CockroachDB cluster was tested by stopping one node while the application was running.

**During the failure:**
- Node 1 was stopped.
- Nodes 2 and 3 remained running.
- The API health endpoint continued returning a successful database status.
- The GET /events endpoint continued returning event data.

**After recovery:**
- Node 1 was restarted.
- All three nodes returned to the UP state.

**Result:** The application continued serving health checks and read requests during the tested node failure.

Evidence: `results/failover_results.txt`

### Writes During Node Failure

Two more runs took roach3 down while writes were running: one with `docker compose kill` (SIGKILL, like a crash; exit code 137) and one with a graceful `docker compose stop`.

- `tests/failover_demo.py` sent one idempotent write every 0.5 s: 287 of 287 succeeded in the kill run and 271 of 271 in the stop run, with no duplicates (rows = distinct requests in both).
- roach3 was one of the nodes the demo was connected to. Its connection was replaced through HAProxy, and the next write went to another node.
- In the stop run, one write had an unknown outcome (`StatementCompletionUnknown`). It was retried, and the idempotency key prevented a duplicate. The demo needed no retries in the kill run.
- 500 HTTP requests (including `POST /bookings`) sent to the API while roach3 was down all succeeded, in both runs.
- roach3 rejoined automatically after it was started again.

Evidence: `results/failover_write_results.txt`

## 5. HTTP Load Testing

The GET /events endpoint was tested using concurrent HTTP requests.

| Metric | Test 1 | Test 2 | Test 3 |
|---|---:|---:|---:|
| Requests | 100 | 100 | 500 |
| Concurrent Workers | 20 | 20 | 50 |
| Successful | 100 | 100 | 500 |
| Failed | 0 | 0 | 0 |
| Throughput (req/sec) | 191.38 | 228.81 | 245.62 |
| Average Response (ms) | 91.51 | 78.95 | 180.61 |
| Maximum Response (ms) | 244.06 | 104.55 | 425.76 |

**Result:** All 700 GET requests completed successfully across the three tests.

**Note:** These are read-only HTTP load tests and do not represent booking write throughput.

Evidence: `results/load_test_results.txt`

### Mixed Read/Write Load Test

`tests/load_test.py` sent about 70% reads and 30% `POST /bookings`, and read each node's SQL query counter before and after the run.

| Metric | Test 1 | Test 2 |
|---|---:|---:|
| Requests | 1000 | 3000 |
| Concurrent Workers | 50 | 100 |
| Successful | 1000 | 3000 |
| Throughput (req/sec) | 167.3 | 111.8 |
| SQL queries on node 1 / 2 / 3 | 33.9% / 35.6% / 30.5% | 33.1% / 34.9% / 32.0% |
| Serialization retries (all succeeded) | 100 | 357 |

**Result:** All requests succeeded, and all three nodes handled a similar share of the SQL queries.

Evidence: `results/load_test_mixed_results.txt`

## 6. Concurrent HTTP Booking Test

Five concurrent HTTP booking requests attempted to reserve the same seat (A5).

| Result | Count |
|---|---:|
| Successful bookings | 1 |
| Conflict responses | 4 |
| Total requests | 5 |
| Total execution time | 3.016 seconds |

The seat status was verified as BOOKED after the test, while seats A6–A9 remained AVAILABLE.

**Result:** Only one request successfully booked the seat. No double booking occurred.

Evidence: `results/booking_http_results.txt`

## 7. Cluster Monitoring

HAProxy monitoring showed all three CockroachDB nodes in the UP state.

CockroachDB Console showed:
- 3 live nodes.
- 0 suspect nodes.
- 0 draining nodes.
- 0 dead nodes.
- 67 total ranges.
- 0 under-replicated ranges.
- 0 unavailable ranges.

The HAProxy session counters were relatively close across the three nodes during the observed period.

**Note:** HAProxy counters provide connection-level monitoring and do not independently prove equal SQL query execution across all database nodes.

## 8. Evidence Files

Automated test results:

- `docs/results/concurrency_results.txt`
- `docs/results/idempotency_results.txt`
- `docs/results/retry_results.txt`
- `docs/results/load_test_results.txt`
- `docs/results/failover_results.txt`
- `docs/results/failover_write_results.txt`
- `docs/results/load_test_mixed_results.txt`
- `docs/results/booking_http_results.txt`

Cluster screenshots (from the cluster test on Dec 6, which stopped roach3; see `cluster-setup.md` for its timeline):

- `docs/screenshots/01-admin-ui-3-nodes-live.png`
- `docs/screenshots/02-haproxy-3-servers-up.png`
- `docs/screenshots/03-sql-insert-while-node3-down.png`
- `docs/screenshots/04-admin-ui-node3-suspect.png`
- `docs/screenshots/05-haproxy-node3-maint.png`
- `docs/screenshots/06-admin-ui-node3-dead.png`
- `docs/screenshots/07-admin-ui-node3-live-again.png`
- `docs/screenshots/08-haproxy-node3-up-again.png`
- `docs/screenshots/09-node-status-recovered.png`

---

## 9. Conclusion

The testing process verified concurrent booking protection, idempotent request handling, transaction retry behavior, node failure recovery for both reads and writes, and HTTP performance under a mixed read/write load spread across all three nodes.

All automated tests executed for concurrency, idempotency, retry, and the API error handling (`tests/test_api.py`) passed successfully.

The system also successfully handled concurrent attempts to book the same seat without double booking.

The results and screenshots are included as supporting evidence for the project.