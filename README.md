# CaseBench

CaseBench runs Python solutions against the same tests and shows exactly where they disagree. Compare your code with a reference implementation or an AI-generated answer, inspect failing inputs, and export the evidence as JSON.

## [Try the live demo](https://casebench-hpd.onrender.com/) · No account required

1. Open **Second distinct largest** and click **Run comparison**.
2. Compare **4/6** with **6/6**. For `[9, 9, 3]`, picking the second item after sorting in descending order returns 9. The second *distinct* value is 3.
3. Open **Python lab** to edit the examples and try another input. Export your results before refreshing.

The free demo may take a moment to wake up. If you see a 502 on the first visit, wait a minute and reload. You can also [preview the comparison](preview.png) or follow the [local walkthrough](WALKTHROUGH.md).

### Accounts and privacy

Guests can browse problems and run comparisons. Saving private reports and reviews requires an account. Registration is invitation-only. If you have a code, choose **Sign in → Create account**, enter a username, a unique password of at least 12 characters and your invitation code. Returning users choose **Sign in**. Keep invitation codes private.

### How it works

FastAPI serves the interface and runs bundled examples. The browser lab uses Pyodide for editable Python. Hosted accounts use PostgreSQL. For local Docker evaluation, setup and implementation notes, see below.

## Browser lab

The lab loads Pyodide 0.27.7 from jsDelivr into separate workers inside a sandboxed frame. Each solution shares state across its tests and has four seconds after startup. Compare JSON outputs exactly, including number formatting. Use trusted code only. Browser isolation and timeouts cannot prevent memory exhaustion or forged results. Signed-in lab runs save code and results privately. Enable C and enter your solution to track self-reported practice. Blank or disabled C is ignored. Only unchanged curriculum tests count toward mastery. Saved runs support review of each active candidate. Select **Load selected example** to replace a draft after switching problems.

## AI-assisted review

Choose **Compare solutions** or **Generate challenge**, copy the prompt into your preferred assistant and paste the response back. Check expected answers and read generated code before running. Nothing is sent to an AI provider automatically.

Optional hosted integration: configure CASEBENCH_AI_KEY in Render secrets for OpenAI Responses and optionally CASEBENCH_AI_MODEL (default gpt-4.1-mini). This enables Ask OpenAI for signed-in users. Requests send the selected prompt to OpenAI after confirmation. Restrict invitations to trusted users and monitor spend. The process-wide four requests per minute limit is not a spending cap. Leave the key unset for manual use.

## Original comparison workspace

Evaluate one to six named Python solutions against the same problem. Inspect failing inputs, expected outputs and exceptions, then export the comparison as JSON. Paste code from a model or your own editor in Docker mode. No model API key is needed.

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

On Linux or macOS use the same Docker build and run `CASEBENCH_DOCKER=1 python -m uvicorn app:app`. Each editor must define a Python function named solve that takes one argument and returns a JSON-compatible value. Use the standard library only. Each submission is limited to 4,000 characters; comparisons accept one to six candidates.

## Design and limits

- FastAPI serves the interface. Demo mode executes only repository-owned examples from library.json. Treat edits to this file as executable code. Never insert unreviewed code there.
- Docker mode starts a fresh worker per input with no network, no host mounts, a read-only filesystem, a non-root user, a five-second execution timeout and resource limits. Output is limited. Docker failures never trigger local execution of user submissions.
- The host compares serialized JSON against fixed expectations. Types and list order matter. Each case carries one point. Exceptions fail the case. Reports persist without source text. The recent-runs picker shows the last ten; tracked attempts remain available in progress. Returned values may contain sensitive data.
- Use only locally with code you have reviewed. Containers alone cannot guarantee isolation from hostile code. The local Docker workspace has no authentication, adversarial grading protection or public hosting support. Do not expose it to the internet.

## API and tests

Open /docs for the interactive API. GET /api/suites returns the examples. POST /api/compare accepts {"suite":0} for a demo or an additional "sources" array of one to six strings in Docker mode, optional matching "labels", and an optional zero-based "practice" index. GET /api/history returns recent reports. GET /api/runs/{id} opens a saved report, PUT /api/runs/{id}/review saves its human review, and GET /api/progress returns learner statistics.

