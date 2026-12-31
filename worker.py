"""Container entry point. Receives a single input and no expected answer."""
import contextlib
import json
import os
import sys

request = json.load(sys.stdin)
scope = {}
try:
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
        exec(request["source"], scope)
        value = scope["solve"](request["input"])
        result = json.dumps({"value": value}, allow_nan=False)
    print(result if len(result) <= 4096 else '{"error":"Output too large"}')
except BaseException as exc:
    print(json.dumps({"error": type(exc).__name__}))
