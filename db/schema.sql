-- Ticket Booking System
-- Database schema for CockroachDB v23.1
-- Connect to the ticket_booking database before executing this file.

CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name STRING NOT NULL,
    email STRING NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT users_email_not_empty CHECK (length(trim(email)) > 0),
    CONSTRAINT users_name_not_empty CHECK (length(trim(full_name)) > 0)
);

CREATE TABLE IF NOT EXISTS events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title STRING NOT NULL,
    event_date TIMESTAMPTZ NOT NULL,
    venue STRING NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT events_title_not_empty CHECK (length(trim(title)) > 0),
    CONSTRAINT events_venue_not_empty CHECK (length(trim(venue)) > 0)
);

CREATE TABLE IF NOT EXISTS seats (
    seat_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id UUID NOT NULL,
    seat_number STRING NOT NULL,
    status STRING NOT NULL DEFAULT 'AVAILABLE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT seats_event_fk
        FOREIGN KEY (event_id) REFERENCES events (event_id),
    CONSTRAINT seats_status_check
        CHECK (status IN ('AVAILABLE', 'BOOKED')),
    CONSTRAINT seats_number_not_empty
        CHECK (length(trim(seat_number)) > 0),

    -- Needed by the composite foreign key from bookings.
    CONSTRAINT seats_event_seat_unique UNIQUE (event_id, seat_id),
    CONSTRAINT seats_event_number_unique UNIQUE (event_id, seat_number)
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    event_id UUID NOT NULL,
    seat_id UUID NOT NULL,
    status STRING NOT NULL DEFAULT 'CONFIRMED',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    cancelled_at TIMESTAMPTZ NULL,

    CONSTRAINT bookings_user_fk
        FOREIGN KEY (user_id) REFERENCES users (user_id),

    -- This ensures that the selected seat belongs to the stated event.
    CONSTRAINT bookings_event_seat_fk
        FOREIGN KEY (event_id, seat_id)
        REFERENCES seats (event_id, seat_id),

    CONSTRAINT bookings_status_check
        CHECK (status IN ('CONFIRMED', 'CANCELLED')),

    CONSTRAINT bookings_cancel_time_check
        CHECK (
            (status = 'CONFIRMED' AND cancelled_at IS NULL)
            OR
            (status = 'CANCELLED' AND cancelled_at IS NOT NULL)
        )
);

-- A seat may have many historical cancelled bookings, but only one
-- currently confirmed booking.
CREATE UNIQUE INDEX IF NOT EXISTS one_confirmed_booking_per_seat
    ON bookings (seat_id)
    WHERE status = 'CONFIRMED';

CREATE INDEX IF NOT EXISTS bookings_by_user
    ON bookings (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS bookings_by_event
    ON bookings (event_id, created_at DESC);

CREATE INDEX IF NOT EXISTS seats_by_event_status
    ON seats (event_id, status);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    user_id UUID NOT NULL,
    idempotency_key STRING NOT NULL,
    request_hash STRING NOT NULL,
    response JSONB NULL,
    booking_id UUID NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT idempotency_user_fk
        FOREIGN KEY (user_id) REFERENCES users (user_id),

    CONSTRAINT idempotency_booking_fk
        FOREIGN KEY (booking_id) REFERENCES bookings (booking_id),

    CONSTRAINT idempotency_key_pk
        PRIMARY KEY (user_id, idempotency_key),

    CONSTRAINT idempotency_key_not_empty
        CHECK (length(trim(idempotency_key)) > 0),

    CONSTRAINT idempotency_hash_not_empty
        CHECK (length(trim(request_hash)) > 0)
);

-- End of schema.

