"""REST API (FastAPI). Run from inside the app/ folder:

    uvicorn api:app --reload --port 8000

Interactive docs (try every endpoint from the browser): http://localhost:8000/docs
"""
from contextlib import asynccontextmanager
from datetime import datetime
from typing import List, Optional
from uuid import UUID

import psycopg
from fastapi import FastAPI, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import db
from services import booking_service, event_service, user_service
from services.errors import AppError


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.open_pool()      # connect to the cluster (through HAProxy) on startup
    yield
    db.close_pool()     # close connections on shutdown


app = FastAPI(title="Distributed Ticket Booking", lifespan=lifespan)


# ---------- error handling ----------
@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.message})


@app.exception_handler(psycopg.Error)
async def db_error_handler(request: Request, exc: psycopg.Error):
    # Reached only when db.run_transaction() ran out of retries (cluster down).
    return JSONResponse(status_code=503, content={"error": "database unavailable, try again"})


# ---------- request bodies ----------
class UserIn(BaseModel):
    name: str = Field(min_length=1)
    email: str = Field(min_length=3)


class EventIn(BaseModel):
    title: str = Field(min_length=1)
    event_date: datetime
    venue: str = Field(min_length=1)
    seat_count: int = Field(default=0, ge=0, le=10000)  # auto-create seats 1..N


class SeatsIn(BaseModel):
    seat_numbers: List[str] = Field(min_length=1)


class BookingIn(BaseModel):
    user_id: UUID
    seat_id: UUID


# ---------- routes ----------
@app.get("/health")
def health():
    return db.run_transaction(lambda c: {"status": "ok", "db": c.execute("SELECT 1").fetchone()[0] == 1})


# users
@app.post("/users", status_code=201)
def create_user(body: UserIn):
    return db.run_transaction(lambda c: user_service.create_user(c, body.name, body.email))


@app.get("/users/{user_id}")
def get_user(user_id: UUID):
    return db.run_transaction(lambda c: user_service.get_user(c, user_id))


@app.get("/users/{user_id}/bookings")
def user_bookings(user_id: UUID):
    return db.run_transaction(lambda c: booking_service.list_user_bookings(c, user_id))


# events & seats
@app.post("/events", status_code=201)
def create_event(body: EventIn):
    return db.run_transaction(
        lambda c: event_service.create_event(c, body.title, body.event_date, body.venue, body.seat_count)
    )


@app.get("/events")
def list_events():
    return db.run_transaction(event_service.list_events)


@app.get("/events/{event_id}")
def get_event(event_id: UUID):
    return db.run_transaction(lambda c: event_service.get_event(c, event_id))


@app.post("/events/{event_id}/seats", status_code=201)
def add_seats(event_id: UUID, body: SeatsIn):
    return db.run_transaction(lambda c: event_service.add_seats(c, event_id, body.seat_numbers))


@app.get("/events/{event_id}/seats")
def list_seats(event_id: UUID, status: Optional[str] = Query(None, pattern="^(available|booked)$")):
    return db.run_transaction(lambda c: event_service.list_seats(c, event_id, status))


# bookings
@app.post("/bookings", status_code=201)
def create_booking(body: BookingIn, idempotency_key: Optional[str] = Header(None)):
    # idempotency_key is read from the "Idempotency-Key" header and handed to the
    # service; Member 4 implements the actual de-duplication.
    return db.run_transaction(
        lambda c: booking_service.create_booking(c, body.user_id, body.seat_id, idempotency_key)
    )


@app.get("/bookings/{booking_id}")
def get_booking(booking_id: UUID):
    return db.run_transaction(lambda c: booking_service.get_booking(c, booking_id))


@app.delete("/bookings/{booking_id}")
def cancel_booking(booking_id: UUID):
    return db.run_transaction(lambda c: booking_service.cancel_booking(c, booking_id))
