import json
import os
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StrictInt
from starlette.middleware.trustedhost import TrustedHostMiddleware

from engine import ROOT, SUITES, RunnerUnavailable, compare

app = FastAPI(title="Casebench")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
DB = "history.sqlite"
CUSTOM = os.getenv("CASEBENCH_DOCKER") == "1"
slot = threading.Lock()


class Run(BaseModel, extra="forbid"):
    suite: StrictInt = Field(ge=0, lt=len(SUITES))
    sources: tuple[str, str] | None = None


def database():
    db = sqlite3.connect(DB)
    db.execute("CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, report TEXT)")
    return db


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "index.html")


@app.get("/api/suites")
def suites():
    return {"docker": CUSTOM, "suites": SUITES}


@app.get("/api/history")
def history():
    with closing(database()) as db:
        return [json.loads(r[0]) for r in db.execute(
            "SELECT report FROM runs ORDER BY id DESC LIMIT 10")]


@app.post("/api/compare")
def evaluate(run: Run):
    if run.sources is not None:
        if not CUSTOM:
            raise HTTPException(403, "Custom code requires Docker mode.")
        if any(not s.strip() or len(s) > 4000 for s in run.sources):
            raise HTTPException(422, "Use 1–4000 characters per solution.")
    if not slot.acquire(blocking=False):
        raise HTTPException(409, "An evaluation is in progress.")
    try:
        report = compare(run.suite, run.sources)
        report["created"] = datetime.now(timezone.utc).isoformat()
        with closing(database()) as db, db:
            db.execute("INSERT INTO runs(report) VALUES (?)", (json.dumps(report),))
            db.execute("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT 10)")
        return report
    except RunnerUnavailable:
        raise HTTPException(503, "Check Docker and build casebench-worker:local.")
    finally:
        slot.release()
