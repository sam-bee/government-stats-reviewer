"""Inspect a two-team run offline: token usage, trace problems, and key artefacts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from workspace_layout import (BRIEF, DEFAULT_CONTENT, RETRIEVER, REVIEW_OUTPUT, REVIEW_WORK,
                              ROOT, SLOTS, SUMMARY, TEAMS, WORKSPACES)

TOKEN_FIELDS = ("input", "cacheRead", "cacheWrite", "output", "totalTokens")
ROLES = ["main", RETRIEVER, *SLOTS, "reviewer"]
PROBLEM_EVENTS = {"blocked", "denied", "provider-blocked", "quota-exhausted", "setup-blocked", "effort-blocked"}


def artefacts():
    yield from (f"{BRIEF}/README.md", *(f"{w}/handoff.md" for w in WORKSPACES.values()),
                f"{REVIEW_WORK}/hash_check.txt", f"{REVIEW_OUTPUT}/review.md", f"{SUMMARY}/summary.md")


def complete(usage):
    return isinstance(usage, dict) and all(type(usage.get(k)) is int and usage[k] >= 0 for k in TOKEN_FIELDS)


def usage_summary(rows):
    totals, missing = {role: Counter() for role in ROLES}, 0
    for row in rows:
        if complete(u := row.get("usage")):
            totals.setdefault(row.get("role", "unknown"), Counter()).update({k: u[k] for k in TOKEN_FIELDS})
        else:
            missing += 1
    yield "Recorded tokens (reasoning included in output)"
    yield f"{'Role':<18}" + "".join(f"{k:>14}" for k in TOKEN_FIELDS)
    groups = [(n.title(), sum((totals[s] for s in t["slots"]), Counter())) for n, t in TEAMS.items()]
    for role, counts in [*totals.items(), *groups, ("Total", sum(totals.values(), Counter()))]:
        yield f"{role:<18}" + "".join(f"{counts[k]:>14,}" for k in TOKEN_FIELDS)
    if missing:
        yield f"Responses excluded for incomplete usage data: {missing}"


def check(content, trace, *, usage_rows=None):
    rows = [json.loads(line) for line in trace.read_text().splitlines() if line.strip()]
    if not any(r["event"] == "start" and r.get("role") == "main" for r in rows):
        yield "No Lead session in event log"
    for n, row in enumerate(rows, 1):
        event, role = row["event"], row.get("role", "unknown")
        if event == "usage":
            if usage_rows is not None:
                usage_rows.append(row)
            u = row.get("usage")
            if not complete(u) or not u["totalTokens"] or sum(u[k] for k in TOKEN_FIELDS[:-1]) != u["totalTokens"]:
                yield f"Incomplete or inconsistent usage for {role}, event {n}"
            if row.get("stopReason") in ("error", "aborted"):
                yield f"Inspect {row['stopReason']} for {role}, event {n}"
        elif event in PROBLEM_EVENTS:
            yield f"Inspect {event} for {role}"
    root = content.resolve()
    for name in artefacts():
        path = root / name
        if path.is_symlink() or path.resolve() != path:
            yield f"Unexpected link {name}"
        elif not path.exists():
            yield f"Missing {name}"
        elif not path.is_file() or not path.stat().st_size:
            yield f"Empty or invalid {name}"
        elif name.endswith("/summary.md") and b"incomplete" in path.read_bytes().split(b"\n", 1)[0].lower():
            yield "Lead summary marked incomplete"
        elif name.endswith("/hash_check.txt") and path.read_text().strip().splitlines()[-1:] != ["exit=0"]:
            yield "Reviewer receipt check requires inspection"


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
        print("\n".join(usage_summary(usage)))
    except (OSError, ValueError, KeyError, RuntimeError, TypeError) as exc:
        parser.error(f"Cannot validate this run ({type(exc).__name__})")
    for issue in issues:
        print("-", issue)
    if not issues:
        print("Required artefacts found. Inspect the evidence and conclusions separately.")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
