"""Inspect a two-team run offline. Never execute submissions or rehash evidence."""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from board import replay
from workspace_layout import (BOARDS, BRIEF, CATALOGUE, DEFAULT_CONTENT, RETRIEVER, REVIEW_OUTPUT, REVIEW_WORK,
                              ROOT, SLOTS, SOURCES, SUMMARY, TEAMS, WORKSPACES, effort, model)
sys.path.pop(0)

TOKEN_FIELDS = ("input", "cacheRead", "cacheWrite", "output", "totalTokens")
REQUIRED_ROLES = ["main", *SLOTS, "reviewer"]
ROLES = ["main", RETRIEVER, *SLOTS, "reviewer"]


def artefacts():
    yield f"{BRIEF}/README.md"
    yield f"{CATALOGUE}/index.md"
    yield f"{SOURCES}/fetches.jsonl"
    yield from BOARDS
    for work in WORKSPACES.values():
        yield f"{work}/handoff.md"
    yield f"{REVIEW_WORK}/hash_check.txt"
    yield f"{REVIEW_OUTPUT}/review.md"
    yield f"{SUMMARY}/stages.md"
    yield f"{SUMMARY}/summary.md"


def complete(usage):
    return all(type(usage.get(k)) is int and usage[k] >= 0 for k in TOKEN_FIELDS)


def usage_summary(rows):
    totals = {role: Counter() for role in ROLES}
    missing = 0
    for row in rows:
        if not complete(row["usage"]):
            missing += 1
            continue
        totals.setdefault(row["role"], Counter()).update({k: row["usage"][k] for k in TOKEN_FIELDS})
    yield "Recorded tokens (reasoning included in output)"
    yield f"{'Role':<18}" + "".join(f"{key:>14}" for key in TOKEN_FIELDS)
    groups = [(name.title(), sum((totals[s] for s in team["slots"]), Counter()))
              for name, team in TEAMS.items()]
    for role, counts in [*totals.items(), *groups, ("Total", sum(totals.values(), Counter()))]:
        yield f"{role:<18}" + "".join(f"{counts[key]:>14,}" for key in TOKEN_FIELDS)
    if missing:
        yield f"Responses excluded for incomplete usage data: {missing}"


def expected_tools(role):
    tools = {"audit_shell"}
    if role == "main":
        tools.add("task")
    elif role == RETRIEVER:
        tools |= {"fetch_official", "playwright_official", "web_search"}
    elif role in SLOTS:
        tools |= {"audit_board", "playwright_official", "web_search"}
    return tools


def check(content, trace, *, usage_rows=None):
    rows = [json.loads(line) for line in trace.read_text().splitlines()]
    lead = next((row for row in rows if row["event"] == "start" and row["role"] == "main"), None)
    if not lead:
        yield "No Lead session in event log"
        return
    starts, prompts, last, responses = {}, {}, {}, Counter()
    retrievers = []
    for n, row in enumerate(rows):
        event, role = row["event"], row["role"]
        if event == "usage" and usage_rows is not None:
            usage_rows.append(row)
        if role not in ROLES:
            yield f"Unexpected role {role}"
            continue
        if row.get("provider", "") + "/" + row.get("model", "") != model(role):
            yield f"Unexpected assignment for {role}, event {n+1}"
        if event == "start":
            if role == RETRIEVER:
                retrievers.append({"id": row.get("id"), "start": n, "prompt": None, "responses": 0, "last": None})
            else:
                if role in starts:
                    yield f"Duplicate start for {role}"
                starts[role] = n
            if set(row["tools"]) != expected_tools(role):
                yield f"Unexpected tools for {role}"
            if role != "main" and row.get("parent") != lead["id"]:
                yield f"Unexpected parent for {role}"
        elif event == "prompt":
            if role == RETRIEVER:
                session = next((s for s in reversed(retrievers) if s["id"] == row.get("id")), None)
                if not session or session["prompt"] is not None:
                    yield f"Unexpected prompt order for {role}"
                else:
                    session["prompt"] = n
            else:
                if role not in starts or role in prompts:
                    yield f"Unexpected prompt order for {role}"
                prompts[role] = n
            if not row["accurate"] or row["level"] != effort(role) or row.get("wire") != effort(role):
                yield f"Inspect prompt or effort for {role}"
        elif event == "usage":
            if role == RETRIEVER:
                session = next((s for s in reversed(retrievers) if s["id"] == row.get("id")), None)
                if not session or session["prompt"] is None:
                    yield f"Missing prompt before response from {role}"
                else:
                    session["responses"] += 1
                    session["last"] = n
            else:
                if role not in prompts:
                    yield f"Missing prompt before response from {role}"
                responses[role] += 1
                last[role] = n
            u = row["usage"]
            if not complete(u) or not u["totalTokens"] or sum(u[k] for k in TOKEN_FIELDS[:-1]) != u["totalTokens"]:
                yield f"Incomplete or inconsistent usage for {role}, event {n+1}"
            served = row.get("actualProvider", "") + "/" + row.get("actualModel", "")
            if row["level"] != effort(role) or served != model(role):
                yield f"Inspect serving model or effort for {role}, event {n+1}"
            if row.get("stopReason") in ("error", "aborted"):
                yield f"Inspect {row['stopReason']} for {role}, event {n+1}"
        elif event in ("blocked", "denied", "provider-blocked", "quota-exhausted", "setup-blocked", "effort-blocked"):
            yield f"Inspect {event} for {role}"
    for role in REQUIRED_ROLES:
        if role not in starts or role not in prompts or not responses[role]:
            yield f"Missing start, prompt or usage for {role}"
        elif rows[last[role]].get("stopReason") != "stop":
            yield f"Check final stop for {role}"
    for session in retrievers:
        if session["prompt"] is None or not session["responses"]:
            yield f"Missing start, prompt or usage for {RETRIEVER}"
        elif rows[session["last"]].get("stopReason") != "stop":
            yield f"Check final stop for {RETRIEVER}"
    if retrievers and all(slot in starts for slot in SLOTS):
        first_research = min(starts[s] for s in SLOTS)
        last_retrieval = max(s["last"] if s["last"] is not None else s["start"] for s in retrievers)
        if last_retrieval >= first_research:
            yield "Retrieval did not finish before research"
    if all(slot in last for slot in SLOTS):
        if any(slot not in prompts for slot in SLOTS) or max(prompts[s] for s in SLOTS) >= min(last[s] for s in SLOTS):
            yield "Twelve-way overlap unconfirmed"
        if "reviewer" in starts and starts["reviewer"] <= max(last[s] for s in SLOTS):
            yield "Review before the end of research"
    if "main" in last and "reviewer" in last and last["main"] <= last["reviewer"]:
        yield "Lead did not finish after review"
    yield from check_files(content.resolve(), datetime.fromisoformat(lead["utc"]).timestamp())


