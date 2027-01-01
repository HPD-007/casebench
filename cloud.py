"""Hosted mode and account/session storage.

Public hosted visitors can evaluate repository fixtures without a database.
Account features require an explicitly configured database and invitation.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from urllib.parse import urlsplit
from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, Field

COOKIE = "__Host-casebench"
SESSION_SECONDS = 7 * 24 * 60 * 60
MAX_BODY = 64 * 1024


@dataclass(frozen=True)
class Settings:
    hosted: bool = False
    database: str = ""
    invite: str = ""
    host: str = "localhost"

    @classmethod
    def load(cls):
        hosted = os.getenv("CASEBENCH_CLOUD") == "1" or bool(os.getenv("RENDER_EXTERNAL_HOSTNAME"))
        host = os.getenv("CASEBENCH_PUBLIC_HOST") or os.getenv("RENDER_EXTERNAL_HOSTNAME") or "localhost"
        database = os.getenv("CASEBENCH_DATABASE_URL", "")
        if hosted and database and not database.startswith(("postgres://", "postgresql://")):
            raise RuntimeError("Hosted persistence requires PostgreSQL")
        return cls(hosted, database, os.getenv("CASEBENCH_INVITE", ""), host)

    @property
    def accounts(self):
        return bool(self.hosted and self.database)

    @property
    def registration(self):
        return self.accounts and len(self.invite) >= 24


@contextmanager
def connection(settings):
    target = settings.database
    pg = target.startswith(("postgres://", "postgresql://"))
    if pg:
        import psycopg
        db = psycopg.connect(target, connect_timeout=8)
    else:
        # Only injected test settings use SQLite. Deployment configuration rejects it.
        db = sqlite3.connect(target, timeout=10)
    key = "BIGSERIAL PRIMARY KEY" if pg else "INTEGER PRIMARY KEY"
    with closing(db), db:
        def q(sql, args=()):
            return db.execute(sql.replace("?", "%s") if pg else sql, args)
        # Serialize schema setup across PostgreSQL clients, released on commit.
        if pg:
            q("SELECT pg_advisory_xact_lock(64731842)")
        q("CREATE TABLE IF NOT EXISTS cloud_accounts(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL)")
        q("CREATE TABLE IF NOT EXISTS cloud_sessions(token_hash TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES cloud_accounts(id), expires BIGINT NOT NULL)")
        q(f"CREATE TABLE IF NOT EXISTS cloud_runs(id {key}, owner TEXT NOT NULL REFERENCES cloud_accounts(id), report TEXT NOT NULL)")
        q("CREATE INDEX IF NOT EXISTS cloud_runs_owner_idx ON cloud_runs(owner,id)")
        q("CREATE TABLE IF NOT EXISTS cloud_reviews(run_id BIGINT PRIMARY KEY REFERENCES cloud_runs(id), payload TEXT NOT NULL)")
        q(f"CREATE TABLE IF NOT EXISTS cloud_problems(id {key}, owner TEXT NOT NULL REFERENCES cloud_accounts(id), payload TEXT NOT NULL)")
        # No long-lived/schema lock while doing business operations.
        db.commit()
        yield q


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt),
                            n=2**14, r=8, p=1, dklen=32, maxmem=64*1024*1024)
    return salt + ":" + digest.hex()


def check_password(password, value):
    salt = value.split(":")[0]
    return hmac.compare_digest(hash_password(password, salt), value)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Credentials(BaseModel, extra="forbid"):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)


class Registration(Credentials):
    invite: str = Field(min_length=1, max_length=256)


class Limits:
    """Bounded global rate limits protect a single free-tier process.

    Not a substitute for distributed limits or a production identity provider.
    """
    def __init__(self):
        self.lock = threading.Lock()
        self.windows = {}

    def allow(self, key, maximum, seconds=60):
        now = time.monotonic()
        with self.lock:
            start, count = self.windows.get(key, (now, 0))
            if now-start >= seconds:
                start, count = now, 0
            if count >= maximum:
                return False
            self.windows[key] = (start, count+1)
            return True


def require_account(settings):
    if not settings.accounts:
        raise HTTPException(503, "Private accounts are not configured. The public demo is available.")


def get_user(settings, request):
    if not settings.hosted:
        return {"id": "local", "username": "Local workspace"}
    token = request.cookies.get(COOKIE)
    if not settings.accounts or not token or len(token) != 43:
        return None
    with connection(settings) as q:
        row = q("SELECT a.id,a.username FROM cloud_sessions s JOIN cloud_accounts a ON a.id=s.owner WHERE s.token_hash=? AND s.expires>?",
                (digest(token), int(time.time()))).fetchone()
    return dict(id=row[0], username=row[1]) if row else None


def issue_session(settings, response, owner):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with connection(settings) as q:
        q("DELETE FROM cloud_sessions WHERE expires<=?", (now,))
        q("INSERT INTO cloud_sessions(token_hash,owner,expires) VALUES (?,?,?)",
          (digest(token), owner, now+SESSION_SECONDS))
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, secure=True,
                        httponly=True, samesite="strict", path="/")


def signup(settings, data, response):
    require_account(settings)
    if not settings.registration or not hmac.compare_digest(data.invite.encode(), settings.invite.encode()):
        raise HTTPException(403, "Registration requires a valid invitation.")
    username = data.username.lower()
    owner = secrets.token_hex(16)
    stored = hash_password(data.password)
    with connection(settings) as q:
        row = q("INSERT INTO cloud_accounts(id,username,password) VALUES (?,?,?) ON CONFLICT(username) DO NOTHING RETURNING id",
                (owner, username, stored)).fetchone()
        if not row:
            raise HTTPException(409, "Username unavailable.")
    issue_session(settings, response, owner)
    return {"username": username}


def login(settings, data, response):
    require_account(settings)
    username = data.username.lower()
    with connection(settings) as q:
        row = q("SELECT id,password FROM cloud_accounts WHERE username=?", (username,)).fetchone()
    dummy = "0"*32 + ":" + "0"*64
    if not check_password(data.password, row[1] if row else dummy) or not row:
        raise HTTPException(401, "Invalid username or password.")
    issue_session(settings, response, row[0])
    return {"username": username}


def logout(settings, request, response):
    token = request.cookies.get(COOKIE)
    if settings.accounts and token and len(token)==43:
        with connection(settings) as q:
            q("DELETE FROM cloud_sessions WHERE token_hash=?", (digest(token),))
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict", path="/")
    return {"ok": True}


class CloudGuard:
    """Reject cross-origin mutations, limit request size, add browser headers."""
    def __init__(self, app, settings):
        self.app = app
        self.settings = settings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not self.settings().hosted:
            await self.app(scope, receive, send)
            return
        settings = self.settings()
        headers = {k.lower():v for k,v in scope["headers"]}
        async def protected_send(message):
            if scope["path"] == "/runner.html":
                return await send(message)
            if message["type"] == "http.response.start":
                message["headers"].extend([
                    (b"x-content-type-options",b"nosniff"),
                    (b"referrer-policy",b"no-referrer"),
                    (b"x-frame-options",b"DENY"),
                    (b"strict-transport-security",b"max-age=31536000"),
                    (b"cache-control",b"no-store"),
                    (b"content-security-policy",b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
                ])
            await send(message)

        async def reject(status, detail):
            body = json.dumps({"detail":detail}).encode()
            await protected_send({"type":"http.response.start","status":status,"headers":[(b"content-type",b"application/json")]})
            await protected_send({"type":"http.response.body","body":body})

        if scope["method"] not in ("GET","HEAD","OPTIONS"):
            expected = ("https://"+settings.host).encode()
            if headers.get(b"origin") != expected:
                await reject(403,"Same-origin request required.")
                return
            if not headers.get(b"content-type",b"").split(b";")[0].strip().lower()==b"application/json":
                await reject(415,"JSON request required.")
                return
            length = headers.get(b"content-length", b"0")
            if not length.isdigit() or int(length)>MAX_BODY:
                await reject(413,"Request exceeds size limit.")
                return
            buf = bytearray()
            while True:
                chunk = await receive()
                if chunk["type"]=="http.disconnect":
                    return
                buf.extend(chunk.get("body", b""))
                if len(buf)>MAX_BODY:
                    await reject(413,"Request exceeds size limit.")
                    return
                if not chunk.get("more_body"):
                    break
            original = receive
            delivered = False
            async def receive():
                nonlocal delivered
                if not delivered:
                    delivered=True
                    return {"type":"http.request","body":bytes(buf),"more_body":False}
                return await original()
        await self.app(scope,receive,protected_send)
