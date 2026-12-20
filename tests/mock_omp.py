"""Dry-run the real OMP CLI with a loopback-only scripted chat endpoint and fixture data."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
FAKE_KEY = "only-local-test-mistral"
ROUTINE = {"start", "tool", "result", "usage", "delegate", "batch-start", "batch-end"}


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_error(404)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages = data["messages"]
        tools = {t["function"]["name"] for t in data.get("tools", [])}
        system = "\n".join(str(m["content"]) for m in messages if m["role"] in ("system", "developer"))
        calls = sum(m["role"] == "tool" for m in messages)
        tool, args = None, None
        if "task" in tools:
            steps = [
                ("audit_shell", dict(command="echo '# Brief' > /brief/README.md")),
                ("task", dict(context="Acquire fixture catalogue.", tasks=[
                    dict(name="Retrieve", agent="document-retriever",
                         task="Inspect brief and write catalogue index.",
                         solutionSpace="Official sources and catalogue.")])),
                ("task", dict(context="sample", tasks=[
                    dict(name=slot, agent="researcher", task="Test", solutionSpace="Test")
                    for slot in self.server.slots])),
                ("task", dict(context="review", tasks=[
                    dict(name="Review", agent="reviewer", task="Review", solutionSpace="Review")])),
                ("audit_shell", dict(command="echo OK > stages.md; echo OK > summary.md")),
            ]
            if calls < len(steps):
                tool, args = steps[calls]
        elif "fetch_official" in tools:
            self.server.retriever_efforts.append((calls, data["model"], data.get("reasoning_effort"), sorted(tools)))
            if calls == 0:
                if "/foxtrot/" in system or "/hotel/" in system:
                    self.server.leaked.append("document-retriever")
                tool, args = "audit_shell", dict(
                    command="set -e; test -r /brief/README.md; test -r /skills/playwright-cli/SKILL.md; "
                            "test ! -e /foxtrot; test ! -e /hotel; echo '# Index' > /work/index.md")
        elif "audit_board" in tools:
            name = re.search(r"Take part as ([FH][1-6])", json.dumps(messages))[1].lower()
            self.server.efforts.append((name, calls, data.get("reasoning_effort")))
            if calls == 0 and ("/foxtrot/" in system or "/hotel/" in system):
                self.server.leaked.append(name)
            if data["model"] == self.server.nano_model:
                self.server.nano.append((name, calls, self.path, data.get("reasoning_effort"),
                                         self.headers.get("Authorization") == "Bearer " + FAKE_KEY,
                                         bool(data.get("prompt_cache_key"))))
            key = "test-" + name[1]  # Same keys on separate boards.
            steps = [
                ("audit_board", dict(op="claim", key=key, text="Check test fixture")),
                ("audit_shell", dict(command=f"set -e; test -r /skills/playwright-cli/SKILL.md; "
                                             f"echo OK > outcomes/{key}.md; echo OK > handoff.md")),
                ("audit_board", dict(op="done", key=key, text="Recorded")),
            ]
            if calls < len(steps):
                tool, args = steps[calls]
        elif "audit_shell" in tools and calls == 0:
            tool, args = "audit_shell", dict(
                command="set -e; test ! -e /skills/playwright-cli; "
                        "test $(ls /foxtrot/F*/handoff.md /hotel/H*/handoff.md | wc -l) -eq 12; "
                        "echo OK > /output/review.md; "
                        "(cd /sources && jq -r 'select(.ok) | \"\\(.sha256)  \\(.path)\"' fetches.jsonl "
                        "| sort -u | sha256sum --check) > /work/hash_check.txt 2>&1; "
                        "echo exit=$? >> /work/hash_check.txt")
        self.server.observed.append((data["model"], sorted(tools), calls, tool))
        token = uuid.uuid4().hex[:12]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        delta = ({"role": "assistant", "tool_calls": [{"index": 0, "type": "function", "id": "call_" + token,
                  "function": {"name": tool, "arguments": json.dumps(args)}}]}
                 if tool else {"role": "assistant", "content": "Finished." if tools else "391"})
        for d, finish in [(delta, None), ({}, "tool_calls" if tool else "stop")]:
            item = {"id": "chatcmpl-" + token, "model": data["model"], "created": int(time.time()),
                    "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": d, "finish_reason": finish}]}
            if finish:
                item["usage"] = dict(prompt_tokens=120, completion_tokens=20, total_tokens=140)
            self.wfile.write(b"data: " + json.dumps(item).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")


def run(tmp, server):
    home = tmp / "home"
    config = home / ".omp/agent"
    config.mkdir(parents=True)
    code = tmp / "fixture-harness"
    # Copy only trusted code into a disposable test checkout, never any real settings or evidence.
    for name in ("pipeline", ".omp"):
        shutil.copytree(ROOT / name, code / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("run", "RULES.md"):
        shutil.copy2(ROOT / name, code / name)
    (code / ".venv").symlink_to(ROOT / ".venv")
    url = f"http://127.0.0.1:{server.server_port}/v1"
    (config / "models.yml").write_text(f"""providers:
  fixture:
    baseUrl: {url}
    api: openai-completions
    apiKey: FIXTURE_KEY
    models:
      - {{id: test-a, name: TestA, reasoning: true, input: [text], contextWindow: 128000, maxTokens: 4096}}
      - {{id: test-d, name: TestD, reasoning: true, input: [text], contextWindow: 128000, maxTokens: 4096, thinking: {{mode: effort, efforts: [low, high, max], defaultLevel: high, requiresEffort: true}}}}
