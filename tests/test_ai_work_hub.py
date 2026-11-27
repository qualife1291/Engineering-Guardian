"""Regression checks for the optional local orchestration hub."""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import importlib.util
import json
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from ucg.scanner import scan_files


HUB_DIR = Path(__file__).resolve().parents[1] / ".ai-work"
SPEC = importlib.util.spec_from_file_location("ai_work_test_hub", HUB_DIR / "hub.py")
hub = importlib.util.module_from_spec(SPEC)
with patch.object(sys, "path", [str(HUB_DIR), *sys.path]):
    SPEC.loader.exec_module(hub)


class HubTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        running_dir = self.root / ".ai-work" / "runtime"
        running_dir.mkdir(parents=True)
        runtime = patch.object(hub, "RUNTIME", running_dir)
        runtime.start()
        self.addCleanup(runtime.stop)
        self.tokens = {role: secrets.token_urlsafe(32) for role in hub.ROLES}
        headers = {role: f"Bearer {token}".encode() for role, token in self.tokens.items()}
        self.server = hub.Hub(0, self.root / "state.sqlite3", headers)
        self.addCleanup(self.server.server_close)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.shutdown)
        self.keys = {}

    def request(self, role, action, data=None, *, agent=None, key=None, error=None):
        headers = {"Authorization": f"Bearer {self.tokens[role]}", "Content-Type": "application/json"}
        if agent is not None:
            headers["X-AI-Work-Agent"] = agent
            headers["X-AI-Work-Agent-Key"] = self.keys.get(agent, "") if key is None else key
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request("POST", f"/{action}", json.dumps(data or {}), headers)
            response = conn.getresponse()
            payload = json.loads(response.read())
            if error:
                self.assertEqual(response.status, 400, payload)
                self.assertIn(error, payload["error"])
                return None
            self.assertEqual(response.status, 200, payload)
            return payload["result"]
        finally:
            conn.close()

    def connect(self, role, agent, **capabilities):
        response = self.request(role, "connect",
                                {"client": "test client", "model": "shared model", **capabilities},
                                agent=agent)
        self.keys[agent] = Path(response["agent_credential_file"]).read_text(encoding="utf-8").strip()

    def test_stale_readback_approval_cannot_authorize_revised_plan(self):
        self.connect("b", "coder-01", skills=["change-code"], mcps=["docs/search"])
        self.connect("b", "coder-02")
        self.request("a", "submit", {"id": "feature", "worker": "b", "brief": "Original scope",
                                    "for_agent": "coder-01", "readback": True,
                                    "skills": ["change-code"], "mcps": ["docs/search", "missing"]})
        self.assertIsNone(self.request("b", "claim", agent="coder-02"))
        first = self.request("b", "claim", agent="coder-01")
        self.assertEqual(first["phase"], "readback")
        self.assertEqual(first["capabilities"]["mcps"]["suggested"], ["docs/search"])
        self.assertEqual(first["capabilities"]["mcps"]["unavailable_hints"], ["missing"])
        readback = {"id": "feature", hub.LEASE: first[hub.LEASE], "report": "Original plan"}
        first_review = self.request("b", "readback", readback, agent="coder-01")
        self.request("a", "review-readback",
                     {"id": "feature", "decision": "revise", "note": "Check error path",
                      "brief": "Revised scope", "readback_event": first_review["readback_event"]})
        second = self.request("b", "claim", agent="coder-01")
        readback.update({hub.LEASE: second[hub.LEASE], "report": "Check error and retry"})
        current = self.request("b", "readback", readback, agent="coder-01")
        approval = {"id": "feature", "decision": "approve", "note": "Matches scope",
                    "readback_event": first_review["readback_event"]}
        self.request("a", "review-readback", approval, error="readback changed")
        self.assertIsNone(self.request("b", "claim", agent="coder-01"))
        approval["readback_event"] = current["readback_event"]
        self.request("a", "review-readback", approval)
        execution = self.request("b", "claim", agent="coder-01")
        self.assertEqual(execution["phase"], "execute")
        self.assertEqual(execution["brief"], "Revised scope")
        self.assertNotEqual(execution[hub.LEASE], second[hub.LEASE])
        completion = {"id": "feature", hub.LEASE: execution[hub.LEASE], "report": "Verified",
                      "outcome": "done", "revision": "sample-revision"}
        self.request("b", "complete", completion, agent="coder-02", error="only the agent")
        self.request("b", "complete", completion, agent="coder-01")

    def test_same_role_readers_claim_independent_jobs(self):
        self.connect("research", "research-01")
        self.connect("research", "research-02")
        self.request("research", "status", agent="research-02", key="different",
                     error="invalid agent credential")
        stages = [{"id": name, "role": "research", "brief": "Read an independent part"}
                  for name in ("first", "second")]
        self.request("a", "workflow", {"id": "flow", "plan": {"title": "Research", "stages": stages}})
        with ThreadPoolExecutor(max_workers=2) as pool:
            agents = ("research-01", "research-02")
            jobs = list(pool.map(lambda agent: self.request("research", "claim", agent=agent), agents))
        self.assertEqual({job["id"] for job in jobs}, {"flow-first", "flow-second"})
        self.assertEqual({job["claimed_by"] for job in jobs}, set(agents))


class LocalIsolationTests(unittest.TestCase):
    def test_worker_runs_adapter_from_its_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = {"id": "task", "phase": "execute", hub.LEASE: "fixture-claim"}
            submissions = []

            def local_client(action, data):
                if action == "complete":
                    submissions.append(data)
                    return
                if submissions:
                    raise KeyboardInterrupt
                return job

            # The caller stays in the Guardian checkout while the worker belongs to another project.
            program = "import json, pathlib; print(json.dumps(dict(outcome='done', report=str(pathlib.Path.cwd()))))"
            with patch.object(hub, "HERE", root / ".ai-work"), self.assertRaises(KeyboardInterrupt):
                hub.run_worker(local_client, [sys.executable, "-c", program])
            self.assertEqual(Path(submissions[0]["report"]).resolve(), root.resolve())

    def test_guardian_keeps_agent_work_directory_out_of_source_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = root / ".ai-work" / "runtime"
            runtime.mkdir(parents=True)
            (runtime / "private_fixture.py").write_text("def private_fixture(): pass\n", encoding="utf-8")
            (root / "public_source.py").write_text("def public_source(): pass\n", encoding="utf-8")
            records, skipped = scan_files(root)
            self.assertEqual([item.path for item in records], ["public_source.py"])
            self.assertEqual(skipped, [])


if __name__ == "__main__":
    unittest.main()
