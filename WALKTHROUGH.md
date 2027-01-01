# Learn Casebench in three runs

## 1. Trace a wrong answer

Open Start.cmd and run the first example. Both solutions return 7 for [4, 7, 2, 9, 1, 6]. Now inspect [9, 9, 3]. A sorts the list, leaving a repeated maximum at the second-to-last position. B first removes duplicates. Both use sorting, so neither is the one-pass solution.

Try predicting the results for [-4, -4, -10]. Explain why initializing a running maximum to zero would break this example.

## 2. Evaluate two model responses

Open Evaluate.cmd with Docker Desktop running and choose **+ Custom problem**. The starter task sums positive values. Before replacing the examples, run them. A passes only the empty input. B passes all three. Export the JSON.

For an independent comparison, give two coding assistants the same prompt in separate sessions.

> Write a Python 3.12 function solve(values) that returns the second largest distinct integer or None if fewer than two distinct integers exist. Use one pass, constant auxiliary space and only the standard library. Return plain Python.

Select the first benchmark. Use + Solution to create a second editor. Review both answers and paste just the code. Save the model names, prompt, date and source alongside the exported report. The source IDs in the report are SHA-256 fingerprints of the submitted text. A change to even one space produces a different ID.

Inspect the implementation manually for sorting, extra storage and mutation. A passing answer could still violate the one-pass requirement. Report ties honestly. The built-in examples are hand-written fixtures, so avoid attributing their scores to any model.

## 3. Add an edge case and explain the change

Choose the custom option. Enter the same task and use the following cases before pasting the two responses again.

```json
[
  ["Repeated maximum", [9,9,3], 3],
  ["Negative", [-4,-4,-10], -10],
  ["Insufficient", [7], null],
  ["Zero as second", [1,0,-1], 0],
  ["Maximum arrives late", [4,3,8], 4]
]
```

Compare the reports. Count only tests with the same inputs and expected answers when comparing scores across runs.

## Follow one request through the code

1. In workspace.js, find the Run button handler. It reads the editors and sends JSON to /api/compare.
2. In app.py, Problem validates test rows. Run validates the submitted candidates. The lock permits one evaluation at a time per process.
3. In engine.py, compare loops through cases and solutions. Six cases with two candidates mean twelve containers in Docker mode. Startup overhead buys a fresh process for every input.
4. In worker.py, the worker receives one input and one program. It returns the JSON value or an exception name. Expected outputs stay in the parent process.
5. The engine records failures and scores. The API saves a report to SQLite. The browser renders each row and lets you export the result.
6. Read test_casebench.py and browser_check.py to see how the workflow is verified.

## Limits worth discussing

Container startup affects wall_ms, so use it for troubleshooting only. Tests check serialized JSON, including type and object key order. The worker can be manipulated by hostile submissions. Only run reviewed code locally. History includes prompts, inputs and outputs. Avoid private company data. Use synthetic examples and delete history.sqlite with the server stopped to clear local history.

## V3: evaluate, justify and learn

The workspace now supports a single learner solution or multiple candidates (up to six). Give each candidate its own name. Before running, choose "Track my attempt" only for your own implementation. If comparing models independently, select "Compare only".

After testing, use the human rubric to explain discrepancies. For example, a correct implementation using sorting fails an explicit one-pass requirement even if the benchmark results agree. The preference is your decision, and the numeric rubric is subjective. Save a short justification that references particular test cases and design tradeoffs. Retrieve it from Recent runs. Export the JSON after saving if you want to include the review.

The progress page counts unique built-in problems completed and tracks practice activity separately. A custom problem contributes to the activity chart but does not inflate the curriculum percentage.

Read insights.py for progress aggregation, workspace.js for the browser flow, and the review routes in app.py for database persistence. Worker timing and memory metrics are best-effort indicators. Never infer complexity solely from one wall-clock measurement.
