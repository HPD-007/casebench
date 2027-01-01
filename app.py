import json
import os
from store import connect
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
DB = os.getenv("CASEBENCH_DATABASE_URL") or "history.sqlite"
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


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "index.html")


@app.get("/api/suites")
def suites():
    with connect(DB) as query:
        rows = query("SELECT id,builtin,payload FROM problems ORDER BY COALESCE(builtin,999999),id")
        items = [dict(json.loads(data), saved_id=key if idx is None else None)
                 for key,idx,data in rows]
    return {"docker": CUSTOM, "suites": items}


@app.post("/api/problems", status_code=201)
def save_problem(problem: Problem):
    with connect(DB) as query:
        data = dict(problem.model_dump(), topic="Personal", level="Custom",
                    constraint="User-defined", cost="Unspecified")
        key = query("INSERT INTO problems(payload) VALUES (?) RETURNING id",
                    (json.dumps(data),)).fetchone()[0]
    return {"id": key}


@app.get("/api/history")
def history():
    with connect(DB) as db:
        return [json.loads(r[0]) for r in db(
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
        with connect(DB) as db:
            db("INSERT INTO runs(report) VALUES (?)", (json.dumps(report),))
            db("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT 10)")
        return report
    except RunnerUnavailable:
        raise HTTPException(503, "Check Docker and build casebench-worker:local.")
    finally:
        slot.release()


@app.get("/editor.js", include_in_schema=False)
def javascript():
    return FileResponse(ROOT / "editor.js", media_type="application/javascript")


@app.get("/editor.css", include_in_schema=False)
def stylesheet():
    return FileResponse(ROOT / "editor.css", media_type="text/css")
