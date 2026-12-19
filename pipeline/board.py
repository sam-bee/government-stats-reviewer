"""Small, serialised work register. Only the trusted extension can append to it."""
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workspace_layout import BOARD, DEFAULT_CONTENT, SLOTS, SWARM
sys.path.pop(0)


def apply(tasks, event):
    """Replay one request. Invalid transitions leave the register alone."""
    actor, op = event["actor"], event["op"]
    key, note = event.get("key", ""), event.get("text", "")
    if actor not in SLOTS or op not in ("offer", "claim", "note", "release", "done", "blocked"):
        raise ValueError("Unknown researcher or board operation")
    if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,47}", key):
        raise ValueError("Use a short lowercase key with letters, digits and hyphens")
    if not isinstance(note, str) or len(note) > 360 or any(ord(c) < 32 for c in note):
        raise ValueError("Use a single line of at most 360 characters")
    item = tasks.get(key)
    if not note.strip() and not (op == "claim" and item):
        raise ValueError("Provide a one-line description, question or result in text")
    if op == "offer" and item:
        raise ValueError("Key taken. Claim an open offer or choose another check")
    if op == "claim":
        if item and item["state"] != "open":
            raise ValueError("Already taken. Read the board and select another check")
        if any(t["owner"] == actor and t["state"] == "active" for t in tasks.values()):
            raise ValueError("Close or release your active check first")
    if op in ("offer", "claim"):
        item = tasks.setdefault(key, {"topic": note, "owner": "", "state": "open", "notes": []})
        if op == "claim":
            item.update(owner=actor, state="active")
        return
    if not item:
        raise ValueError("Unknown key. Use claim or offer to create it")
    if op != "note":
        if item["state"] != "active" or item["owner"] != actor:
            raise ValueError("Only the current owner may close or release a claim")
        item.update(owner="" if op == "release" else actor, state="open" if op == "release" else op)
    item["notes"].append(f"{actor} {note}")


def replay(stream):
    tasks = {}
    for line in stream:
        apply(tasks, json.loads(line))
    return tasks


def transact(content, actor, command):
    if actor not in SLOTS or not isinstance(command, dict):
        raise ValueError("Unknown researcher or request")
    path = content / BOARD
    if path.resolve() != path or not path.is_file():
        raise ValueError("Missing board or unexpected link")
    op, key = command["op"], command.get("key", "")
    with path.open("a+", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        tasks = replay(stream)
        if op == "list":
            if key and key not in tasks:
                raise ValueError("Unknown key")
            return "\n".join(
                f"{k} [{v['state']} {v['owner'] or '-'}] {v['topic']} " +
                " | ".join(v["notes"] if key else v["notes"][-1:])
                for k, v in tasks.items() if not key or k == key
            ) or "Empty board. Choose a topic and claim it."
        event = dict(utc=datetime.now(timezone.utc).isoformat(), actor=actor, op=op,
                     key=key, text=command.get("text", ""))
        apply(tasks, event)
        if op in ("done", "blocked"):
            report = content / SWARM / actor / "outcomes" / (key + ".md")
            if report.resolve() != report or not report.is_file() or not report.stat().st_size:
                raise ValueError(f"First save /work/outcomes/{key}.md with evidence or a gap")
        stream.write(json.dumps(event, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
        return f"{actor} recorded {op} for {key} ({tasks[key]['state']})."


if __name__ == "__main__":
    try:
        print(transact(Path(os.environ.get("AUDIT_CONTENT_DIR") or DEFAULT_CONTENT),
                       sys.argv[1], json.loads(sys.argv[2])))
    except (KeyError, ValueError) as exc:
        sys.exit(str(exc))
