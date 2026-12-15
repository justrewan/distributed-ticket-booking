# Runs the FastAPI app in-process against the REAL team schema (no server needed).
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# api.py uses imports relative to the app/ folder
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import api  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(api.app) as c:
        yield c


def new_user(client):
    r = client.post("/users", json={"name": "API Test",
                                    "email": f"{uuid.uuid4().hex}@example.com"})
    assert r.status_code == 201
    return r.json()["user_id"]


def new_seat(client):
    r = client.post("/events", json={"title": "API Test", "venue": "Hall",
                                     "event_date": "2027-01-01T20:00:00Z",
                                     "seat_count": 1})
    assert r.status_code == 201
    return client.get(f"/events/{r.json()['event_id']}/seats").json()[0]


def book(client, user_id, seat_id):
    return client.post("/bookings", json={"user_id": user_id, "seat_id": seat_id},
                       headers={"Idempotency-Key": str(uuid.uuid4())})


def seat_status(client, seat):
    seats = client.get(f"/events/{seat['event_id']}/seats").json()
    return next(s["status"] for s in seats if s["seat_id"] == seat["seat_id"])


def test_booking_for_unknown_user_returns_404(client):
    r = book(client, str(uuid.uuid4()), new_seat(client)["seat_id"])
    assert r.status_code == 404


def test_cancelling_twice_returns_200_both_times(client):
    seat = new_seat(client)
    booking_id = book(client, new_user(client), seat["seat_id"]).json()["booking_id"]

    first = client.delete(f"/bookings/{booking_id}")
    second = client.delete(f"/bookings/{booking_id}")

    assert first.status_code == second.status_code == 200
    assert second.json()["status"] == "CANCELLED"
    assert seat_status(client, seat) == "AVAILABLE"


def test_repeated_cancel_does_not_free_a_rebooked_seat(client):
    seat = new_seat(client)
    old = book(client, new_user(client), seat["seat_id"]).json()["booking_id"]
    client.delete(f"/bookings/{old}")
    assert book(client, new_user(client), seat["seat_id"]).status_code == 201

    # a late retry of the first cancel must not touch the new booking's seat
    assert client.delete(f"/bookings/{old}").status_code == 200
    assert seat_status(client, seat) == "BOOKED"


def test_cancel_unknown_booking_returns_404(client):
    assert client.delete(f"/bookings/{uuid.uuid4()}").status_code == 404


def test_blank_name_returns_422(client):
    r = client.post("/users", json={"name": "   ", "email": f"{uuid.uuid4().hex}@example.com"})
    assert r.status_code == 422
