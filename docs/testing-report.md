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

Evidence: `../tests/concurrency_results.txt`

## 2. Idempotency Tests

Five tests were performed to verify reliable request handling.

- Repeating the same request with the same key creates only one record.
- Reusing the same key with a different request body is rejected.
- Different keys create separate records.
- The same key used by different users is handled independently.
- Ten parallel requests with the same key create only one record.

**Result:** 5 out of 5 tests passed.

Evidence: `../tests/idempotency_results.txt`

## 3. Transaction Retry Tests

Three unit tests verified the retry mechanism:

- Successful retry after serialization failures.
- Giving up after reaching the maximum retry limit.
- Avoiding retries for unrelated errors.

**Result:** 3 out of 3 tests passed.

Evidence: `../tests/retry_results.txt`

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

**Note:** Booking write operations during the node outage were not verified.

Evidence: `../tests/failover_results.txt`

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

Evidence: `../tests/load_test_results.txt`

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

Evidence: `../tests/booking_http_results.txt`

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

- `tests/concurrency_results.txt`
- `tests/idempotency_results.txt`
- `tests/retry_results.txt`
- `tests/load_test_results.txt`
- `tests/failover_results.txt`
- `tests/booking_http_results.txt`

Cluster screenshots:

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

The testing process verified concurrent booking protection, idempotent request handling, transaction retry behavior, node failure recovery for read operations, and HTTP read performance.

All automated tests executed for concurrency, idempotency, and retry passed successfully.

The system also successfully handled concurrent attempts to book the same seat without double booking.

The results and screenshots are included as supporting evidence for the project.