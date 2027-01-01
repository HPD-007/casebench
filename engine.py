import json
import subprocess
import threading
import uuid
import hashlib
import time
from pathlib import Path

ROOT = Path(__file__).parent
SUITES = json.loads((ROOT / "library.json").read_text(encoding="utf-8"))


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
                return {"value": obj["value"]}
    except (ValueError, RecursionError):
        pass
    return {"error": "Invalid output or worker terminated"}


def trusted(source, data):
    # Caller supplies only immutable repository fixtures in demo mode.
    scope = {}
    exec(source, scope)
    return {"value": scope["solve"](data)}


def compare(suite_id, sources=None, problem=None):
    suite = problem or SUITES[suite_id]
    candidates = suite["samples"] if sources is None else sources
    demo = sources is None
    rows, scores = [], [0, 0]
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
                for i in range(2)]
    return dict(suite=suite["name"], prompt=suite["prompt"], failures=failures,
                source_ids=[hashlib.sha256(s.encode()).hexdigest() for s in candidates],
                winner=None if scores[0] == scores[1] else "AB"[scores[1] > scores[0]], mode="demo" if demo else "docker",
                scores=scores, total=len(rows), cases=rows)
