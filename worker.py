"""One input per process. Profile Python allocations and solve elapsed time."""
import contextlib
import json
import os
import sys
import time
import tracemalloc

request = json.load(sys.stdin)
scope = {}
try:
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
        exec(request["source"], scope)
        tracemalloc.start()
        start = time.perf_counter()
        value = scope["solve"](request["input"])
        elapsed = (time.perf_counter() - start) * 1000
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        result = json.dumps({"value": value, "solve_ms": round(elapsed, 6),
                             "peak_python_bytes": peak}, allow_nan=False)
    print(result if len(result) <= 4096 else '{"error":"Output too large"}')
except BaseException as exc:
    print(json.dumps({"error": type(exc).__name__}))
