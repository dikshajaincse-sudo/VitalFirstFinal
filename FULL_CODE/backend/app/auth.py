import hashlib
import secrets
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import monotonic
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import text

from .errors import ApiError, conflict, missing

PASSWORDS = PasswordHasher()
DUMMY_HASH = PASSWORDS.hash(secrets.token_urlsafe(32))
SESSION_MINUTES = 60
TICKET_SECONDS = 30


def now():
    return datetime.now(UTC)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def valid_password(encoded, password):
    try:
        return PASSWORDS.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


class RateLimiter:
    def __init__(self):
        self.buckets = defaultdict(deque)
        self.lock = Lock()
        self.last_cleanup = 0

    def check(self, category, key, limit):
        stamp = monotonic()
        with self.lock:
            if stamp - self.last_cleanup >= 60:
                self.buckets = defaultdict(
                    deque,
                    {
                        key: hits
                        for key, hits in self.buckets.items()
                        if hits and hits[-1] > stamp - 60
                    },
                )
                self.last_cleanup = stamp
            hits = self.buckets[category, key]
            while hits and hits[0] <= stamp - 60:
                hits.popleft()
            if len(hits) >= limit:
                wait = max(1, int(hits[0] + 61 - stamp))
                raise ApiError(
                    429, "RATE_LIMITED", "Try again shortly.", headers={"Retry-After": str(wait)}
                )
            hits.append(stamp)


def invalid_session():
    return ApiError(401, "INVALID_SESSION", "Sign in to continue.")


class AuthService:
    def __init__(self, repository):
        self.repo = repository

    def login(self, login, password):
        user = self.repo.one("accounts", login_name=login)
        verified = valid_password(user["password_hash"] if user else DUMMY_HASH, password)
        if not user or not user["enabled"] or not verified:
            raise ApiError(401, "INVALID_CREDENTIALS", "Sign-in failed.")
        token = secrets.token_urlsafe(32)
        issued = now()
        expires = issued + timedelta(minutes=SESSION_MINUTES)
        self.repo.insert(
            "sessions",
            account_id=user["id"],
            secret_digest=digest(token),
            issued_at=issued,
            expires_at=expires,
        )
        return dict(
            denied=list(
                self.repo.connection.scalars(
                    text(
                        "SELECT permission FROM opd.role_permissions WHERE role_code=:role AND NOT allowed"
                    ),
                    {"role": user["role_code"]},
                )
            ),
            full_name=user["full_name"] or user["login_name"],
            session_token=token,
            role_code=user["role_code"],
            account_id=user["id"],
            expires_at=expires,
        )

    def authenticate(self, bearer):
        if not bearer or not bearer.startswith("Bearer "):
            raise invalid_session()
        return self._principal(self.repo.one("sessions", secret_digest=digest(bearer[7:])))

    def from_session(self, session_id):
        return self._principal(self.repo.one("sessions", id=session_id))

    def _principal(self, session):
        if not session or session["revoked_at"] or session["expires_at"] <= now():
            raise invalid_session()
        user = self.repo.one("accounts", id=session["account_id"], enabled=True)
        if not user:
            raise invalid_session()
        return user, session

    def logout(self, session):
        self.repo.update("sessions", {"id": session["id"]}, revoked_at=now())

    def ticket(self, session):
        ticket = secrets.token_urlsafe(32)
        expires = min(session["expires_at"], now() + timedelta(seconds=TICKET_SECONDS))
        self.repo.insert(
            "socket_tickets",
            ticket_digest=digest(ticket),
            session_id=session["id"],
            expires_at=expires,
        )
        return dict(ticket=ticket, expires_at=expires)

    def consume(self, token):
        key = digest(token)
        ticket = self.repo.one("socket_tickets", ticket_digest=key, lock=True)
        if not ticket or ticket["used_at"] or ticket["expires_at"] <= now():
            raise invalid_session()
        user, session = self.from_session(ticket["session_id"])
        allow(user, "patient", "nurse", "doctor", "admin")
        self.repo.update("socket_tickets", {"ticket_digest": key}, used_at=now())
        return user, session

    def lookup_patient(self, login):
        user = self.repo.one("accounts", login_name=login, role_code="patient", enabled=True)
        if not user:
            raise missing("No matching patient.")
        return dict(patient_id=user["id"], login_name=user["login_name"])

    def create_patient(self, login, password):
        accounts = self.repo.table("accounts")
        from sqlalchemy.dialects.postgresql import insert

        result = self.repo.connection.execute(
            insert(accounts)
            .values(
                id=uuid4(),
                login_name=login,
                password_hash=PASSWORDS.hash(password),
                role_code="patient",
            )
            .on_conflict_do_nothing(index_elements=[accounts.c.login_name])
            .returning(accounts.c.id)
        ).scalar_one_or_none()
        if result is None:
            raise conflict("Choose another login or verify an existing account.", "LOGIN_TAKEN")
        return dict(patient_id=result, login_name=login)


def allow(user, *roles):
    if user["role_code"] not in roles:
        raise ApiError(403, "FORBIDDEN", "This action is unavailable for your role.")
