
# app/reliability/idempotency.py
#
# Works with the team schema (db/schema.sql):
#   idempotency_keys(user_id, idempotency_key, request_hash, response, booking_id, created_at)
#   PRIMARY KEY (user_id, idempotency_key) -> a key is unique PER USER.

import hashlib
import json

from psycopg.types.json import Jsonb

from .retry import run_transaction


class MissingIdempotencyKey(ValueError):
    """The client did not send an Idempotency-Key."""


class IdempotencyKeyReused(Exception):
    """Same (user, key) was used with a different request body."""


def hash_request(payload: dict) -> str:
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def execute_idempotent(pool, user_id, key, payload, handler, **retry_kwargs):
    """
    user_id : the user making the request.
    key     : the Idempotency-Key sent by the client.
    payload : request data, used to detect key reuse with a different body.
    handler : function handler(conn) that performs the real operation.

    Returns:
        {
            "replayed": bool,
            "response": dict
        }
    """

    if not key:
        raise MissingIdempotencyKey("Idempotency-Key is required")

    req_hash = hash_request(payload)

    def op(conn):

        # Check whether this is the first request with this user/key.
        row = conn.execute(
            """
            INSERT INTO idempotency_keys
                (user_id, idempotency_key, request_hash)
            VALUES (%s::UUID, %s, %s)
            ON CONFLICT (user_id, idempotency_key) DO NOTHING
            RETURNING idempotency_key
            """,
            (user_id, key, req_hash),
        ).fetchone()

        if row is None:
            # The key already exists: retrieve the saved response.
            saved = conn.execute(
                """
                SELECT request_hash, response
                FROM idempotency_keys
                WHERE user_id = %s::UUID
                  AND idempotency_key = %s
                """,
                (user_id, key),
            ).fetchone()

            if saved is None:
                raise RuntimeError("idempotency row vanished")

            if saved[0] != req_hash:
                raise IdempotencyKeyReused(
                    "same key, different request body"
                )

            return {
                "replayed": True,
                "response": saved[1],
            }

        # First request: perform the actual booking.
        result = handler(conn)

        # Convert UUIDs and datetime values into JSON-compatible values.
        json_result = json.loads(
            json.dumps(result, default=str)
        )

        # Save the response and booking ID in the same transaction.
        conn.execute(
            """
            UPDATE idempotency_keys
            SET response = %s,
                booking_id = %s::UUID
            WHERE user_id = %s::UUID
              AND idempotency_key = %s
            """,
            (
                Jsonb(json_result),
                result.get("booking_id"),
                user_id,
                key,
            ),
        )

        return {
            "replayed": False,
            "response": result,
        }

    return run_transaction(pool, op, **retry_kwargs)
