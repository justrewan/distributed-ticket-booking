# Backend

REST API built with FastAPI + psycopg 3, talking to CockroachDB through HAProxy.

## Run

```bash
# 1) start the cluster (from the repo root)
docker compose up -d

# 2) create the tables from Member 1's schema
docker compose exec roach1 ./cockroach sql --insecure -e "CREATE DATABASE IF NOT EXISTS ticket_booking;"
Get-Content db/schema.sql | docker compose exec -T roach1 ./cockroach sql --insecure --database=ticket_booking
Get-Content db/seed.sql | docker compose exec -T roach1 ./cockroach sql --insecure --database=ticket_booking

# 3) install and run the API
cd app
pip install -r requirements.txt
uvicorn api:app --reload --port 8000
```

Open http://localhost:8000/docs to try every endpoint from the browser.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | /health | API + DB check |
| POST | /users | create user `{name, email}` |
| GET | /users/{id} | get user |
| GET | /users/{id}/bookings | user's bookings |
| POST | /events | create event `{title, event_date, venue, seat_count}` (seats 1..N auto-created) |
| GET | /events | list events |
| GET | /events/{id} | one event |
| POST | /events/{id}/seats | add seats `{seat_numbers: [...]}` |
| GET | /events/{id}/seats?status=available | list seats |
| POST | /bookings | book a seat `{user_id, seat_id}` (requires an `Idempotency-Key` header) |
| GET | /bookings/{id} | one booking |
| DELETE | /bookings/{id} | cancel booking (frees the seat; cancelling again returns the same booking) |
| GET | /reliability/retry-stats | retry counters |

Errors: 400 missing Idempotency-Key, 404 not found, 409 conflict (seat already booked /
duplicate email / same Idempotency-Key with a different body / other constraint violation),
422 invalid input (including blank names that fail a CHECK constraint), 503 database unavailable.

## Tables and columns the backend expects (must match db/schema.sql)

- `users(user_id, full_name, email UNIQUE)`
- `events(event_id, title, event_date, venue)`
- `seats(event_id, seat_id, seat_number, status 'AVAILABLE'|'BOOKED', UNIQUE(event_id, seat_number))`
- `bookings(booking_id, user_id, event_id, seat_id, status 'CONFIRMED'|'CANCELLED', created_at, cancelled_at)`

IDs are UUIDs with `DEFAULT gen_random_uuid()`; `created_at` defaults to `now()`.
Recommended: a unique partial index on `bookings(seat_id) WHERE status = 'CONFIRMED'` as a DB-level safety net.

## Code layout

- `db.py` – connection pool + `run_transaction()` (retries via `reliability/retry.py`)
- `api.py` – routes and error mapping
- `services/` – business logic; each function takes `conn` and runs inside `run_transaction`
