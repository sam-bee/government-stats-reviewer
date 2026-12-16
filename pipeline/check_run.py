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
TEAMS = {"openai": "02-openai-research", "gemini": "03-gemini-research"}


def artefacts():
    yield "00-research-brief/README.md"
    yield "01-raw-official-documents/catalogue/index.md"
    yield "01-raw-official-documents/fetches.jsonl"
    for folder in TEAMS.values():
        for name in ("plan/coverage.md", "research-outcomes/draft.md", "research-outcomes/final.md"):
            yield f"{folder}/{name}"
    yield "04-deepseek-review/review.md"
    yield "05-lead-summary/stages.md"
    yield "05-lead-summary/summary.md"


def check(content, trace):
    starts = Counter()
    beginning = None
    with trace.open() as f:
        for line in f:
            event = json.loads(line)
            if event["event"] == "start":
                starts[event["role"]] += 1
                if event["role"] == "main" and beginning is None:
                    beginning = datetime.fromisoformat(event["utc"]).timestamp()
            elif event["event"] in ("blocked", "denied", "provider-blocked"):
                yield f"Inspect {event['event']} event for {event['role']}"
    if beginning is None:
        yield "No Lead session in event log"
        return
    for role, minimum in (("document-retriever", 1), ("openai-researcher", 2),
                          ("gemini-researcher", 2), ("reviewer", 1)):
        if starts[role] < minimum:
            yield f"Missing stage for {role} ({starts[role]}/{minimum} starts)"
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
                if b"incomplete" in handle.read(256).lower():
                    yield "Lead summary marked incomplete"
    for folder in TEAMS.values():
        outcomes = content / folder / "research-outcomes"
        if outcomes.resolve() == outcomes and outcomes.is_dir():
            misplaced = sum(1 for item in outcomes.iterdir()
                            if item.suffix != ".md" or item.is_symlink() or not item.is_file())
            if misplaced:
                yield f"{folder}/research-outcomes has {misplaced} entries other than Markdown write-ups"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--content", type=Path, default=Path(os.environ.get(
        "AUDIT_CONTENT_DIR", ROOT.parent / "research-content")))
    parser.add_argument("--events", type=Path, help="Default to the latest local launch trace")
    args = parser.parse_args()
    log = args.events or max((ROOT / ".runtime").glob("*.jsonl"), default=None)
    if not log:
        parser.error("No launch trace. Pass --events PATH")
    print(f"Checking {args.content} against {log.name}")
    try:
        issues = list(check(args.content, log))
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(f"Cannot validate this run ({type(exc).__name__})")
    for issue in issues:
        print("-", issue)
    if issues:
        return 1
    print("Required stages and files found. Inspect the evidence and conclusions separately.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
