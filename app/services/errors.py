"""Business errors. The API layer turns each one into an HTTP status code.

These are NOT in db.RETRYABLE, so run_transaction() will not retry them:
it rolls the transaction back and re-raises them immediately.
"""


class AppError(Exception):
    status_code = 400

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class NotFound(AppError):
    status_code = 404


class Conflict(AppError):
    status_code = 409


class SeatUnavailable(Conflict):
    """The seat is already booked (or not bookable)."""


class AlreadyExists(Conflict):
    """Duplicate unique value (e.g. e-mail already registered)."""


class BookingNotActive(Conflict):
    """Booking was already cancelled."""
