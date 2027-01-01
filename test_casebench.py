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
            result = json.loads(out)
            self.assertEqual({k: result[k] for k in expected}, expected)
            if "value" in expected:
                self.assertGreaterEqual(result["solve_ms"], 0)
                self.assertGreaterEqual(result["peak_python_bytes"], 0)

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

    def test_multi_solution_profiles_and_labels(self):
        problem=dict(name="Count",prompt="Return length",cases=[["Empty",[],0],["One",[8],1]])
        import copy
        answers={"empty":lambda x:0,"len":len,"other":lambda x:2}
        def execute(source,data):
            return {"value":answers[source](data),"solve_ms":0.03,"peak_python_bytes":128}
        with patch.object(app,"CUSTOM",True),patch("engine.execute",side_effect=execute):
            r=self.run_case(problem=problem,sources=["empty","len","other"],
                labels=["Candidate A","Candidate B","Candidate C"],practice=1).json()
            self.assertEqual(r["scores"],[1,2,0])
            self.assertEqual(r["leaders"],[1])
            self.assertEqual(r["winner"],"B")
            self.assertEqual(r["labels"][1],"Candidate B")
            self.assertEqual(r["profiles"][1]["peak_python_bytes"],128)
            self.assertEqual(r["profiles"][1]["measured_cases"],2)
            self.assertEqual(self.run_case(sources=["len"],practice=1).status_code,422)
            self.assertEqual(self.run_case(sources=["len"]*7).status_code,422)
            self.assertEqual(self.run_case(sources=["len","other"],labels=["a","a"]).status_code,422)

    def test_progress_excludes_demo_and_comparison(self):
        self.run_case()
        good=engine.SUITES[0]["samples"][1]
        with patch.object(app,"CUSTOM",True), patch("engine.execute",side_effect=engine.trusted):
            self.run_case(sources=[good]) # untracked comparison
            for _ in range(12):
                self.run_case(sources=[good],practice=0)
        p=self.client.get("/api/progress").json()
        self.assertEqual(p["attempt_count"],12)
        self.assertEqual(p["solved"],1)
        self.assertEqual(p["attempted"],1)
        self.assertEqual(p["full_passes"],12)
        self.assertEqual(p["solved_ids"],[0])
        self.assertEqual(p["streak"],1)
        self.assertEqual(len(self.client.get("/api/history").json()),10)

    def test_review_persistence(self):
        r=self.run_case().json()
        rubric=dict(correctness=5,readability=4,efficiency=3,adherence=4,edge_cases=5,quality=4)
        path="/api/runs/"+str(r["run_id"])
        review=dict(ratings=[rubric,rubric],preferred=1,rationale="B handles duplicate maxima.")
        saved=self.client.put(path+"/review",json=review)
        self.assertEqual(saved.status_code,200)
        self.assertEqual(self.client.get(path).json()["review"]["preferred"],1)
        self.assertEqual(self.client.put(path+"/review",json=dict(review,ratings=[rubric])).status_code,422)
        self.assertEqual(self.client.put(path+"/review",json=dict(review,preferred=2)).status_code,422)
        self.assertEqual(self.client.put(path+"/review",json=dict(review,rationale=" ")).status_code,422)
        for _ in range(11):self.run_case()
        self.assertEqual(self.client.get(path).json()["review"]["rationale"],review["rationale"])
        self.assertEqual(self.client.get("/api/runs/99999").status_code,404)

    @unittest.skipUnless(os.getenv("TEST_DOCKER"), "requires local worker image")
    def test_docker_three_solutions(self):
        problem=dict(name="Sum",prompt="Sum values",cases=[["Two",[1,2],3],["Empty",[],0]])
        with patch.object(app,"CUSTOM",True):
            result=self.run_case(problem=problem,sources=["def solve(x): return 0","def solve(x): return sum(x)","def solve(x): return len(x)"],practice=1).json()
        self.assertEqual(result["scores"],[1,2,1])
        self.assertEqual(result["profiles"][1]["measured_cases"],2)
        self.assertGreaterEqual(result["profiles"][1]["peak_python_bytes"],0)
        self.assertEqual(self.client.get("/api/progress").json()["attempt_count"],1)