""")
    roster = code / "pipeline/roster.json"
    original = json.loads(roster.read_text())
    original["models"].update(openai="fixture/test-a", deepseek="fixture/test-d")
    original["mistral"]["baseUrl"] = url
    roster.write_text(json.dumps(original))
    slots = [slot for team in original["teams"].values() for slot in team["slots"]]
    server.slots = slots
    server.nano_model = original["models"]["mistral"].split("/", 1)[1]
    content = tmp / "research-content"
    env = dict(HOME=str(home), PATH=os.environ["PATH"], LANG="C.UTF-8", PI_CODING_AGENT_DIR=str(config),
               OMP_SKIP_VERSION_CHECK="1", FIXTURE_KEY="local-test-only", NO_PROXY="127.0.0.1,localhost",
               HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1")

    def launch(*args):
        return subprocess.run(["./run", *args], cwd=code, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=85)

    # Missing Mistral key fails before workspace.py prepare creates research-content.
    missing = launch("--max-time", "1m", "--print", "Audit now.")
    assert missing.returncode and "MISTRAL_API_KEY" in missing.stderr
    assert not server.observed and not content.exists()
    # Stage only one receipted object so hash verification runs offline; Lead writes brief and Retriever writes catalogue live.
    obj = content / "01-raw-official-documents/objects/fixture"
    obj.parent.mkdir(parents=True, exist_ok=True)
    obj.write_bytes(b"OK")
    digest = hashlib.sha256(b"OK").hexdigest()
    (content / "01-raw-official-documents/fetches.jsonl").write_text(
        json.dumps(dict(ok=True, path="objects/fixture", size=2, sha256=digest)) + "\n")
    (code / ".env").write_text(f"MISTRAL_API_KEY={FAKE_KEY}\n")
    result = launch("--max-time", "2m", "--print", "Carry out the complete audit now.")
    logs = list((code / ".runtime").glob("*.jsonl"))
    raw_log = logs[0].read_text() if logs else ""
    rows = [json.loads(line) for line in raw_log.splitlines()]
    print(result.returncode, result.stderr[-700:], result.stdout[-900:])
    print("Fixture calls", len(server.observed), [r for r in server.observed if r[1]][:6])
    print("Setup", [(r["role"], r["model"], r.get("tools")) for r in rows if r["event"] == "start"])
    print("Nonroutine events", [r for r in rows if r["event"] not in ROUTINE or r.get("success") is False][:8])
    assert result.returncode == 0
    assert not server.leaked, server.leaked
    expected_models = {role: original["models"][cfg["model"]].split("/", 1)[1]
                       for role, cfg in original["roles"].items()}
    retriever_tools = sorted(original["tools"]["document-retriever"])
    retriever_effort = original["roles"]["document-retriever"]["effort"]
    retriever_model = expected_models["document-retriever"]
    assert server.retriever_efforts == [
        (step, retriever_model, retriever_effort, retriever_tools) for step in range(2)
    ], server.retriever_efforts
    levels = {slot.lower(): original["roles"][slot]["effort"] for slot in slots}
    assert sorted(server.efforts) == [
        (slot, step, level) for slot, level in sorted(levels.items()) for step in range(4)
    ], server.efforts
    nano_slots = sorted(slot.lower() for slot in slots if original["roles"][slot]["model"] == "mistral")
    assert sorted(server.nano) == [
        (slot, step, "/v1/chat/completions", levels[slot], True, True) for slot in nano_slots for step in range(4)
    ], server.nano
    assert logs and FAKE_KEY not in raw_log
    assert [(r["event"], r["batch"]) for r in rows if "batch" in r] == [
        (ev, batch) for batch in ("retrieval", "research", "review") for ev in ("batch-start", "batch-end")]
    assert {r["role"]: r["model"] for r in rows if r["event"] == "start"} == expected_models
    assert (content / "00-research-brief/README.md").read_text().strip() == "# Brief"
    assert (content / original["document-retriever"]["folder"] / "index.md").read_text().strip() == "# Index"
    for team in original["teams"].values():
        assert len((content / team["folder"] / "board.jsonl").read_text().splitlines()) == 2 * len(team["slots"])
    assert (content / original["reviewer"]["folder"] / "output/review.md").exists()
    assert (content / original["main"]["folder"] / "summary.md").exists()
    subprocess.run(["python3", "-Es", "pipeline/check_run.py", "--events", str(logs[0])], cwd=code, check=True)
    print("Real OMP dispatch, retrieval, model, effort, board and sandbox smoke test passed")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server, tempfile.TemporaryDirectory() as tmp:
        server.leaked, server.observed, server.nano, server.efforts, server.retriever_efforts = [], [], [], [], []
        server.slots, server.nano_model = [], ""
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(Path(tmp), server)
        finally:
            server.shutdown()
