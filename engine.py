import json
import subprocess
import threading
import uuid
import hashlib
import time
import math
import statistics
import tracemalloc
import copy
from pathlib import Path

ROOT = Path(__file__).parent
SUITES = json.loads((ROOT / "library.json").read_text(encoding="utf-8"))
from curriculum import additions
SUITES.extend(additions())


class RunnerUnavailable(Exception):
    pass


def execute(source, data):
    """One disposable container per case. Only the parent computes verdicts."""
    name = "casebench-" + uuid.uuid4().hex
    command = [
        "docker", "run", "--name", name, "--rm", "-i", "--pull=never",
        "--network=none", "--read-only", "--cap-drop=ALL", "--log-driver=none",
        "--security-opt=no-new-privileges", "--pids-limit=16", "--memory=96m",
        "--memory-swap=96m", "--cpus=0.5", "casebench-worker:local",
    ]
    try:
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as proc:
            output = bytearray()

            def read():
                output.extend(proc.stdout.read(8193))

            reader = threading.Thread(target=read, daemon=True)
            reader.start()
            try:
                proc.stdin.write(json.dumps({"source": source, "input": data}).encode())
                proc.stdin.close()
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                subprocess.run(["docker", "rm", "-f", name], timeout=5,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return {"error": "Time limit"}
            reader.join()
            if proc.returncode in (125, 126, 127):
                raise RunnerUnavailable
    except (OSError, subprocess.SubprocessError) as exc:
        raise RunnerUnavailable from exc
    if len(output) > 8192:
        return {"error": "Output too large"}
    try:
        obj = json.loads(output)
        if isinstance(obj, dict):
            if isinstance(obj.get("error"), str):
                return {"error": obj["error"][:100]}
            if "value" in obj:
                json.dumps(obj, allow_nan=False).encode()
                metrics = {}
                for k in ("solve_ms", "peak_python_bytes"):
                    v = obj.get(k)
                    if type(v) in (int, float) and 0 <= v <= 10**12 and math.isfinite(v):
                        metrics[k] = v
                return {"value": obj["value"], **metrics}
    except (ValueError, RecursionError):
        pass
    return {"error": "Invalid output or worker terminated"}


def trusted(source, data):
    # Caller supplies only immutable repository fixtures in demo mode.
    scope = {}
    exec(source, scope)
    data = copy.deepcopy(data)
    tracemalloc.start()
    try:
        start = time.perf_counter()
        value = scope["solve"](data)
        elapsed = (time.perf_counter() - start) * 1000
        _, peak = tracemalloc.get_traced_memory()
        return {"value": value, "solve_ms": round(elapsed, 6), "peak_python_bytes": peak}
    finally:
        tracemalloc.stop()


def compare(suite_id, sources=None, problem=None, labels=None):
    suite = problem or SUITES[suite_id]
    candidates = suite["samples"] if sources is None else sources
    demo = sources is None
    labels = labels or ["Solution " + chr(65+i) for i in range(len(candidates))]
    rows, scores = [], [0] * len(candidates)
    for label, data, expected in suite["cases"]:
        results = []
        for i, source in enumerate(candidates):
            start = time.perf_counter()
            result = (trusted if demo else execute)(source, data)
            result["wall_ms"] = round((time.perf_counter() - start) * 1000, 3)
            passed = "value" in result and json.dumps(result["value"]) == json.dumps(expected)
            scores[i] += int(passed)
            results.append(dict(result, passed=passed))
        rows.append(dict(label=label, input=data, expected=expected, results=results))
    failures = [[row["label"] for row in rows if not row["results"][i]["passed"]]
                for i in range(len(candidates))]
    leaders = [i for i, score in enumerate(scores) if score == max(scores)]
    profiles = []
    for i in range(len(candidates)):
        values = [row["results"][i] for row in rows if "value" in row["results"][i]]
        durations = [v["solve_ms"] for v in values if "solve_ms" in v]
        peaks = [v["peak_python_bytes"] for v in values if "peak_python_bytes" in v]
        profiles.append(dict(measured_cases=len(durations),
            median_solve_ms=round(statistics.median(durations), 6) if durations else None,
            peak_python_bytes=max(peaks, default=None),
            total_wall_ms=round(sum(row["results"][i]["wall_ms"] for row in rows), 3)))
    return dict(suite=suite["name"], prompt=suite["prompt"], failures=failures,
                source_ids=[hashlib.sha256(s.encode()).hexdigest() for s in candidates],
                winner=chr(65+leaders[0]) if len(leaders)==1 else None,
                leaders=leaders, labels=labels, profiles=profiles,
                mode="demo" if demo else "docker", scores=scores, total=len(rows), cases=rows)
