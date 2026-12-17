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
TEAMS = {name: team["folder"] for name, team in ROSTER["teams"].items()}
PLAN = "plan"
OUTCOMES = "research-outcomes"
TEAM_DIRS = (PLAN, "tools", "misc-notes", OUTCOMES)
REVIEW = ROSTER["reviewer"]["folder"]
REVIEW_WORK = f"{REVIEW}/work"
REVIEW_OUTPUT = f"{REVIEW}/output"
SUMMARY = ROSTER["main"]["folder"]
