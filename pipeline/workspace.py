"""Broker for OMP's project extension. Only the trusted extension supplies a role."""
import os
from pathlib import Path
import sys

# Python -I omits the script directory. Import from the trusted pipeline only.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from workspace_layout import (
    BOARDS, BRIEF, CATALOGUE, DEFAULT_CONTENT, RETRIEVER, REVIEW, REVIEW_OUTPUT,
    REVIEW_WORK, ROOT, ROSTER, SOURCES, SUMMARY, TEAM_DIRS, TEAM_FOR, TEAMS, WORKSPACES,
)
sys.path.pop(0)

CONTENT = Path(os.environ.get("AUDIT_CONTENT_DIR") or DEFAULT_CONTENT)
CONTENT = CONTENT.parent.resolve() / CONTENT.name
ROLE_WORK = {"main": SUMMARY, RETRIEVER: CATALOGUE, "reviewer": REVIEW_WORK, **WORKSPACES}


def directory(relative):
    path = CONTENT / relative
    if path.resolve() != path or not path.is_dir():
        raise ValueError(f"Missing or linked workspace: {relative}")
    return str(path)


def prepare():
    """Create the standard project layout without replacing existing work."""
    if CONTENT.name != ROSTER["defaultContent"] or CONTENT.is_symlink():
        raise ValueError("Use a real directory named research-content. Never rename or link it.")
    if any(path.name not in {team["folder"] for team in TEAMS.values()} for path in CONTENT.glob("??-*-research")):
        raise ValueError("Different team folders found. Archive the contents of research-content first.")
    folders = [BRIEF, SOURCES, REVIEW_OUTPUT, *ROLE_WORK.values()]
    for work in WORKSPACES.values():
        folders.extend(f"{work}/{child}" for child in TEAM_DIRS)
    for item in folders:
        path = CONTENT / item
        if path.resolve() != path:
            raise ValueError(f"Linked directory refused: {item}")
    for item in folders:
        path = CONTENT / item
        path.mkdir(parents=True, exist_ok=True)
    for relative in BOARDS:
        board = CONTENT / relative
        if board.resolve() != board:
            raise ValueError("Unexpected board link")
        if not board.exists():
            board.touch(exist_ok=False)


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
    if role in TEAM_FOR:
        args += ["--ro-bind", directory(TEAMS[TEAM_FOR[role]]["folder"]), "/team"]
    elif role in ("main", "reviewer"):
        for name, team in TEAMS.items():
            args += ["--ro-bind", directory(team["folder"]), "/" + name]
    args += ["--tmpfs", "/skills"]
    for skill in sorted((ROOT / ".omp/skills").iterdir()):
        if skill.name == "playwright-cli" and not (role == RETRIEVER or role in TEAM_FOR):
            continue
        if skill.is_dir() and not skill.is_symlink():
            args += ["--ro-bind", str(skill), "/skills/" + skill.name]
    args += ["--remount-ro", "/skills"]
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
    elif (role == RETRIEVER or role in TEAM_FOR) and action == "playwright":
        args = ["/usr/bin/python3", "-I", str(ROOT / "pipeline/audit_playwright.py"), value]
    else:
        raise ValueError("Action unavailable to this role")
    os.execve(args[0], args, {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})


if __name__ == "__main__":
    main()
