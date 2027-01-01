import json
import os
from store import connect
import threading
from insights import summarize
import hashlib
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
    sources: list[str] | None = Field(default=None, min_length=1, max_length=6)
    labels: list[str] | None = Field(default=None, min_length=1, max_length=6)
    practice: StrictInt | None = None

    @model_validator(mode="after")
    def validate_candidates(self):
        n = len(self.sources) if self.sources is not None else 2
        if self.labels is not None:
            self.labels = [v.strip() for v in self.labels]
            if len(self.labels) != n or len(set(self.labels)) != n or any(not v or len(v)>40 for v in self.labels):
                raise ValueError("Provide one distinct 1–40 character label per candidate")
        if self.practice is not None and (self.sources is None or not 0 <= self.practice < n):
            raise ValueError("Select a submitted solution for practice tracking")
        return self


class Rubric(BaseModel, extra="forbid"):
    correctness: StrictInt = Field(ge=1, le=5)
    readability: StrictInt = Field(ge=1, le=5)
    efficiency: StrictInt = Field(ge=1, le=5)
    adherence: StrictInt = Field(ge=1, le=5)
    edge_cases: StrictInt = Field(ge=1, le=5)
    quality: StrictInt = Field(ge=1, le=5)


class Review(BaseModel, extra="forbid"):
    ratings: list[Rubric] = Field(min_length=1, max_length=6)
    preferred: StrictInt | None = None
    rationale: str = Field(min_length=1,max_length=3000)

    @model_validator(mode="after")
    def validate_review(self):
        if not self.rationale.strip():
            raise ValueError("Enter a review justification")
        if self.preferred is not None and not 0 <= self.preferred < len(self.ratings):
            raise ValueError("Preference must identify an existing candidate")
        return self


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
        return [report_row(row) for row in db(
            "SELECT id,report FROM runs ORDER BY id DESC LIMIT 10")]


def report_row(row):
    key, payload = row
    return dict(json.loads(payload), run_id=key)


@app.get("/api/runs/{run_id}")
def get_run(run_id: int):
    with connect(DB) as db:
        row = db("SELECT id,report FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise HTTPException(404,"Run not found")
        review = db("SELECT payload FROM reviews WHERE run_id=?", (run_id,)).fetchone()
        return dict(report_row(row), review=json.loads(review[0]) if review else None)


@app.put("/api/runs/{run_id}/review")
def review_run(run_id: int, review: Review):
    with connect(DB) as db:
        row = db("SELECT report FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise HTTPException(404,"Run not found")
        if len(review.ratings) != len(json.loads(row[0])["scores"]):
            raise HTTPException(422,"Rate every candidate")
        data = dict(review.model_dump(), updated=datetime.now(timezone.utc).isoformat())
        db("INSERT INTO reviews(run_id,payload) VALUES (?,?) ON CONFLICT(run_id) DO UPDATE SET payload=excluded.payload",
           (run_id,json.dumps(data)))
        return data


@app.get("/api/progress")
def progress():
    with connect(DB) as db:
        return summarize([report_row(row) for row in db("SELECT id,report FROM runs ORDER BY id DESC")])


@app.post("/api/compare")
def evaluate(run: Run):
    if run.problem and run.sources is None:
        raise HTTPException(422, "Custom problems require submitted code.")
    if run.sources is not None:
        if not CUSTOM:
            raise HTTPException(403, "Custom code requires Docker mode.")
        if any(not s.strip() or len(s) > 4000 for s in run.sources):
            raise HTTPException(422, "Use 1–4000 characters per solution.")
    if not slot.acquire(blocking=False):
        raise HTTPException(409, "An evaluation is in progress.")
    try:
        report = compare(run.suite, run.sources, run.problem.model_dump() if run.problem else None, run.labels)
        report["created"] = datetime.now(timezone.utc).isoformat()
        with connect(DB) as db:
            report["practice"] = run.practice
            report["problem_key"] = ("custom:"+hashlib.sha256(json.dumps(run.problem.model_dump(),sort_keys=True).encode()).hexdigest()
                                     if run.problem else "builtin:"+str(run.suite))
            report["run_id"] = db("INSERT INTO runs(report) VALUES (?) RETURNING id",
                                  (json.dumps(report),)).fetchone()[0]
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


@app.get("/workspace.js", include_in_schema=False)
def workspace():
    return FileResponse(ROOT / "workspace.js", media_type="application/javascript")
