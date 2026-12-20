"""Validate workspace safety and any existing source receipts before starting OMP."""
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workspace_layout import DEFAULT_CONTENT, SOURCES, TEAMS, model
sys.path.pop(0)


def validate(root):
    root = Path(root)
    if root.exists() or root.is_symlink():
        if root.resolve() != root or not root.is_dir():
            raise ValueError("Live workspace must be a real directory, not a link or file")
    else:
        if root.parent.resolve() != root.parent or not root.parent.is_dir():
            raise ValueError("Missing workspace parent or unexpected link")
        return

    if any(x.is_symlink() for x in root.rglob("*")):
        raise ValueError("Unexpected symlink in workspace")

    team_folders = {team["folder"] for team in TEAMS.values()}
    if any(path.name not in team_folders for path in root.glob("??-*-research")):
        raise ValueError("Different team folders found. Archive the preceding run before starting a new investigation.")

    sources = root / SOURCES
    if sources.exists() and not sources.is_dir():
        raise ValueError(f"Unexpected sources path at {sources}")

    receipts_path = sources / "fetches.jsonl"
    objects_dir = sources / "objects"
    seen = {}
    if receipts_path.exists():
        if receipts_path.resolve() != receipts_path or not receipts_path.is_file():
            raise ValueError(f"Unexpected fetch receipts path at {receipts_path}")
        if receipts_path.stat().st_size:
            for line in receipts_path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if not isinstance(row, dict) or type(row.get("ok")) is not bool:
                    raise ValueError("Invalid receipt row")
                if not row["ok"]:
                    continue
                sha = row.get("sha256")
                rel_path = row.get("path")
                size = row.get("size")
                if (not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha)
                        or not isinstance(rel_path, str) or type(size) is not int or size < 0):
                    raise ValueError("Missing digest, path, or size in receipt")
                path = sources / rel_path
                if (Path(rel_path).is_absolute() or path.resolve() != path
                        or path.parent != objects_dir or rel_path != f"objects/{path.name}"):
                    raise ValueError("Invalid receipt object path")
                if rel_path in seen:
                    if row.get("duplicate") is not True or seen[rel_path] != (sha, size):
                        raise ValueError("Duplicate path in receipts")
                    continue
                if row.get("duplicate") is True:
                    raise ValueError("Duplicate receipt without prior entry")
                if not path.is_file() or path.stat().st_size != size:
                    raise ValueError("Input pack has a missing or changed object")
                seen[rel_path] = (sha, size)

    if objects_dir.exists():
        if objects_dir.resolve() != objects_dir or not objects_dir.is_dir():
            raise ValueError("Unexpected objects directory")
        actual = {str(p.relative_to(sources)) for p in objects_dir.iterdir()}
        if actual != set(seen):
            raise ValueError("Unreceipted object")
    elif seen:
        raise ValueError("Missing objects directory")


if __name__ == "__main__":
    validate(DEFAULT_CONTENT)
    print(model("main"))
