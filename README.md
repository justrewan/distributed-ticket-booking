# Distributed Ticket Booking System

A distributed ticket booking system built using **CockroachDB**, **FastAPI**, and **HAProxy**. The project demonstrates distributed database concepts, transaction reliability, fault tolerance, and concurrent booking handling.

## 1. Project Overview

The system allows users to retrieve events, view available seats, create bookings, and manage their reservations.

The main objective is to build a reliable application backed by a distributed database cluster and demonstrate how it handles concurrent requests, transaction failures, and node failures.

## 2. Main Features

- Event and seat management.
- Ticket booking through REST APIs.
- Prevention of double booking.
- Transaction retry mechanism for serialization failures.
- Idempotency support to prevent duplicate operations.
- Database connection routing through HAProxy.
- Three-node CockroachDB cluster.
- Concurrent booking tests.
- Load and performance testing.
- Node failure and recovery testing.

## 3. System Architecture

The project consists of the following components:

- **FastAPI:** Provides the backend REST API.
- **CockroachDB:** Distributed SQL database.
- **Three Database Nodes:** Participate in the distributed database cluster.
- **HAProxy:** Routes database connections to available nodes.
- **Docker Compose:** Manages the database cluster and supporting services.
- **Python:** Implements the backend and automated tests.

### Architecture Overview

```text
             Client
               |
               v
         FastAPI Backend
               |
               v
            HAProxy
               |
       -------------------
       |        |        |
       v        v        v
     Node 1   Node 2   Node 3
       \        |        /
        CockroachDB Cluster
```

## 4. Database Design

The database contains five main tables:

| Table | Description |
|---|---|
| users | Stores user information |
| events | Stores event details |
| seats | Stores event seats and their availability |
| bookings | Stores booking records |
| idempotency_keys | Stores idempotency keys and previous responses |

### Database Files

- `db/schema.sql` – Database schema.
- `db/erd.png` – Entity Relationship Diagram.

The database uses primary keys, foreign keys, unique constraints, check constraints, and indexes to maintain data consistency and enforce booking rules.

## 5. Technologies Used

- Python
- FastAPI
- CockroachDB v23.1
- PostgreSQL-compatible SQL
- HAProxy
- Docker & Docker Compose
- Psycopg 3
- Pytest

## 6. Project Setup and Installation

### Prerequisites

- Docker Desktop
- Python
- Git

### Step 1: Clone the Repository

```bash
git clone https://github.com/justrewan/distributed-ticket-booking
cd distributed-ticket-booking
```

### Step 2: Start the Distributed Database Cluster

```bash
docker compose up -d
```

Check the running services:

```bash
docker compose ps
```

The cluster consists of three CockroachDB nodes and an HAProxy service.

### Step 3: Create the Database

Create the `ticket_booking` database, then load the schema and the sample data.

PowerShell:

```powershell
docker compose exec roach1 ./cockroach sql --insecure -e "CREATE DATABASE IF NOT EXISTS ticket_booking;"
Get-Content db/schema.sql | docker compose exec -T roach1 ./cockroach sql --insecure --database=ticket_booking
Get-Content db/seed.sql | docker compose exec -T roach1 ./cockroach sql --insecure --database=ticket_booking
```

Bash:

```bash
docker compose exec roach1 ./cockroach sql --insecure -e "CREATE DATABASE IF NOT EXISTS ticket_booking;"
docker compose exec -T roach1 ./cockroach sql --insecure --database=ticket_booking < db/schema.sql
docker compose exec -T roach1 ./cockroach sql --insecure --database=ticket_booking < db/seed.sql
```

### Step 4: Install Dependencies and Start the Backend

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r app/requirements.txt
cd app
uvicorn api:app --port 8000
```

The API connects to `postgresql://root@localhost:26257/ticket_booking?sslmode=disable` (HAProxy) by default. Set `DATABASE_URL` to use a different address.

### Step 5: Run the Tests

Open a second terminal in the project root (the API from Step 4 keeps running in the first), activate the virtual environment again, and run:

```bash
pytest tests -v
python tests/load_test.py --requests 1000 --workers 50   # needs the API running
python -m tests.failover_demo                             # Ctrl+C to stop
```

### Step 6: Access the API Documentation

Open the interactive Swagger documentation:

http://127.0.0.1:8000/docs

### Step 7: Access Monitoring Interfaces

| Service | URL |
|---|---|
| CockroachDB Node 1 | http://localhost:8080 |
| CockroachDB Node 2 | http://localhost:8081 |
| CockroachDB Node 3 | http://localhost:8082 |
| HAProxy Statistics | http://localhost:8404 |
| FastAPI Swagger | http://127.0.0.1:8000/docs |

## 7. API Overview

The backend provides REST endpoints for managing events, seats, and bookings.

Main operations include:

- `GET /health` – Check backend and database connectivity.
- `GET /events` – Retrieve available events.
- `GET /events/{event_id}` – Retrieve event details.
- `GET /events/{event_id}/seats` – Retrieve event seats.
- `POST /bookings` – Create a booking.
- `GET /bookings/{booking_id}` – Retrieve booking details.
- `GET /users/{user_id}/bookings` – Retrieve a user's bookings.
- `DELETE /bookings/{booking_id}` – Cancel a booking. Cancelling an already-cancelled booking returns it again, so repeated cancels are safe.

For the complete request parameters, response formats, and available endpoints, refer to the Swagger documentation.

