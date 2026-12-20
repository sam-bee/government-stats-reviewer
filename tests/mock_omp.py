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
            if calls == 0:
                tool, args = "audit_shell", dict(command="echo '# Brief' > /brief/README.md")
            elif calls == 1:
                tool, args = "task", dict(context="Acquire fixture catalogue.", tasks=[
                    dict(name="Retrieve", agent="document-retriever",
                         task="Inspect brief and write catalogue index.",
                         solutionSpace="Official sources and catalogue.")])
            elif calls == 2:
                names = [f"{team}{i}" for team in "FH" for i in range(1, 7)]
                tool, args = "task", dict(context="sample", tasks=[
                    dict(name=name, agent="researcher", task="Test", solutionSpace="Test") for name in names])
            elif calls == 3:
                tool, args = "task", dict(context="review", tasks=[
                    dict(name="Review", agent="reviewer", task="Review", solutionSpace="Review")])
            elif calls == 4:
                tool, args = "audit_shell", dict(command="echo OK > stages.md; echo OK > summary.md")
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
            if calls == 0:
                if "/foxtrot/" in system or "/hotel/" in system:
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
                tool, args = "audit_shell", dict(
                    command=f"set -e; test -r /skills/playwright-cli/SKILL.md; "
                            f"echo OK > outcomes/{key}.md; echo OK > handoff.md")
            elif calls == 2:
                tool, args = "audit_board", dict(op="done", key=key, text="Recorded")
        elif calls == 0:
            tool, args = "audit_shell", dict(
                command="set -e; test ! -e /skills/playwright-cli; "
                        "test $(ls /foxtrot/F*/handoff.md /hotel/H*/handoff.md | wc -l) -eq 12; "
                        "echo OK > /output/review.md; "
                        "(cd /sources && jq -r 'select(.ok) | \"\\(.sha256)  \\(.path)\"' fetches.jsonl "
                        "| sort -u | sha256sum --check) > /work/hash_check.txt 2>&1; "
                        "echo exit=$? >> /work/hash_check.txt")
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
    env = dict(HOME=str(home), PATH=os.environ["PATH"], LANG="C.UTF-8", PI_CODING_AGENT_DIR=str(config),
               OMP_SKIP_VERSION_CHECK="1", FIXTURE_KEY="local-test-only", NO_PROXY="127.0.0.1,localhost",
               HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1")

    def launch(*args):
        return subprocess.run(["./run",*args],cwd=code,env=env,stdin=subprocess.DEVNULL,
                              capture_output=True,text=True,timeout=85)

    # Absent research-content is permitted by prepare_run.py; missing Mistral key fails before prepare().
    missing = launch("--max-time", "1m", "--print", "Audit now.")
    assert missing.returncode and "MISTRAL_API_KEY" in missing.stderr
    assert not server.observed and not content.exists()
    # Stage only one receipted object so hash verification runs offline; Lead writes brief and Retriever writes catalogue live.
    obj = content / "01-raw-official-documents/objects/fixture"
    obj.parent.mkdir(parents=True, exist_ok=True)
    obj.write_bytes(b"OK")
    digest = hashlib.sha256(b"OK").hexdigest()
    (content / "01-raw-official-documents/fetches.jsonl").write_text(
        json.dumps(dict(ok=True, path="objects/fixture", size=2, sha256=digest)) + "\n"
    )
    (code/".env").write_text(f"MISTRAL_API_KEY={FAKE_KEY}\n")
    result = launch("--max-time", "2m", "--print", "Carry out the complete audit now.")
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
    assert server.retriever_efforts == [
        (0, "test-d", "max", ["audit_shell", "fetch_official", "playwright_official", "web_search"]),
        (1, "test-d", "max", ["audit_shell", "fetch_official", "playwright_official", "web_search"]),
    ], server.retriever_efforts
    levels = {f"{t}{i}": "max" if (t == "f" and i in (2, 5)) or (t == "h" and i in (3, 6)) else "high"
              for t in "fh" for i in range(1, 7)}
    assert sorted(server.efforts) == [(slot, step, level) for slot, level in levels.items()
                                      for step in range(4)], server.efforts
    assert sorted(server.nano) == [(slot, step, "/v1/chat/completions", levels[slot], True, True)
                                   for slot in ("f3", "f6", "h3", "h6") for step in range(4)], server.nano
    assert FAKE_KEY not in logs[0].read_text()
    assert [(r["event"], r["batch"]) for r in rows if "batch" in r] == [
        ("batch-start", "retrieval"), ("batch-end", "retrieval"),
        ("batch-start", "research"), ("batch-end", "research"),
        ("batch-start", "review"), ("batch-end", "review")]
    assert {r["role"]: r["model"] for r in rows if r["event"]=="start"} == {
        "main": "test-a", "document-retriever": "test-d", "reviewer": "test-d",
        **{f"{t}{i}": m for t in "FH" for i,m in enumerate(["test-a", "test-d", NANO]*2, 1)},
    }
    assert all(not r[2] and not r[4] and r[3] == ("audit_board" in r[1]) for r in server.observed)
    assert (content/"00-research-brief/README.md").read_text().strip() == "# Brief"
    assert (content/"01-raw-official-documents/catalogue/index.md").read_text().strip() == "# Index"
    for folder in ("02-foxtrot-research", "03-hotel-research"):
        assert len((content/folder/"board.jsonl").read_text().splitlines())==12
    assert (content/"07-review/output/review.md").exists()
    assert (content/"08-lead-summary/summary.md").exists()
    subprocess.run(["python3", "-I", "pipeline/check_run.py", "--events", str(logs[0])], cwd=code, check=True)
    print("Real OMP dispatch, retrieval, prompt, model, board and sandbox smoke test passed")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1",0),Fixture) as server, tempfile.TemporaryDirectory() as tmp:
        server.leaked = []
        server.ready = threading.Barrier(12)
        server.observed, server.nano, server.efforts, server.retriever_efforts = [], [], [], []
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(Path(tmp),server)
        finally:
            server.shutdown()