def check_files(content, beginning):
    def issue(name):
        path = content / name
        if path.resolve() != path:
            return f"Unexpected link {name}"
        try:
            info = path.stat()
        except FileNotFoundError:
            return f"Missing {name}"
        if not stat.S_ISREG(info.st_mode) or not info.st_size:
            return f"Empty or invalid {name}"
        if info.st_mtime < beginning and not name.startswith((f"{BRIEF}/", f"{SOURCES}/")):
            return f"Predates this run {name}"

    for name in artefacts():
        if problem := issue(name):
            yield problem
        elif name.endswith("/summary.md"):
            with (content/name).open("rb") as f:
                if b"incomplete" in f.readline(256).lower():
                    yield "Lead summary marked incomplete"
        elif name.endswith("/hash_check.txt"):
            lines = (content/name).read_text().strip().splitlines()
            receipt = f"{SOURCES}/fetches.jsonl"
            if lines[-1:] != ["exit=0"]:
                yield "Reviewer receipt check requires inspection"
            elif not issue(receipt):
                entries = [json.loads(line) for line in (content/receipt).read_text().splitlines()]
                expected = {row["path"] + ": OK" for row in entries if row["ok"]}
                if not expected or sorted(lines[:-1]) != sorted(expected):
                    yield "Reviewer log does not match all successful receipt paths"
        elif name in BOARDS:
            team = BOARDS[name]
            with (content/name).open() as stream:
                tasks = replay(stream, team)
            owners = set()
            for key, item in tasks.items():
                if item["state"] == "active":
                    yield f"Unfinished claim {team}/{key}"
                elif item["state"] in ("done", "blocked"):
                    owners.add(item["owner"])
                    if problem := issue(f"{WORKSPACES[item['owner']]}/outcomes/{key}.md"):
                        yield problem
            for slot in TEAMS[team]["slots"]:
                if slot not in owners:
                    yield f"No recorded closeout for {slot}"
    output = content / REVIEW_OUTPUT
    if output.resolve() == output and output.is_dir():
        for item in output.iterdir():
            if item.name != "review.md":
                yield f"Unexpected {REVIEW_OUTPUT}/{item.name}. Keep working files in {REVIEW_WORK}/"
    for slot in SLOTS:
        reports = content / WORKSPACES[slot] / "outcomes"
        if reports.resolve() == reports and reports.is_dir():
            if any(p.suffix != ".md" or p.is_symlink() or not p.is_file() for p in reports.iterdir()):
                yield f"Misplaced entries in {slot}/outcomes"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--content", type=Path, default=DEFAULT_CONTENT)
    parser.add_argument("--events", type=Path, help="Default to the latest local launch trace")
    args = parser.parse_args()
    log = args.events or max((ROOT / ".runtime").glob("*.jsonl"), default=None)
    if not log:
        parser.error("No launch trace. Pass --events PATH")
    print(f"Checking {args.content} against {log.name}")
    usage = []
    try:
        issues = list(check(args.content, log, usage_rows=usage))
        for line in usage_summary(usage):
            print(line)
    except (OSError, ValueError, KeyError, RuntimeError, TypeError) as exc:
        parser.error(f"Cannot validate this run ({type(exc).__name__})")
    for issue in issues:
        print("-", issue)
    if issues:
        return 1
    print("Required stages and files found. Inspect the evidence and conclusions separately.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
