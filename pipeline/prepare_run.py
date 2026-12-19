"""Reject stale work or incomplete input packs before starting OMP."""
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workspace_layout import BRIEF, CATALOGUE, DEFAULT_CONTENT, SOURCES, model
sys.path.pop(0)


def validate(root):
    if root.resolve() != root or not root.is_dir():
        raise ValueError("Missing live workspace or unexpected link")
    if any(p.name not in (BRIEF, SOURCES) for p in root.iterdir()):
        raise ValueError("Archive the preceding run before starting a new investigation")
    for path in (root/BRIEF/"README.md", root/CATALOGUE/"index.md", root/SOURCES/"fetches.jsonl"):
        if path.resolve() != path or not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing frozen input or unexpected link at {path}")
    receipts = [json.loads(line) for line in (root/SOURCES/"fetches.jsonl").read_text().splitlines()]
    if not receipts:
        raise ValueError("Empty input pack")
    seen = set()
    for row in receipts:
        if not re.fullmatch("[0-9a-f]{64}", row.get("sha256", "")) or row["path"] in seen:
            raise ValueError("Missing digest or duplicate path")
        seen.add(row["path"])
        path = root / SOURCES / row["path"]
        if (not row["ok"] or path.resolve() != path or path.parent != root/SOURCES/"objects"
                or not path.is_file() or path.stat().st_size != row["size"]):
            raise ValueError("Input pack has a missing or changed object")

    if any(x.is_symlink() for x in root.rglob("*")):
        raise ValueError("Unexpected symlink in inputs")
    if {str(p.relative_to(root/SOURCES)) for p in (root/SOURCES/"objects").iterdir()} != seen:
        raise ValueError("Unreceipted object")
    if {p.name for p in (root/BRIEF).iterdir()} != {"README.md"}:
        raise ValueError("Unexpected brief files")


if __name__ == "__main__":
    validate(DEFAULT_CONTENT)
    print(model(sys.argv[1], "main"))
