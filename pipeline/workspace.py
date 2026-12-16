"""Broker for OMP's project extension. Only the trusted extension supplies a role."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
CONTENT = Path(os.environ.get("AUDIT_CONTENT_DIR", ROOT.parent / "research-content")).resolve()
BRIEF = "00-research-brief"
SOURCES = "01-raw-official-documents"
REVIEW = "04-deepseek-review"
SUMMARY = "05-lead-summary"
TEAMS = {"openai": "02-openai-research", "gemini": "03-gemini-research"}
RETRIEVER = "document-retriever"
ROLE_WORK = {"main": SUMMARY, RETRIEVER: SOURCES + "/catalogue", "reviewer": REVIEW}
for provider, folder in TEAMS.items():
    for suffix in ("researcher", "research-assistant"):
        ROLE_WORK[provider + "-" + suffix] = folder


def directory(relative):
    path = CONTENT / relative
    if path.resolve() != path or not path.is_dir():
        raise ValueError(f"Missing or linked workspace: {relative}")
    return str(path)


def prepare():
    """Create the standard project layout without replacing existing work."""
    for item in [BRIEF, SOURCES, *ROLE_WORK.values()]:
        path = CONTENT / item
        if path.resolve() != path:
            raise ValueError(f"Linked directory refused: {item}")
        path.mkdir(parents=True, exist_ok=True)
    for team in TEAMS.values():
        for folder in ("plan", "tools", "misc-notes", "research-outcomes"):
            (CONTENT / team / folder).mkdir(exist_ok=True)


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
    # Echo compares the same model and shared rules without access to the skill files.
    if role not in ("echo-researcher", "echo-research-assistant"):
        args += ["--ro-bind", str(ROOT / ".omp/skills"), "/skills"]
    if role in ("main", "reviewer"):
        for name, folder in TEAMS.items():
            args += ["--ro-bind", directory(folder), "/" + name]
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
        return
    role, action, value = sys.argv[1:]
    if role not in ROLE_WORK:
        raise ValueError("Unknown role")
    if action == "shell":
        args = sandbox(role, value)
    elif role == RETRIEVER and action == "fetch":
        os.chdir(directory(SOURCES))
        args = ["/usr/bin/python3", "-I", str(ROOT / "pipeline/audit_fetch.py"), value]
    else:
        raise ValueError("Action unavailable to this role")
    os.execve(args[0], args, {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})


if __name__ == "__main__":
    main()
