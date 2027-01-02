"""scripts/local.sh: python3 -m unittest scripts/tests/test_local.py

A server and a `claude` that are both fake: what matters is what the real one would receive.
"""
import json
import os
import pty
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "local.sh"
GEMMA = {"id": "gemma-4-26b", "meta": {"n_ctx": 65536}}


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        fake = self.d / "claude"
        fake.write_text("#!/usr/bin/env python3\nimport json, os, sys\nprint(json.dumps([sys.argv[1:], dict(os.environ)]))\n")
        fake.chmod(0o755)
        self.answer = json.dumps({"data": [GEMMA]})
        test = self

        class Server(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if self.path == "/v1/models" else 404)
                self.end_headers()
                self.wfile.write(test.answer.encode())

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def run_local(self, *args, **env):
        r = subprocess.run(["/bin/bash", SCRIPT, *args], capture_output=True, text=True, timeout=30,
                           env={"PATH": f"{self.d}:{os.environ['PATH']}", "HOME": str(self.d), "LOCAL_URL": self.url, **env})
        if r.returncode:
            return r.returncode, r.stderr.strip()
        argv, env = json.loads(r.stdout)
        self.assertEqual(argv[0], "--settings")
        self.settings = json.loads(argv[1])
        return argv[2:], env, self.settings["env"]

    def test_everything_goes_to_the_local_server(self):
        args, env, settings = self.run_local("-p", "it's \"this\" $HOME", ANTHROPIC_API_KEY="k", CLAUDE_CODE_USE_BEDROCK="1", CLAUDE_CODE_USE_VERTEX="1")
        self.assertEqual(args, ["-p", "it's \"this\" $HOME"])
        for where in (env, settings):
            self.assertEqual(where["ANTHROPIC_BASE_URL"], self.url)
            self.assertEqual({v for k, v in where.items() if "MODEL" in k}, {"gemma-4-26b"})
            self.assertEqual((where["CLAUDE_CODE_MAX_CONTEXT_TOKENS"], where["LOCAL_SESSION"]), ("65536", "1"))
            self.assertFalse({k: v for k, v in where.items() if "_USE_" in k or k == "ANTHROPIC_API_KEY" if v})
        # with one of these on in the user's settings.json, Claude Code ignores the address
        for cloud in ("BEDROCK", "VERTEX", "FOUNDRY", "MANTLE", "ANTHROPIC_AWS", "ANTHROPIC_GOOGLE_CLOUD", "GATEWAY"):
            self.assertEqual(settings[f"CLAUDE_CODE_USE_{cloud}"], "")

    def test_nothing_goes_around_the_local_server(self):
        for theirs, before in (({}, ""), ({"NO_PROXY": "intranet"}, "intranet,"), ({"no_proxy": "intranet"}, "intranet,")):
            _, env, settings = self.run_local(HTTPS_PROXY="http://127.0.0.1:1", http_proxy="http://127.0.0.1:1", CLAUDE_CODE_ENABLE_TELEMETRY="1",
                                              ENABLE_BETA_TRACING_DETAILED="1", BETA_TRACING_ENDPOINT="http://127.0.0.1:1",
                                              ANTHROPIC_UNIX_SOCKET="/tmp/x.sock", **theirs)
            for where in (env, settings):
                for name in ("NO_PROXY", "no_proxy"):  # without it the proxy gets the conversation, even for localhost
                    self.assertEqual(where[name], before + "localhost,127.0.0.1,127.0.0.1")
                for name in ("CLAUDE_CODE_ENABLE_TELEMETRY", "ENABLE_BETA_TRACING_DETAILED", "BETA_TRACING_ENDPOINT"):
                    self.assertEqual(where[name], "")
                self.assertFalse(where.get("ANTHROPIC_UNIX_SOCKET"))
                self.assertEqual(where["CLAUDE_CODE_DISABLE_AUTO_MEMORY"], "1")  # plain `claude` would read those notes later
        self.assertEqual((self.settings["disableAutoMode"], self.settings["enforceAvailableModels"]), ("disable", False))

    def test_in_a_terminal_it_says_how_to_pick_the_session_up(self):
        (self.d / "claude").write_text("#!/bin/sh\necho 'Resume this session with: claude --resume x'\nexit 7\n")
        far, near = pty.openpty()
        self.addCleanup(os.close, far)
        r = subprocess.run(["/bin/bash", SCRIPT], stdout=near, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, timeout=30,
                           env={"PATH": f"{self.d}:{os.environ['PATH']}", "HOME": str(self.d), "LOCAL_URL": self.url})
        os.close(near)
        self.assertEqual(r.returncode, 7)
        self.assertIn(f"{SCRIPT} --resume, not plain `claude`", r.stderr)

    def test_an_address_written_another_way(self):
        for url in (self.url + "/", self.url + "/v1", self.url + "/v1/", self.url.replace("http", "HTTP"), self.url.removeprefix("http://")):
            with self.subTest(url):
                self.assertEqual(self.run_local(LOCAL_URL=url)[1]["ANTHROPIC_BASE_URL"].lower(), self.url)

    def test_settings_of_their_own_would_undo_it(self):
        for args in (["--settings", "x.json"], ["--settings=x.json"]):
            self.assertEqual(self.run_local(*args)[0], 64)

    def test_which_model_and_how_much_context(self):
        self.answer = json.dumps({"data": [{"id": "qwen3.5:latest"}, {"id": "other"}]})
        for env, model, context in (({"LOCAL_MODEL": "qwen3.5"}, "qwen3.5", "64000"),
                                    ({"LOCAL_MODEL": "other", "LOCAL_CONTEXT": "90000"}, "other", "90000")):
            settings = self.run_local(**env)[2]
            self.assertEqual((settings["ANTHROPIC_MODEL"], settings["CLAUDE_CODE_MAX_CONTEXT_TOKENS"]), (model, context))
        for meta, context in (({"n_ctx": 65536.0}, "65536"), ({"n_ctx": "a lot"}, "64000"), (None, "64000"), ("x", "64000")):
            self.answer = json.dumps({"data": [{"id": "x", "meta": meta}]})
            self.assertEqual(self.run_local()[2]["CLAUDE_CODE_MAX_CONTEXT_TOKENS"], context)

    def test_it_says_what_is_wrong(self):
        for answer, env, words in (
                (self.answer, {"LOCAL_URL": "http://127.0.0.1:1"}, "No model server answers"),
                ("<html>", {}, "is not a model server"), ("[]", {}, "is not a model server"), ('{"data": []}', {}, "has no model. Load one"),
                # LM Studio lists everything downloaded: the first one can be for embeddings
                (json.dumps({"data": [{"id": "nomic-embed"}, {"id": "qwen3.5"}]}), {}, "several models: nomic-embed, qwen3.5. Say which one with LOCAL_MODEL"),
                (self.answer, {"LOCAL_MODEL": "qwen"}, "does not have qwen. It has: gemma-4-26b"),
                (self.answer, {"LOCAL_CONTEXT": "64k"}, "a number of tokens"),
                (json.dumps({"data": [{"id": "x", "meta": {"n_ctx": 4096}}]}), {}, "4096 tokens of context")):
            with self.subTest(words):
                self.answer = answer
                code, error = self.run_local(**env)
                self.assertEqual(code, 1)
                self.assertIn(words, error)
                self.assertNotIn("Traceback", error)


if __name__ == "__main__":
    unittest.main()
