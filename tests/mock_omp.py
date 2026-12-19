"""Dry-run the real OMP CLI with a loopback-only scripted chat endpoint and fixture data."""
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
NANO = "mistral-5-nano"
FAKE_KEY = "only-local-test-mistral"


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
            if calls < 2:
                agent = "researcher" if not calls else "reviewer"
                names = [f"{team}{i}" for team in "AC" for i in range(1, 7)] if not calls else ["Review"]
                tool, args = "task", dict(context="sample", tasks=[
                    dict(name=name, agent=agent, task="Test", solutionSpace="Test") for name in names])
            elif calls == 2:
                tool, args = "audit_shell", dict(command="echo OK > stages.md; echo OK > summary.md")
        elif "audit_board" in tools:
            name = re.search(r"Take part as ([AC][1-6])", json.dumps(messages))[1].lower()
            self.server.efforts.append((name, calls, data.get("reasoning_effort")))
            if calls == 0:
                if "/alpha/" in system or "/charlie/" in system:
                    self.server.leaked.append(name)
                self.server.ready.wait(timeout=20)
            if data["model"] == NANO:
                self.server.nano.append((name, calls, self.path, data.get("reasoning_effort"),
                                         self.headers.get("Authorization") == "Bearer " + FAKE_KEY,
                                         bool(data.get("prompt_cache_key"))))
            key = "test-" + name[1]  # Same keys on separate boards.
            if calls == 0:
                tool, args = "audit_board", dict(op="claim", key=key, text="Check test fixture")
            elif calls == 1:
                tool, args = "audit_shell", dict(command=f"echo OK > outcomes/{key}.md; echo OK > handoff.md")
            elif calls == 2:
                tool, args = "audit_board", dict(op="done", key=key, text="Recorded")
        elif calls == 0:
            tool, args = "audit_shell", dict(command="set -e; test $(ls /alpha/A*/handoff.md /charlie/C*/handoff.md | wc -l) -eq 12; echo OK > /output/review.md; echo objects/fixture: OK > hash_check.txt; echo exit=0 >> hash_check.txt")
        trace = (data["model"], sorted(tools), "⁂ Coop" in system, "cannot delegate" in system,
                 "Research Assistant" in system, calls, tool)
        self.server.observed.append(trace)
        token = uuid.uuid4().hex[:12]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        delta = {"role": "assistant", "content": "Finished." if tools else "391"}
        if tool:
            delta = {"role": "assistant", "tool_calls": [{"index": 0, "type": "function", "id": "call_" + token,
                     "function": {"name": tool, "arguments": json.dumps(args)}}]}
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
    for name in ["pipeline", ".omp"]:
        shutil.copytree(ROOT / name, code / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ["run", "RULES.md"]:
        shutil.copy2(ROOT/name, code/name)
    (code / ".venv").symlink_to(ROOT / ".venv")
    (config/"models.yml").write_text(f"""providers:
  fixture:
    baseUrl: http://127.0.0.1:{server.server_port}/v1
    api: openai-completions
    apiKey: FIXTURE_KEY
    models:
      - {{id: test-a, name: TestA, reasoning: true, input: [text], contextWindow: 128000, maxTokens: 4096}}
      - id: test-d
        name: TestD
        reasoning: true
        input: [text]
        contextWindow: 128000
        maxTokens: 4096
        thinking: {{mode: effort, efforts: [low, high, max], defaultLevel: high, requiresEffort: true}}
""")
    roster = code / "pipeline/roster.json"
    original = json.loads(roster.read_text())
    original["models"].update(openai="fixture/test-a", deepseek="fixture/test-d")
    original["mistral"]["baseUrl"] = f"http://127.0.0.1:{server.server_port}/v1"
    roster.write_text(json.dumps(original))
    content = tmp / "research-content"
    for name in ["00-research-brief/README.md", "01-raw-official-documents/catalogue/index.md",
                 "01-raw-official-documents/objects/fixture", "01-raw-official-documents/fetches.jsonl"]:
        path = content/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(ok=True,path="objects/fixture",size=2,sha256="a"*64))
                        if name.endswith(".jsonl") else "OK")
    env = dict(HOME=str(home), PATH=os.environ["PATH"], LANG="C.UTF-8", PI_CODING_AGENT_DIR=str(config),
               OMP_SKIP_VERSION_CHECK="1", FIXTURE_KEY="local-test-only", NO_PROXY="127.0.0.1,localhost",
               HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1")

    def launch(*args):
        return subprocess.run(["./run",*args],cwd=code,env=env,stdin=subprocess.DEVNULL,
                              capture_output=True,text=True,timeout=85)

    for arg in ("trio", "mixed", "astra", "deepseek"):
        invalid = launch(arg)
        assert invalid.returncode and "Usage: ./run" in invalid.stderr
    missing = launch("--max-time", "1m")
    assert missing.returncode and "MISTRAL_API_KEY" in missing.stderr
    assert not server.observed and not list(content.glob("??-*-research"))
    (code/".env").write_text(f"MISTRAL_API_KEY={FAKE_KEY}\n")
    result = launch()
    logs = list((code/".runtime").glob("*.jsonl"))
    rows = [json.loads(line) for line in logs[0].read_text().splitlines()] if logs else []
    print(result.returncode, result.stderr[-700:],result.stdout[-900:])
    print("Fixture calls", len(server.observed), [r for r in server.observed if r[1]][:6])
    print("Setup", [(r["role"],r["model"],r.get("tools"),r.get("level"),r.get("accurate")) for r in rows
                    if r["event"] in ("start","prompt")])
    print("Nonroutine events", [r for r in rows if r["event"] not in
        ("start","prompt","tool","result","usage","delegate","batch-start","batch-end") or r.get("success") is False][:8])
    assert result.returncode == 0
    assert not server.leaked, server.leaked
    levels = {f"{t}{i}": "max" if t=="c" and i in (2,3,5,6) else "high"
              for t in "ac" for i in range(1,7)}
    assert sorted(server.efforts) == [(slot, step, level) for slot, level in levels.items()
                                      for step in range(4)], server.efforts
    assert sorted(server.nano) == [(slot, step, "/v1/chat/completions", levels[slot], True, True)
                                   for slot in ("a3", "a6", "c3", "c6") for step in range(4)], server.nano
    assert FAKE_KEY not in logs[0].read_text()
    assert [(r["event"], r["batch"]) for r in rows if "batch" in r] == [
        ("batch-start", "research"), ("batch-end", "research"),
        ("batch-start", "review"), ("batch-end", "review")]
    assert {r["role"]: r["model"] for r in rows if r["event"]=="start"} == {
        "main": "test-a", "reviewer": "test-d",
        **{f"{t}{i}": m for t in "AC" for i,m in enumerate(["test-a", "test-d", NANO]*2, 1)},
    }
    assert all(not r[2] and not r[4] and r[3] == ("audit_board" in r[1]) for r in server.observed)
    for folder in ("02-alpha-research", "03-charlie-research"):
        assert len((content/folder/"board.jsonl").read_text().splitlines())==12
    assert (content/"07-review/output/review.md").exists()
    assert (content/"08-lead-summary/summary.md").exists()
    subprocess.run(["python3", "-I", "pipeline/check_run.py", "--events", str(logs[0])], cwd=code, check=True)
    print("Real OMP dispatch, prompt, model, board and sandbox smoke test passed")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1",0),Fixture) as server, tempfile.TemporaryDirectory() as tmp:
        server.leaked = []
        server.ready = threading.Barrier(12)
        server.observed, server.nano, server.efforts = [], [], []
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(Path(tmp),server)
        finally:
            server.shutdown()
