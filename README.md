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
git clone <https://github.com/justrewan/distributed-ticket-booking>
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

### Step 3: Start the Backend

Open a terminal and navigate to the application directory:

```bash
cd app
```

Activate the virtual environment if one has been created, then start the API:

```bash
uvicorn api:app --reload --port 8000
```

### Step 4: Access the API Documentation

Open the interactive Swagger documentation:

http://127.0.0.1:8000/docs

### Step 5: Access Monitoring Interfaces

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
- `DELETE /bookings/{booking_id}` – Cancel a booking.

For the complete request parameters, response formats, and available endpoints, refer to the Swagger documentation.

## 8. Reliability and Fault Tolerance

### Transaction Retry

The system implements a retry mechanism to handle transaction serialization failures.

The retry mechanism uses a limited number of attempts and backoff between retries.

### Idempotency

The booking API requires an `Idempotency-Key` header.

- Repeating the same request with the same key returns the previously stored response.
- Reusing the same key with a different request body is rejected.
- Missing idempotency keys are rejected.

### Preventing Double Booking

The booking process uses database transactions and database constraints to prevent multiple confirmed bookings for the same seat.

### Node Failure and Recovery

The system was tested by stopping one database node while the application was running.

The application successfully continued handling read requests through the remaining cluster nodes. The stopped node was subsequently restarted and recovered.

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

The idempotency test suite verified duplicate request handling, key reuse with different request bodies, and required-key validation.

**Result:** 5 tests passed.

### Retry Tests

The retry test suite verified retry behavior after serialization failures, maximum retry handling, and non-retryable errors.

**Result:** 3 tests passed.

### Load Testing

Read-only `GET /events` load tests were performed.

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

**Note:** The load tests measured read-request performance. They were not a high-volume booking-write throughput benchmark. The node failure test verified continued read operations during the outage, not booking writes.

## 10. Project Structure

```text
distributed-ticket-booking/
│
├── app/
│   ├── api.py
│   └── reliability/
│       ├── retry.py
│       └── idempotency.py
│
├── db/
│   ├── schema.sql
│   └── erd.png
│
├── docs/
│   ├── cluster-setup.md
│   ├── testing-report.md
│   └── screenshots/
│
├── tests/
│   ├── test_booking_concurrency.py
│   ├── test_retry.py
│   ├── concurrency_results.txt
│   ├── retry_results.txt
│   ├── idempotency_results.txt
│   ├── load_test_results.txt
│   ├── failover_results.txt
│   └── booking_http_results.txt
│
└── docker-compose.yml
```

*The structure above highlights the main project files. Other application modules and configuration files may also exist.*

## 11. Team Members

| Name | Responsibility |
|---|---|
| [Kenzie Amgad Fahmy] | [Database Architect] |
| [Rewan Mahmoud Mohamed] | [Distributed DB] |
| [Shehab Tharwat] | [Backend] |
| [Shahd Mohamed Nasr] | [Transaction & Reliability] |
| [Samaa Shaban] | [Testing and Performance ]|
| [Mohamed Hisham] | [Integration, GitHub & Report]|

## 12. Conclusion

This project demonstrates the implementation of a distributed ticket booking system using CockroachDB and FastAPI.

It focuses on data consistency, concurrent transaction handling, idempotency, transaction retries, fault tolerance, and performance evaluation in a multi-node database environment.
