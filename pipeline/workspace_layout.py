"""Trusted roster and paths shared by the workspace broker and run checker."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROSTER = json.loads((ROOT / "pipeline/roster.json").read_text())
DEFAULT_CONTENT = ROOT.parent / ROSTER["defaultContent"]
BRIEF = "00-research-brief"
SOURCES = "01-raw-official-documents"
CATALOGUE = f"{SOURCES}/catalogue"
SWARM = ROSTER["swarm"]["folder"]
SLOTS = ROSTER["swarm"]["slots"]
BOARD = f"{SWARM}/board.jsonl"
TEAM_DIRS = ("tools", "notes", "outcomes")
REVIEW = ROSTER["reviewer"]["folder"]
REVIEW_WORK = f"{REVIEW}/work"
REVIEW_OUTPUT = f"{REVIEW}/output"
SUMMARY = ROSTER["main"]["folder"]


def model(arm, role):
    assignment = ROSTER["arms"][arm]
    key = assignment["slots"][SLOTS.index(role)] if role in SLOTS else assignment[role]
    return ROSTER["models"][key]
