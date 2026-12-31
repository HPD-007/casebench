import json
import os
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StrictInt, JsonValue, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from engine import ROOT, SUITES, RunnerUnavailable, compare

app = FastAPI(title="Casebench")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
DB = "history.sqlite"
CUSTOM = os.getenv("CASEBENCH_DOCKER") == "1"
slot = threading.Lock()


class Problem(BaseModel, extra="forbid"):
    name: str = Field(min_length=1, max_length=80)
    prompt: str = Field(min_length=1, max_length=1500)
    cases: list[tuple[str, JsonValue, JsonValue]] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_cases(self):
        labels = set()
        for label, data, expected in self.cases:
            if not label.strip() or label in labels or len(label) > 60:
                raise ValueError("Give each case a distinct short label")
            labels.add(label)
            if len(json.dumps([data, expected], allow_nan=False)) > 2048:
                raise ValueError("Case exceeds 2048 characters")
        return self


class Run(BaseModel, extra="forbid"):
    problem: Problem | None = None
    suite: StrictInt = Field(default=0, ge=0, lt=len(SUITES))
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
    if run.problem and run.sources is None:
        raise HTTPException(422, "Custom problems require two submissions.")
    if run.sources is not None:
        if not CUSTOM:
            raise HTTPException(403, "Custom code requires Docker mode.")
        if any(not s.strip() or len(s) > 4000 for s in run.sources):
            raise HTTPException(422, "Use 1–4000 characters per solution.")
    if not slot.acquire(blocking=False):
        raise HTTPException(409, "An evaluation is in progress.")
    try:
        report = compare(run.suite, run.sources, run.problem.model_dump() if run.problem else None)
        report["created"] = datetime.now(timezone.utc).isoformat()
        with closing(database()) as db, db:
            db.execute("INSERT INTO runs(report) VALUES (?)", (json.dumps(report),))
            db.execute("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT 10)")
        return report
    except RunnerUnavailable:
        raise HTTPException(503, "Check Docker and build casebench-worker:local.")
    finally:
        slot.release()