## 8. Reliability and Fault Tolerance

### Transaction Retry

Every API route runs its transaction through one retry helper (`app/reliability/retry.py`). It retries serialization failures (SQLSTATE 40001) and connection errors with a limited number of attempts and exponential backoff with jitter. Retry counts are available at `GET /reliability/retry-stats`.

### Idempotency

The booking API requires an `Idempotency-Key` header.

- Repeating the same request with the same key returns the previously stored response.
- Reusing the same key with a different request body is rejected.
- Missing idempotency keys are rejected.

### Preventing Double Booking

The booking process uses database transactions and database constraints to prevent multiple confirmed bookings for the same seat.

### Node Failure and Recovery

The system was tested by killing one database node (`docker compose kill`, like a crash) while the application was running, and in an earlier run by stopping it gracefully.

The application continued handling both reads and booking writes through the remaining nodes. When the node behind one of the app's connections died, the connection pool replaced it through HAProxy. In the graceful-stop run, a write whose outcome was unknown was retried without creating a duplicate (thanks to the idempotency key). The node was restarted and rejoined the cluster.

Evidence: `docs/results/failover_results.txt` (reads) and `docs/results/failover_write_results.txt` (writes).

## 9. Testing and Performance

Automated tests were implemented using Pytest.

### Concurrent Booking Tests

| Scenario | Result |
|---|---|
| 20 users attempting to book the same seat | 1 successful booking, 19 rejected |
| Same booking request repeated 10 times | One booking |
| 20 users competing for 5 seats | 5 successful bookings, 15 rejected |

**Result:** 3 concurrency tests passed.

### Idempotency Tests

The idempotency test suite verified duplicate request handling, key reuse with a different request body, separate keys and users, and ten parallel requests with one key.

**Result:** 5 tests passed.

### Retry Tests

The retry test suite verified retry behavior after serialization failures, maximum retry handling, and non-retryable errors.

**Result:** 3 tests passed.

### API Tests

`tests/test_api.py` runs the API in-process and checks: 404 for a booking by an unknown user, 200 for a repeated cancel, a late repeated cancel not freeing a re-booked seat, 404 for an unknown booking, and 422 for a blank name.

**Result:** 5 tests passed.

### Load Testing

Mixed read/write load test (`tests/load_test.py`): about 70% reads and 30% `POST /bookings`.

| Requests | Concurrent Workers | Successful Requests | Throughput | SQL queries per node (1 / 2 / 3) |
|---:|---:|---:|---:|---|
| 1000 | 50 | 1000 | 167.3 req/sec | 33.9% / 35.6% / 30.5% |
| 3000 | 100 | 3000 | 111.8 req/sec | 33.1% / 34.9% / 32.0% |

All three nodes handled a similar share of the queries. Serialization retries happened under concurrent writes and all succeeded (0 gave up). Evidence: `docs/results/load_test_mixed_results.txt`.

Earlier read-only `GET /events` load tests:

| Requests | Concurrent Workers | Successful Requests | Throughput |
|---:|---:|---:|---:|
| 100 | 20 | 100 | 191.38 req/sec |
| 100 | 20 | 100 | 228.81 req/sec |
| 500 | 50 | 500 | 245.62 req/sec |

A total of 700 read requests succeeded across the three runs.

### Concurrent HTTP Booking Test

Five simultaneous HTTP booking requests attempted to reserve the same seat.

- Successful bookings: 1
- Rejected requests: 4
- Final seat status: BOOKED

### Cluster Monitoring

The cluster monitoring results showed:

- 3 live database nodes.
- 0 under-replicated ranges.
- 0 unavailable ranges.
- 67 total ranges at the time of observation.

**Note:** All tests ran on one machine with Docker, so the numbers show relative behaviour, not production throughput.

## 10. Project Structure

```text
distributed-ticket-booking/
│
├── app/
│   ├── api.py                  REST routes and error mapping
│   ├── db.py                   connection pool + run_transaction()
│   ├── requirements.txt
│   ├── services/               business logic (users, events, bookings)
│   └── reliability/
│       ├── retry.py            retry on serialization/connection errors
│       ├── idempotency.py      Idempotency-Key handling
│       └── failover.py         connection pool used by the tests
│
├── db/
│   ├── schema.sql
│   ├── seed.sql
│   └── erd.png
│
├── docs/
│   ├── cluster-setup.md
│   ├── testing-report.md
│   ├── results/                recorded test output
│   └── screenshots/
│
├── haproxy/
│   └── haproxy.cfg
│
├── tests/
│   ├── test_api.py
│   ├── test_booking_concurrency.py
│   ├── test_idempotency.py
│   ├── test_retry.py
│   ├── load_test.py
│   └── failover_demo.py
│
└── docker-compose.yml
```

## 11. Team Members

| Name | Responsibility |
|---|---|
| Kenzie Amgad Fahmy | Database Architect |
| Rewan Mahmoud Mohamed | Distributed DB |
| Shehab Tharwat | Backend |
| Shahd Mohamed Nasr | Transaction & Reliability |
| Samaa Shaban | Testing and Performance |
| Mohamed Hesham | Integration, GitHub & Report |

## 12. Conclusion

This project demonstrates the implementation of a distributed ticket booking system using CockroachDB and FastAPI.

It focuses on data consistency, concurrent transaction handling, idempotency, transaction retries, fault tolerance, and performance evaluation in a multi-node database environment.
