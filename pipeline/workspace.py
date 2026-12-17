"""Broker for OMP's project extension. Only the trusted extension supplies a role."""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
ROSTER = json.loads((ROOT / "pipeline/roster.json").read_text())
CONTENT = Path(os.environ.get("AUDIT_CONTENT_DIR") or ROOT.parent / ROSTER["defaultContent"])
CONTENT = CONTENT.parent.resolve() / CONTENT.name
BRIEF = "00-research-brief"
SOURCES = "01-raw-official-documents"
REVIEW = ROSTER["reviewer"]["folder"]
REVIEW_OUTPUT = f"{REVIEW}/output"
SUMMARY = ROSTER["main"]["folder"]
TEAMS = {name: team["folder"] for name, team in ROSTER["teams"].items()}
RETRIEVER = "document-retriever"
ROLE_WORK = {"main": SUMMARY, RETRIEVER: ROSTER[RETRIEVER]["folder"], "reviewer": f"{REVIEW}/work"}
SKILL_ROLES = set(ROLE_WORK)
for name, team in ROSTER["teams"].items():
    for suffix in ("researcher", "research-assistant"):
        role = f"{name}-{suffix}"
        ROLE_WORK[role] = team["folder"]
        if team["skills"]:
            SKILL_ROLES.add(role)


def directory(relative):
    path = CONTENT / relative
    if path.resolve() != path or not path.is_dir():
        raise ValueError(f"Missing or linked workspace: {relative}")
    return str(path)


def prepare():
    """Create the standard project layout without replacing existing work."""
    if CONTENT.name != ROSTER["defaultContent"] or CONTENT.is_symlink():
        raise ValueError("Use a real directory named research-content. Never rename or link it.")
    if any(path.name not in TEAMS.values() for path in CONTENT.glob("??-*-research")):
        raise ValueError("Different team folders found. Archive the contents of research-content first.")
    folders = [BRIEF, SOURCES, REVIEW_OUTPUT, *dict.fromkeys(ROLE_WORK.values())]
    for team in TEAMS.values():
        folders.extend(f"{team}/{child}" for child in ("plan", "tools", "misc-notes", "research-outcomes"))
    for item in folders:
        path = CONTENT / item
        if path.resolve() != path:
            raise ValueError(f"Linked directory refused: {item}")
    for item in folders:
        path = CONTENT / item
        path.mkdir(parents=True, exist_ok=True)


def sandbox(role, command):
    # Use a fresh PID, IPC, network, mount and user namespace for every call.
    # No home, host proc, credentials, parent directory or container socket.
    args = [
        "/usr/bin/bwrap", "--die-with-parent", "--unshare-all", "--new-session",
        "--clearenv", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
        "--ro-bind", str(ROOT / ".venv"), "/venv",
        "--ro-bind", str(ROOT / "RULES.md"), "/RULES.md",
        "--ro-bind", directory(SOURCES), "/sources",
        "--bind" if role == "main" else "--ro-bind", directory(BRIEF), "/brief",
        "--bind", directory(ROLE_WORK[role]), "/work",
    ]
    if role in SKILL_ROLES:
        args += ["--tmpfs", "/skills"]
        for skill in sorted((ROOT / ".omp/skills").iterdir()):
            if skill.name == "playwright-cli" and role != RETRIEVER:
                continue
            if skill.is_dir() and not skill.is_symlink():
                args += ["--ro-bind", str(skill), "/skills/" + skill.name]
        args += ["--remount-ro", "/skills"]
    if role in ("main", "reviewer"):
        for name, folder in TEAMS.items():
            args += ["--ro-bind", directory(folder), "/" + name]
    if role == "reviewer":
        args += ["--bind", directory(REVIEW_OUTPUT), "/output"]
    if role == "main":
        args += ["--ro-bind", directory(REVIEW), "/review"]
    for key, value in {
        "PATH": "/venv/bin:/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8",
        "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "PYTHONDONTWRITEBYTECODE": "1",
    }.items():
        args += ["--setenv", key, value]
    return args + [
        "--chdir", "/work", "--", "/usr/bin/prlimit", "--as=3221225472", "--cpu=110",
        "--fsize=536870912", "--core=0", "--", "/bin/bash", "--noprofile", "--norc", "-c", command,
    ]


def main():
    os.umask(0o077)
    if sys.argv[1:] == ["prepare"]:
        prepare()
        print(CONTENT)
        return
    role, action, value = sys.argv[1:]
    if role not in ROLE_WORK:
        raise ValueError("Unknown role")
    if action == "shell":
        args = sandbox(role, value)
    elif role == RETRIEVER and action == "fetch":
        os.chdir(directory(SOURCES))
        args = ["/usr/bin/python3", "-I", str(ROOT / "pipeline/audit_fetch.py"), value]
    elif role == RETRIEVER and action == "playwright":
        args = ["/usr/bin/python3", "-I", str(ROOT / "pipeline/audit_playwright.py"), value]
    else:
        raise ValueError("Action unavailable to this role")
    os.execve(args[0], args, {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})


if __name__ == "__main__":
    main()
