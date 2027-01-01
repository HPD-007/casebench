import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
import engine


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(app, "DB", folder.name + "/test.sqlite"))
        self.enterContext(patch.object(app, "CUSTOM", False))
        self.client = self.enterContext(TestClient(app.app))

    def run_case(self, **data):
        return self.client.post("/api/compare", json={"suite": 0, **data})

    def test_samples(self):
        for i in range(3):
            report = self.run_case(suite=i).json()
            self.assertEqual(report["scores"], [4, 6])
            self.assertEqual(len(report["cases"]), 6)

    def test_duplicate(self):
        case = self.run_case().json()["cases"][1]
        self.assertEqual(case["expected"], 3)
        self.assertEqual(case["results"][0]["value"], 9)
        self.assertFalse(case["results"][0]["passed"])
        self.assertGreaterEqual(case["results"][0]["wall_ms"], 0)

    def test_invalid(self):
        for suite in (-1, 125, True, "0"):
            self.assertEqual(self.run_case(suite=suite).status_code, 422)

    def test_read_only(self):
        self.assertEqual(self.run_case(sources=["x", "y"]).status_code, 403)
        self.assertEqual(self.run_case(source="x").status_code, 422)

    def test_history(self):
        for i in range(11):
            self.run_case(suite=i % 3)
        history = self.client.get("/api/history").json()
        self.assertEqual(len(history), 10)
        self.assertEqual(history[0]["suite"], engine.SUITES[1]["name"])
        self.assertNotIn("sources", history[0])

    def test_missing_docker(self):
        with patch.object(app, "CUSTOM", True), patch("engine.subprocess.Popen", side_effect=FileNotFoundError):
            self.assertEqual(self.run_case(sources=["x", "y"]).status_code, 503)
            self.assertEqual(self.run_case(sources=["", "y"]).status_code, 422)

    def test_strict_types(self):
        with patch("engine.execute", return_value={"value": False}):
            self.assertEqual(engine.compare(2, ["a", "b"])["scores"], [0, 0])

    def test_worker(self):
        for source, expected in [
            ("def solve(x): print(x); return sum(x)", {"value": 5}),
            ("def solve(x): return 1/0", {"error": "ZeroDivisionError"}),
            ("def solve(x): return 'x'*5000", {"error": "Output too large"}),
            ("def solve(", {"error": "SyntaxError"}),
        ]:
            out = subprocess.check_output([sys.executable, "-I", "worker.py"],
                input=json.dumps({"source": source, "input": [2, 3]}), text=True)
            self.assertEqual(json.loads(out), expected)

    @unittest.skipUnless(os.getenv("TEST_DOCKER"), "requires local worker image")
    def test_docker(self):
        with patch.object(app, "CUSTOM", True):
            response = self.run_case(sources=engine.SUITES[0]["samples"])
            self.assertEqual(response.json()["scores"], [4, 6])
        self.assertEqual(engine.execute("while True: pass", [])["error"], "Time limit")

    def test_custom_validation(self):
        problem = dict(name="Count", prompt="Return length", cases=[["Empty", [], 0]])
        self.assertEqual(self.run_case(problem=problem).status_code, 422)
        self.assertEqual(self.run_case(problem=problem, sources=["x","y"]).status_code, 403)
        problem["cases"] *= 2
        self.assertEqual(self.run_case(problem=problem, sources=["x","y"]).status_code, 422)

    def test_tie_and_identity(self):
        with patch.object(app, "CUSTOM", True), patch("engine.execute", return_value={"value": 0}):
            result = self.run_case(problem=dict(name="Count", prompt="Return length",
                cases=[["Empty", [], 0]]), sources=["x","x"]).json()
        self.assertIsNone(result["winner"])
        self.assertEqual(result["source_ids"][0], result["source_ids"][1])
        self.assertEqual(result["scores"], [1, 1])

    def test_curriculum(self):
        suites = self.client.get("/api/suites").json()["suites"]
        self.assertEqual(len(suites), 125)
        self.assertEqual(len({s["name"] for s in suites}), 125)
        self.assertEqual(len({s["topic"] for s in suites}), 10)
        for i, suite in enumerate(suites):
            with self.subTest(problem=suite["name"]):
                report = engine.compare(i)
                self.assertEqual(report["scores"][1], len(suite["cases"]))
                self.assertLess(report["scores"][0], report["scores"][1])

    def test_persist(self):
        data = dict(name="Zero", prompt="Return zero.", cases=[["Empty", [], 0]])
        saved = self.client.post("/api/problems",json=data)
        self.assertEqual(saved.status_code,201)
        item = self.client.get("/api/suites").json()["suites"][-1]
        self.assertEqual(item["saved_id"],saved.json()["id"])
        self.assertEqual(item["cases"],data["cases"])
        self.assertEqual(self.client.post("/api/problems",json=dict(data,samples=[])).status_code,422)
