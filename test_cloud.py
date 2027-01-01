import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
import cloud

INVITE = "test-only-invitation-code-1234"
ORIGIN = {"Origin": "https://testserver"}


class HostedTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        target=os.getenv("TEST_CLOUD_POSTGRES") or folder.name+"/cloud.sqlite"
        self.settings = cloud.Settings(True, target, INVITE, "testserver")
        self.enterContext(patch.object(app,"CLOUD",self.settings))
        self.enterContext(patch.object(app,"limits",cloud.Limits()))
        self.enterContext(patch.object(app,"CUSTOM",True))  # even a bad flag must never enable hosted execution
        self.client=self.enterContext(TestClient(app.app,base_url="https://testserver",headers=ORIGIN))
        self.other=self.enterContext(TestClient(app.app,base_url="https://testserver",headers=ORIGIN))
        import secrets
        self.username="alice_"+secrets.token_hex(4)
        self.othername="bob_"+secrets.token_hex(4)

    def register(self,client,username):
        r=client.post("/api/auth/register",json=dict(username=username,password="test-password-long",invite=INVITE))
        self.assertEqual(r.status_code,201,r.text)
        return r

    def test_lab_isolation(self):
        self.assertEqual(self.client.get("/healthz").json()["version"], "5.3")
        self.assertIn("sandbox allow-scripts", self.client.get("/runner.html").headers["content-security-policy"])
        self.assertNotIn("wasm-unsafe-eval", self.client.get("/").headers["content-security-policy"])

    def test_ai_opt_in(self):
        body = {"prompt":"Compare both examples"}
        with patch.dict(os.environ, CASEBENCH_AI_KEY=""):
            self.assertEqual(self.client.post("/api/assist", json=body).status_code, 503)
        with patch.dict(os.environ, CASEBENCH_AI_KEY="fake"), patch("httpx.post") as post:
            self.assertEqual(self.client.post("/api/assist", json=body).status_code, 401)
            post.assert_not_called()
            self.register(self.client,self.username)
            post.return_value.json.return_value = {"output":[{"content":[{"type":"output_text","text":"Example"}]}]}
            self.assertEqual(self.client.post("/api/assist", json=body).json(), {"answer":"Example"})

    def test_browser_ownership_review_and_progress(self):
        import json
        cases=app.SUITES[0]["cases"]
        col=[{"actual":json.dumps(c[2])} for c in cases]
        body=dict(index=0,question="Browser sample",cases=cases,
                  samples=["A","B"],observations=[col,col])
        def save():
            return self.client.post("/api/browser-runs",json=body)
        self.assertEqual(save().status_code,401)
        self.register(self.client,self.username)
        self.register(self.other,self.othername)
        self.assertIsNone(save().json()["practice"])
        body["samples"].append("raise Exception('must never run')")
        body["observations"].append(col)
        r=save().json()
        self.assertEqual(r["scores"],[6,6,6])
        self.assertFalse(r["verified"])
        path="/api/runs/"+str(r["run_id"])
        self.assertEqual(self.other.get(path).status_code,404)
        rubric=dict(correctness=4,readability=4,efficiency=4,adherence=4,edge_cases=4,quality=4)
        review=dict(ratings=[rubric]*3,preferred=2,rationale="C was clear")
        self.assertEqual(self.client.put(path+"/review",json=review).status_code,200)
        self.assertEqual(self.client.get(path).json()["review"]["preferred"],2)
        body["cases"]=cases[:-1]
        body["observations"]=[col[:-1]]*3
        self.assertEqual(save().status_code,422)
        body["index"]=None
        self.assertIsNone(save().json()["problem_key"])
        progress=self.client.get("/api/progress").json()
        self.assertEqual(progress["solved_ids"],[0])
        self.assertEqual(progress["attempt_count"],2)
        self.assertEqual(self.other.get("/api/progress").json()["attempt_count"],0)

    def test_public_demo_no_database(self):
        with patch.object(app,"CLOUD",cloud.Settings(True,"","","testserver")),patch("cloud.connection",side_effect=AssertionError("database touched")):
            self.assertEqual(len(self.client.get("/api/suites").json()["suites"]),320)
            r=self.client.post("/api/compare",json={"suite":0})
            self.assertEqual(r.status_code,200,r.text)
            self.assertIsNone(r.json()["run_id"])
            self.assertEqual(self.client.get("/api/history").json(),[])
            self.assertEqual(self.client.get("/api/progress").json()["attempt_count"],0)
            self.assertEqual(self.client.post("/api/compare",json={"sources":["def solve(x):return 1"]}).status_code,403)
            self.assertEqual(self.client.get("/api/runs/1").status_code,401)
            self.assertEqual(self.client.get("/healthz").json()["status"],"ok")

    def test_auth_isolation_and_review(self):
        cookie=self.register(self.client,self.username).headers["set-cookie"]
        self.assertIn("HttpOnly",cookie)
        self.assertIn("Secure",cookie)
        self.assertIn("SameSite=strict",cookie)
        self.register(self.other,self.othername)
        r=self.client.post("/api/compare",json={"suite":0}).json()
        key=r["run_id"]
        self.assertIsInstance(key,int)
        self.assertEqual(self.other.get("/api/history").json(),[])
        self.assertEqual(self.other.get(f"/api/runs/{key}").status_code,404)
        rubric=dict(correctness=4,readability=4,efficiency=4,adherence=4,edge_cases=4,quality=4)
        review=dict(ratings=[rubric,rubric],preferred=1,rationale="B passed duplicate maxima.")
        self.assertEqual(self.other.put(f"/api/runs/{key}/review",json=review).status_code,404)
        self.assertEqual(self.client.put(f"/api/runs/{key}/review",json=review).status_code,200)
        self.assertEqual(self.client.get(f"/api/runs/{key}").json()["review"]["rationale"],review["rationale"])
        self.client.post("/api/problems",json=dict(name="private",prompt="return zero",cases=[["zero",[],0]]))
        self.assertEqual(len(self.client.get("/api/suites").json()["suites"]),321)
        self.assertEqual(len(self.other.get("/api/suites").json()["suites"]),320)
        token=self.client.cookies.get(cloud.COOKIE)
        self.client.post("/api/auth/logout",json={})
        self.client.cookies.set(cloud.COOKIE,token)
        self.assertIsNone(self.client.get("/api/auth/status").json()["username"])
        self.assertEqual(self.client.get(f"/api/runs/{key}").status_code,401)
        self.client.cookies.clear()
        self.assertEqual(self.client.post("/api/auth/login",json=dict(username=self.username,password="wrong-password-long")).status_code,401)
        self.assertEqual(self.client.post("/api/auth/login",json=dict(username=self.username,password="test-password-long")).status_code,200)
        self.assertEqual(self.client.get(f"/api/runs/{key}").status_code,200)

    def test_guard_and_credential_validation(self):
        self.assertEqual(self.client.post("/api/compare",headers={"Origin":"https://evil.test"},json={}).status_code,403)
        self.assertEqual(self.client.post("/api/compare",content="x",headers={"Content-Type":"text/plain"}).status_code,415)
        self.assertEqual(self.client.post("/api/compare",content="x"*65537,headers={"Content-Type":"application/json"}).status_code,413)
        self.assertEqual(self.client.post("/api/auth/register",json=dict(username=self.username,password="test-password-long",invite="bad")).status_code,403)
        r=self.client.post("/api/auth/login",json=dict(username=self.username,password="short"))
        self.assertEqual(r.status_code,422)
        self.assertNotIn('"input"',r.text)
        r=self.client.get("/")
        self.assertIn("script-src 'self'",r.headers["content-security-policy"])
        self.assertEqual(r.headers["cache-control"],"no-store")

    def test_password_not_stored_plaintext(self):
        self.register(self.client,self.username)
        with cloud.connection(self.settings) as q:
            stored=q("SELECT password FROM cloud_accounts WHERE username=?",(self.username,)).fetchone()[0]
            self.assertNotIn("test-password-long",stored)
            self.assertTrue(cloud.check_password("test-password-long",stored))
            self.assertFalse(cloud.check_password("wrong-password-long",stored))
