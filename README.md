# Casebench V2

Compare two Python solutions to the same problem. Inspect failing inputs, expected outputs and exceptions, then export the comparison as JSON. Paste code from a model or your own editor in Docker mode. No model API key is needed.

![Casebench showing two implementations of second distinct largest](preview.png)

## Try it on Windows

Use Python 3.11 through 3.14 with the Python launcher. Extract the entire folder and double-click **Start.cmd**. Open http://127.0.0.1:8000 and click **Run comparison**. Refresh if the browser opens before the server starts. Stop with Ctrl+C.

Or use a Python 3.12 virtual environment on any platform.

```sh
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1
```

## A reproducible failure

For [9, 9, 3], sorting and taking the penultimate item returns 9. The specification requires distinct values, so the answer is 3. Removing duplicates first also fixes the all-equal case. Both versions still sort the data.

| Built-in suite | A passed | B passed | What A misses |
| --- | ---: | ---: | --- |
| Second distinct largest | 4/6 | 6/6 | Repeated maximum and all equal |
| Merge time slots | 4/6 | 6/6 | Touching intervals and containment |
| First unique character | 4/6 | 6/6 | Repeated prefix and paired characters |

These are deliberately constructed examples. Passing all six checks gives evidence for those inputs only. The scores do not measure general model quality, runtime efficiency or code readability.

## Compare your own solutions

**Windows shortcut** — Start Docker Desktop, then double-click **Evaluate.cmd**. Choose a preset or **+ Custom problem**. Enter a prompt and 1–12 JSON rows of [label, input, expected]. Replace the two example functions and click **Run comparison**. The report includes source fingerprints, failed cases, per-case wall time and the winner by pass count. Ties have a null winner.

See [the guided walkthrough](WALKTHROUGH.md) for a model comparison exercise, code tour and interpretation tips.


Start Docker Desktop with Linux containers. Stop the demo server. In PowerShell, from this directory after the initial installation, run

```powershell
docker build -t casebench-worker:local .
$env:CASEBENCH_DOCKER="1"
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1
```

On Linux or macOS use the same Docker build and run `CASEBENCH_DOCKER=1 python -m uvicorn app:app`. Each editor must define a Python function named solve that takes one argument and returns a JSON-compatible value. Use the standard library only. Each submission is limited to 4,000 characters.

## Design and limits

- FastAPI serves the interface. Demo mode executes only repository-owned examples from library.json. Treat edits to this file as executable code. Never insert unreviewed code there.
- Docker mode starts a fresh worker per input with no network, no host mounts, a read-only filesystem, a non-root user, a five-second execution timeout and resource limits. Output is limited. Docker failures never trigger local execution of user submissions.
- The host compares serialized JSON against fixed expectations. Types and list order matter. Each case carries one point. Exceptions fail the case. The ten most recent reports persist in local SQLite without source text. Returned values may contain sensitive data.
- Use only locally with code you have reviewed. Containers alone cannot guarantee isolation from hostile code. This single-user tool has no authentication, adversarial grading protection or public hosting support. Do not expose it to the internet.

## API and tests

Open /docs for the interactive API. GET /api/suites returns the examples. POST /api/compare accepts {"suite":0} for a demo or an additional "sources" array of two strings in Docker mode. GET /api/history returns recent reports.

```sh
python -m unittest -v
# After building the worker, on Linux or macOS
TEST_DOCKER=1 python -m unittest -v
```

GitHub Actions builds the image and exercises the container path including a timeout. To extend the benchmarks, add a reviewed entry to library.json with two samples and triples of case label, input and expected result. Add a regression test for the new behavior.

## V2 practice library

Search 125 problems across ten topics, or filter by difficulty. There are 969 checks. For the new problems, the demo compares a deliberately limited constant baseline with a reference implementation. The first two examples are visible before a run. The remaining checks appear in the report. All fixtures are local, so these checks are not secret. Reference costs describe those implementations, which sometimes favor clarity over optimality.

Use Evaluate.cmd for practice. Write solve(x) in the left CodeMirror editor. Run compares it with the supplied reference unless you replace the right editor. Choose + Custom problem to create a persistent exercise. Save adds a new entry to the personal library. Personal problems require Docker. Switching tasks clears editor contents, so copy any solutions you want to keep first.

### Database choice

SQLite is automatic. Preserve history.sqlite during upgrades. For PostgreSQL, install PostgreSQL 16 and create an empty database owned by your local application role. In PowerShell set the connection string before launching, substituting your own values.

```powershell
$env:CASEBENCH_DATABASE_URL = "postgresql://USER:PASSWORD@localhost:5432/casebench"
.\Evaluate.cmd
```

The first request initializes tables and seeds the curriculum. Each database keeps separate saved problems and reports. Changing databases does not copy old data. Keep credentials out of git. CodeMirror 5 is bundled for offline use under CodeMirror-LICENSE.
