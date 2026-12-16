"""Check a local investigation's handoffs without calling any model or executing submitted files."""
import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parents[1]
ROSTER = json.loads((ROOT / "pipeline/roster.json").read_text())
TEAMS = {name: team["folder"] for name, team in ROSTER["teams"].items()}
REVIEW = ROSTER["reviewer"]["folder"]
TOKEN_FIELDS = ("input", "cacheRead", "cacheWrite", "output", "totalTokens")


def artefacts():
    summary = ROSTER["main"]["folder"]
    yield "00-research-brief/README.md"
    yield ROSTER["document-retriever"]["folder"] + "/index.md"
    yield "01-raw-official-documents/fetches.jsonl"
    for folder in TEAMS.values():
        for name in ("plan/coverage.md", "research-outcomes/draft.md", "research-outcomes/final.md"):
            yield f"{folder}/{name}"
    yield f"{REVIEW}/output/review.md"
    yield f"{summary}/stages.md"
    yield f"{summary}/summary.md"


def usage_summary(rows):
    """Count each response once. Reasoning is already part of output."""
    totals = {}
    missing = 0
    for row in rows:
        role, usage = row["role"], row["usage"]
        if not all(type(usage.get(key)) is int and usage[key] >= 0 for key in TOKEN_FIELDS):
            missing += 1
            continue
        group = role.removesuffix("-researcher").removesuffix("-research-assistant")
        totals.setdefault(group, Counter()).update({key: usage[key] for key in TOKEN_FIELDS})
    if totals:
        yield "Recorded tokens (team totals include assistants)"
        yield f"{'Role':<20}" + "".join(f"{key:>14}" for key in TOKEN_FIELDS)
        totals["Total"] = sum(totals.values(), Counter())
        for group, counts in totals.items():
            yield f"{group:<20}" + "".join(f"{counts[key]:>14,}" for key in TOKEN_FIELDS)
    if missing:
        yield f"Responses excluded for incomplete usage data: {missing}"


def check(content, trace, *, usage_rows=None):
    researchers = [f"{name}-researcher" for name in TEAMS]
    starts = Counter()
    beginning = None
    reviewed = None
    with trace.open() as f:
        for line in f:
            event = json.loads(line)
            if event["event"] == "usage" and usage_rows is not None:
                usage_rows.append(event)
            if event["event"] == "start":
                role = event["role"]
                starts[role] += 1
                if role == "main" and beginning is None:
                    beginning = datetime.fromisoformat(event["utc"]).timestamp()
                if role == "reviewer" and reviewed is None:
                    reviewed = starts.copy()
                if role.endswith(("-researcher", "-research-assistant")):
                    team = role.split("-", 1)[0]
                    if team not in TEAMS:
                        yield f"Unexpected role {role}"
                    elif not ROSTER["teams"][team]["skills"] and event.get("skillCount"):
                        yield f"Unexpected skills for {role}"
            elif event["event"] in ("blocked", "denied", "provider-blocked", "skills-blocked"):
                yield f"Inspect {event['event']} event for {event['role']}"
    if beginning is None:
        yield "No Lead session in event log"
        return
    required = {"document-retriever": 1, **dict.fromkeys(researchers, 2), "reviewer": 1}
    for role, minimum in required.items():
        if starts[role] < minimum:
            yield f"Missing stage for {role} ({starts[role]}/{minimum} starts)"
        elif role in researchers and reviewed is not None and reviewed[role] < minimum:
            yield f"Review started before the second pass for {role}"
    content = content.resolve()
    for name in artefacts():
        path = content / name
        if path.resolve() != path:
            yield f"Unexpected link {name}"
            continue
        try:
            info = path.stat()
        except FileNotFoundError:
            yield f"Missing {name}"
            continue
        if not stat.S_ISREG(info.st_mode) or not info.st_size:
            yield f"Empty or invalid {name}"
        elif info.st_mtime < beginning and not name.startswith("00-"):
            yield f"Predates this run {name}"
        elif name.endswith("/summary.md"):
            with path.open("rb") as handle:
                if b"incomplete" in handle.readline(256).lower():
                    yield "Lead summary marked incomplete"
    output = content / REVIEW / "output"
    if output.resolve() == output and output.is_dir():
        for entry in output.iterdir():
            if entry.name != "review.md":
                yield f"Unexpected {REVIEW}/output/{entry.name}. Keep working files in {REVIEW}/work/"
    for folder in TEAMS.values():
        outcomes = content / folder / "research-outcomes"
        if outcomes.resolve() == outcomes and outcomes.is_dir():
            misplaced = sum(1 for item in outcomes.iterdir()
                            if item.suffix != ".md" or item.is_symlink() or not item.is_file())
            if misplaced:
                yield f"{folder}/research-outcomes has {misplaced} entries other than Markdown write-ups"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--content", type=Path, default=os.environ.get("AUDIT_CONTENT_DIR")
                        or ROOT.parent / ROSTER["defaultContent"])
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
