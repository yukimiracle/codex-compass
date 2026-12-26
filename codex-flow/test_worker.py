# Modified for Codex Compass 3D: cover scoped authorization and supervision behavior.
"""Offline checks for the optional reviewer. No test launches Codex."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_worker as worker


def packet():
    return dict(goal="workflow", level="review", reason="escalation", scope="bound",
                progress=0, misses=2, history=[dict(n=3, kind="detect", batch=False),
                                               dict(n=7, kind="segment", batch=True)])


def reply(**changes):
    value = dict(verdict="unclear", reason="只有两个动作，证据不足", next="核对同组样本结果", evidence=7)
    return dict(value, **changes)


def stream(text, *extra):
    messages = [dict(type="thread.started"), dict(type="item.completed", item=dict(type="error")),
                dict(type="turn.started"), *extra,
                dict(type="item.completed", item=dict(type="agent_message", text=text)),
                dict(type="turn.completed")]
    return b"\n".join(json.dumps(m).encode() for m in messages)


class ReviewWorker(unittest.TestCase):
    def test_snapshot_counts_only(self):
        signals = dict(associated=1, unassigned=3, failed_tests=2)
        p = dict(packet(), signals=signals)
        prompt, _ = worker._request(p)
        self.assertEqual(json.loads(prompt.splitlines()[-1]), p)
        for invalid in (None, [], {}, dict(signals, path="secret"), dict(signals, associated="2"),
                        dict(signals, unassigned=False), dict(signals, failed_tests=-1)):
            with self.assertRaisesRegex(ValueError, "^invalid_packet$"):
                worker._request(dict(p, signals=invalid))

    def test_closed_input_and_recursion(self):
        bad = [dict(packet(), level="private"), dict(packet(), file="private"),
               dict(packet(), history=[]), dict(packet(), misses=True), dict(packet(), progress=-1),
               dict(packet(), history=packet()["history"] * 2)]
        for change in (dict(n=False), dict(kind="private"), dict(batch="private"), dict(cmd="private")):
            data = packet()
            data["history"][0].update(change)
            bad.append(data)
        with patch.object(worker, "_run") as run:
            for value in bad:
                with self.assertRaisesRegex(ValueError, "^invalid_packet$"):
                    worker.review(value)
            for seconds in (-1, 0, float("nan"), float("inf"), 45.001, 46, True):
                with self.assertRaisesRegex(ValueError, "^invalid_packet$"):
                    worker.review(packet(), timeout=seconds)
            with patch.dict(os.environ, {worker._GUARD: "1"}):
                with self.assertRaisesRegex(ValueError, "^recursive$"):
                    worker.review(packet())
            run.assert_not_called()

    def test_default_and_background_timeouts(self):
        with patch.object(worker, "_run", return_value=stream(json.dumps(reply()))) as run:
            self.assertEqual(worker.review(packet()), reply())
            self.assertEqual(run.call_args.args[-1], 18)
            for seconds in (18.5, 40, 45):
                self.assertEqual(worker.review(packet(), timeout=seconds), reply())
                self.assertEqual(run.call_args.args[-1], seconds)

    def test_own_context_read_only(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "codex.exe" if os.name == "nt" else "codex")
            path.touch()
            path.chmod(0o700)
            with patch.object(os, "get_exec_path", return_value=[".", os.getcwd(), root]):
                cmd = worker._command()
            self.assertEqual(cmd[0], str(path))
            self.assertEqual(cmd[-1], "-")
            self.assertEqual(cmd[cmd.index("--sandbox") + 1], "read-only")
            for flag in ("--no-daemon", "--ignore-user-config", "--no-subagents", "--ephemeral",
                         "web_search=disabled", "project_doc_max_bytes=0", "approval_policy=never"):
                self.assertIn(flag, cmd)
            self.assertFalse({"--trust", "--ignore-rules", "--dangerously-bypass-hook-trust"} & set(cmd))
            for feature in ("plugins", "shell_tool", "unified_exec", "apps", "computer_use"):
                self.assertEqual(cmd[cmd.index(feature) - 1], "--disable")
        with patch.dict(os.environ, {"CODEX_SESSION_ID": "private", "PROJECT_SECRET": "private",
                                     "CODEX_SANDBOX_NETWORK_DISABLED": "1"}):
            env = worker._environment()
            self.assertEqual(env[worker._GUARD], "1")
            self.assertEqual(env["CODEX_SANDBOX_NETWORK_DISABLED"], "1")
            self.assertNotIn("PROJECT_SECRET", env)
            self.assertNotIn("CODEX_SESSION_ID", env)

    def test_complete_response_only(self):
        prompt, schema = worker._request(packet())
        self.assertEqual(json.loads(prompt.splitlines()[-1]), packet())
        valid = stream(json.dumps(reply()))
        self.assertEqual(worker._answer(valid, schema), reply())
        bad = [b"{}", valid[:valid.rindex(b"\n")], b"x" * 65537, stream('{"verdict":"a","verdict":"b"}'),
               stream(json.dumps(reply()), dict(type="item.started", item=dict(type="command_execution")))]
        for change in (dict(evidence=2), dict(evidence=True), dict(evidence="7"), dict(verdict="ok"),
                       dict(extra=1), dict(reason=""), dict(next="执行 /tmp/test"), dict(next="看" * 65)):
            bad.append(stream(json.dumps(reply(**change))))
        for raw in bad:
            with patch.object(worker, "_run", return_value=raw):
                with self.assertRaisesRegex(ValueError, "^invalid_response$"):
                    worker.review(packet())

    def test_user_visible_failures_are_sanitized(self):
        with patch.object(worker, "_run", return_value=stream(json.dumps(reply()))) as run:
            self.assertEqual(worker.review(packet()), reply())
            run.return_value = b"private"
            with self.assertRaisesRegex(ValueError, "^invalid_response$"):
                worker.review(packet())
            for failure, code in ((OSError("private"), "unavailable"),
                                  (subprocess.TimeoutExpired("private", 1), "timeout")):
                run.side_effect = failure
                with self.assertRaisesRegex(ValueError, "^" + code + "$"):
                    worker.review(packet())

    def test_local_transport(self):
        prompt, schema = worker._request(packet())
        check = """
