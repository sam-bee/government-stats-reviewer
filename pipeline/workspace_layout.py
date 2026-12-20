"""Trusted roster and paths shared by the workspace broker and run checker."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROSTER = json.loads((ROOT / "pipeline/roster.json").read_text())
DEFAULT_CONTENT = ROOT.parent / ROSTER["defaultContent"]
BRIEF = "00-research-brief"
SOURCES = "01-raw-official-documents"
RETRIEVER = "document-retriever"
CATALOGUE = ROSTER[RETRIEVER]["folder"]
TEAMS = ROSTER["teams"]
TEAM_FOR = {slot: name for name, team in TEAMS.items() for slot in team["slots"]}
SLOTS = list(TEAM_FOR)
BOARDS = {team["folder"] + "/board.jsonl": name for name, team in TEAMS.items()}
WORKSPACES = {slot: f"{TEAMS[name]['folder']}/{slot}" for slot, name in TEAM_FOR.items()}
TEAM_DIRS = ("tools", "notes", "outcomes")
REVIEW = ROSTER["reviewer"]["folder"]
REVIEW_WORK = f"{REVIEW}/work"
REVIEW_OUTPUT = f"{REVIEW}/output"
SUMMARY = ROSTER["main"]["folder"]


def model(role):
    return ROSTER["models"][ROSTER["roles"][role]["model"]]


def effort(role):
    return ROSTER["roles"][role]["effort"]