```sh
python -m unittest -v
# After building the worker, on Linux or macOS
TEST_DOCKER=1 python -m unittest -v
```

GitHub Actions builds the image and exercises the container path including a timeout. To extend the benchmarks, add a reviewed entry to library.json with two samples and triples of case label, input and expected result. Add a regression test for the new behavior.

## Practice library

Search 320 tasks across 20 topics, or filter by difficulty. There are 2,139 checks. The 195 additional tasks combine 15 sequence-building patterns with 13 query variants. Their baseline deliberately mishandles a boundary. The first two examples are visible before a run. The remaining checks appear in the report. All fixtures are local, so these checks are not secret. Reference costs describe those implementations, which sometimes favor clarity over optimality.

Use Evaluate.cmd for practice. Write solve(x) in the CodeMirror editor. Run grades your submission; use Add reference to add the supplied reference, or + Solution to add another candidate. Choose + Custom problem to create a persistent exercise. Save adds a new entry to the personal library. Personal problems require Docker. Switching tasks clears editor contents, so copy any solutions you want to keep first.

### Database choice

SQLite is automatic. Preserve history.sqlite during upgrades. For PostgreSQL, install PostgreSQL 16 and create an empty database owned by your local application role. In PowerShell set the connection string before launching, substituting your own values.

```powershell
$env:CASEBENCH_DATABASE_URL = "postgresql://USER:PASSWORD@localhost:5432/casebench"
.\Evaluate.cmd
```

The first request initializes tables and seeds the curriculum. V3 adds a review table without deleting old reports. Each database keeps separate saved problems and reports. Changing databases does not copy old data. Keep credentials out of git. CodeMirror 5 is bundled for offline use under CodeMirror-LICENSE.

## Local practice workflow

![V3 practice progress](progress-preview.png)

1. Open **Evaluate.cmd**, select a problem, and write your solution. For coding practice, keep **Track my attempt** set to your own candidate.
2. Add optional candidates using **+ Solution**, name them (for example, model and version), and paste reviewed Python code. **Add reference** inserts the repository's reference solution. Set tracking to Compare only when comparing other people's or model-generated code.
3. Run the evaluation. Every candidate sees identical inputs in independent containers. Scores count passing tests equally; ties are retained. JSON exports include labels, hashes, per-case outcomes, profiles and any saved review.
4. In **Human review**, rate each candidate on correctness, readability, efficiency, adherence, edge cases and quality. Choose a preference or no preference and justify it. Save. Later, reopen the run and update the review; the most recent review is retained.
5. Open **Practice progress** for distinct built-in problems attempted and solved, activity streak, seven-day activity, topic completion, and recent attempts. Docker practice and self-reported C submissions count. A problem counts as solved after that candidate passes every predefined test once. Custom problems count toward activity but not the 320-problem curriculum. A streak includes today or yesterday and uses UTC. V1/V2 history remains viewable but does not retroactively create practice completions.

### Performance measurements

Each successful solve reports elapsed time from the worker's monotonic clock and peak memory traced by Python's tracemalloc, excluding module setup. Timings include tracing overhead, and reported memory is Python allocations rather than total process RSS. Container startup is included in separate wall-time measurements. Metrics may be manipulated by hostile submissions, are hardware-dependent and are not rigorous performance benchmarks. Compare repeated runs under controlled conditions before drawing performance conclusions. Failed invocations without a return have no solve metrics.

### Upgrading with old history

Stop the old server. Extract the whole V3 ZIP into a new directory. If you used SQLite and want your V2 history and personal problems, copy your old history.sqlite into the new casebench folder before first launch. Keep a backup. If you used PostgreSQL, point V3 at the same connection string. Existing report IDs remain valid. The run history is no longer pruned to ten rows, but previously pruned reports cannot be recovered. Run Start.cmd for the read-only demo or Evaluate.cmd for editable code execution. No paid services are required.

## Hosted example mode

See [DEPLOYMENT.md](DEPLOYMENT.md) for the Render Blueprint, Neon database setup, invitation-only authentication, safety boundaries and live deployment checklist. Public visitors can browse and evaluate bundled examples; signed-in users can save their own reports and human reviews. Local Docker remains the editable practice environment.