import json, os, sys
assert os.listdir() == ['schema.json']
with open('schema.json') as f:
    assert json.load(f)['additionalProperties'] is False
assert os.environ['CODEX_FLOW_REVIEW_WORKER'] == '1'
assert json.loads(sys.stdin.buffer.read().splitlines()[-1])['history'][0]['n'] == 3
sys.stderr.write('private')
print(json.dumps(os.getcwd()))
"""
        with patch.object(worker, "_command", return_value=[sys.executable, "-B", "-c", check]):
            raw = worker._run(prompt, schema, 5)
            self.assertNotIn(b"private", raw)
            self.assertFalse(Path(json.loads(raw)).exists())

    def test_timeout_reaps_descendants(self):
        # The grandchild records startup and would create a second marker if
        # the worker timed out without terminating the entire process tree.
        with tempfile.TemporaryDirectory() as folder:
            started, orphan = Path(folder, "started"), Path(folder, "orphan")
            sleeper = ("from pathlib import Path; import time;"
                       "Path(%r).touch(); time.sleep(1.5); Path(%r).touch()" % (str(started), str(orphan)))
            run = ("import subprocess,sys; sys.stdin.buffer.read();"
                   "subprocess.call([sys.executable,'-B','-c',%r])" % sleeper)
            with patch.object(worker, "_command", return_value=[sys.executable, "-B", "-c", run]):
                with self.assertRaises(subprocess.TimeoutExpired):
                    worker._run(*worker._request(packet()), timeout=1)
                self.assertTrue(started.exists())
                time.sleep(1.6)
                self.assertFalse(orphan.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
