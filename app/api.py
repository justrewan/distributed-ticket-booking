
"""REST API (FastAPI). Run from inside the app/ folder:

    uvicorn api:app --reload --port 8000

Interactive docs: http://localhost:8000/docs
"""

from contextlib import asynccontextmanager
from datetime import datetime
from typing import List, Optional
from uuid import UUID

import psycopg
from fastapi import FastAPI, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import db
from services import booking_service, event_service, user_service
from services.errors import AppError

from reliability.idempotency import (
    execute_idempotent,
    MissingIdempotencyKey,
    IdempotencyKeyReused,
)

# Retry statistics
from reliability.retry import stats


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.open_pool()
    yield
    db.close_pool()


app = FastAPI(title="Distributed Ticket Booking", lifespan=lifespan)


# ---------- error handling ----------

@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.message},
    )


@app.exception_handler(psycopg.errors.IntegrityError)
async def integrity_error_handler(request: Request, exc: psycopg.errors.IntegrityError):
    # Constraint violations are bad requests, not outages.
    if isinstance(exc, (psycopg.errors.CheckViolation, psycopg.errors.NotNullViolation)):
        return JSONResponse(status_code=422, content={"error": "invalid data"})
    return JSONResponse(
        status_code=409,
        content={"error": "request conflicts with existing data"},
    )


@app.exception_handler(psycopg.Error)
async def db_error_handler(request: Request, exc: psycopg.Error):
    return JSONResponse(
        status_code=503,
        content={"error": "database unavailable, try again"},
    )


@app.exception_handler(MissingIdempotencyKey)
async def missing_idempotency_handler(
    request: Request, exc: MissingIdempotencyKey
):
    return JSONResponse(
        status_code=400,
        content={"error": str(exc)},
    )


@app.exception_handler(IdempotencyKeyReused)
async def idempotency_reused_handler(
    request: Request, exc: IdempotencyKeyReused
):
    return JSONResponse(
        status_code=409,
        content={"error": str(exc)},
    )


# ---------- request bodies ----------

class UserIn(BaseModel):
    name: str = Field(min_length=1)
    email: str = Field(min_length=3)


class EventIn(BaseModel):
    title: str = Field(min_length=1)
    event_date: datetime
    venue: str = Field(min_length=1)
    seat_count: int = Field(default=0, ge=0, le=10000)


class SeatsIn(BaseModel):
    seat_numbers: List[str] = Field(min_length=1)


class BookingIn(BaseModel):
    user_id: UUID
    seat_id: UUID


# ---------- routes ----------

@app.get("/health")
def health():
    return db.run_transaction(
        lambda c: {
            "status": "ok",
            "db": c.execute("SELECT 1").fetchone()[0] == 1,
        }
    )


# Reliability: retry statistics

@app.get("/reliability/retry-stats")
def get_retry_stats():
    return stats.as_dict()


# users

@app.post("/users", status_code=201)
def create_user(body: UserIn):
    return db.run_transaction(
        lambda c: user_service.create_user(c, body.name, body.email)
    )


@app.get("/users/{user_id}")
def get_user(user_id: UUID):
    return db.run_transaction(
        lambda c: user_service.get_user(c, user_id)
    )


@app.get("/users/{user_id}/bookings")
def user_bookings(user_id: UUID):
    return db.run_transaction(
        lambda c: booking_service.list_user_bookings(c, user_id)
    )


# events & seats

@app.post("/events", status_code=201)
def create_event(body: EventIn):
    return db.run_transaction(
        lambda c: event_service.create_event(
            c, body.title, body.event_date, body.venue, body.seat_count
        )
    )


@app.get("/events")
def list_events():
    return db.run_transaction(event_service.list_events)


@app.get("/events/{event_id}")
def get_event(event_id: UUID):
    return db.run_transaction(
        lambda c: event_service.get_event(c, event_id)
    )


@app.post("/events/{event_id}/seats", status_code=201)
def add_seats(event_id: UUID, body: SeatsIn):
    return db.run_transaction(
        lambda c: event_service.add_seats(c, event_id, body.seat_numbers)
    )


@app.get("/events/{event_id}/seats")
def list_seats(
    event_id: UUID,
    status: Optional[str] = Query(
        None, pattern="^(available|booked)$"
    ),
):
    return db.run_transaction(
        lambda c: event_service.list_seats(c, event_id, status)
    )


# bookings

@app.post("/bookings", status_code=201)
def create_booking(
    body: BookingIn,
    response: Response,
    idempotency_key: Optional[str] = Header(None),
):
    payload = body.model_dump(mode="json")

    # Check the user first: the idempotency key row has a foreign key to
    # users, so an unknown user would otherwise fail as a DB error.
    db.run_transaction(lambda c: user_service.get_user(c, body.user_id))

    result = execute_idempotent(
        db.pool,
        body.user_id,
        idempotency_key,
        payload,
        lambda conn: booking_service.create_booking(
            conn,
            body.user_id,
            body.seat_id,
            idempotency_key,
        ),
    )

    response.headers["Idempotency-Replayed"] = str(
        result["replayed"]
    ).lower()

    return result["response"]


@app.get("/bookings/{booking_id}")
def get_booking(booking_id: UUID):
    return db.run_transaction(
        lambda c: booking_service.get_booking(c, booking_id)
    )


@app.delete("/bookings/{booking_id}")
def cancel_booking(booking_id: UUID):
    return db.run_transaction(
        lambda c: booking_service.cancel_booking(c, booking_id)
    )
