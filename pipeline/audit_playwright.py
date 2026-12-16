"""Broker bounded, anonymous official GETs for a network-isolated Playwright snapshot."""
import base64
import http.client
import json
from pathlib import Path
import signal
import subprocess
import sys
from urllib.parse import urljoin, urlsplit

# The launcher uses python -I. Load only the trusted sibling fetcher.
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit_fetch as fetch

CHROME = Path("/opt/google/chrome")
CLI = Path("/usr/local/bin/playwright-cli")
MAX_ASSET = 4 * 1024 * 1024
PAGE_TYPES = {"text/html", "application/xhtml+xml"}
ASSET_TYPES = PAGE_TYPES | {
    "text/css", "text/javascript", "application/javascript", "application/json", "text/plain",
}


def deadline(signum, frame):
    raise RuntimeError("Playwright inspection timed out")


class PublicPage:
    """Only the broker has network access. No browser headers, cookies or POST bodies cross over."""

    def __init__(self):
        self.remaining = 24 * 1024 * 1024
        self.requests = 64

    def get(self, url, *, page=False):
        target = fetch.checked(url)
        for step in range(fetch.MAX_REDIRECTS + 1):
            if self.requests <= 0 or self.remaining <= 0:
                raise ValueError("page request budget reached")
            self.requests -= 1
            with fetch.request(target) as response:
                headers = response.headers
                if response.status in (301, 302, 303, 307, 308):
                    if not headers.get("Location") or step == fetch.MAX_REDIRECTS:
                        raise ValueError("invalid or excessive redirects")
                    target = fetch.checked(urljoin(target.geturl(), headers["Location"]))
                    continue
                if response.status != 200:
                    raise ValueError(f"HTTP status {response.status}")
                if (headers.get_content_type() not in (PAGE_TYPES if page else ASSET_TYPES)
                        or headers.get_content_disposition() == "attachment"
                        or headers.get("Content-Encoding", "identity").lower() != "identity"):
                    raise ValueError("unsupported page resource. Use fetch_official for files")
                limit = min(self.remaining, MAX_ASSET)
                body = response.read(limit + 1)
                self.remaining -= len(body)
                if len(body) > limit:
                    raise ValueError("page resource too large")
                allowed = {k: headers[k] for k in ("Content-Type", "Access-Control-Allow-Origin",
                           "Content-Security-Policy") if k in headers}
                return {"url": target.geturl(), "headers": allowed,
                        "body": base64.b64encode(body).decode("ascii")}


def browser_command():
    # No shared /work, /sources, browser profile, host home or external network.
    return [
        "/usr/bin/bwrap", "--die-with-parent", "--unshare-all", "--new-session", "--clearenv",
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64", "--ro-bind", str(CHROME), "/chrome",
        "--ro-bind", str(HERE / "snapshot.cjs"), "/snapshot.cjs",
        "--proc", "/proc", "--dev", "/dev", "--size", "268435456", "--tmpfs", "/tmp",
        "--setenv", "HOME", "/tmp", "--setenv", "LANG", "C.UTF-8", "--setenv", "PATH", "/usr/bin:/bin",
        "--chdir", "/tmp", "--", "/usr/bin/prlimit", "--cpu=45", "--core=0", "--",
        "/usr/bin/node", "/snapshot.cjs",
    ]


def snapshot(url, steps=()):
    fetch.checked(url)
    if not isinstance(steps, (list, tuple)) or len(steps) > 4:
        raise ValueError("expected up to four controls")
    for step in steps:
        if (not isinstance(step, dict) or not step.get("name") or step.keys() - {"name", "option"}
                or not all(isinstance(v, str) and 0 < len(v) <= 200 for v in step.values())):
            raise ValueError("expected a control name and optional option label")
    if not CLI.is_file() or not (CHROME / "chrome").is_file():
        raise ValueError("Playwright CLI or Chrome unavailable")
    broker = PublicPage()
    page = broker.get(url, page=True)
    fragment = urlsplit(url).fragment
    if fragment:
        page["url"] += "#" + fragment
    # A single request and reply at a time. All URLs from the renderer are untrusted.
    with subprocess.Popen(browser_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env={}) as worker:
        try:
            reply = {"page": page, "steps": steps}
            for _ in range(81):
                worker.stdin.write(json.dumps(reply).encode() + b"\n")
                worker.stdin.flush()
                line = worker.stdout.readline(65537)
                if not line or len(line) > 65536:
                    raise ValueError("Playwright unavailable or snapshot too large")
                message = json.loads(line)
                if "snapshot" in message:
                    base = fetch.checked(message["base"]).geturl()
                    return {"url": page["url"], "base": base, "snapshot": message["snapshot"],
                            "skipped": message["skipped"]}
                if "error" in message:
                    raise ValueError(message["error"])
                try:
                    reply = broker.get(message["get"])
                except (ValueError, OSError, http.client.HTTPException):
                    reply = None
            raise ValueError("too many page resources")
        finally:
            worker.kill()


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(75)
    try:
        args = json.loads(sys.argv[1])
        result = snapshot(args["url"], args.get("steps", []))
    except Exception as exc:
        reason = str(exc)[:200] if type(exc) in (ValueError, RuntimeError) else type(exc).__name__
        print("Playwright inspection failed. " + reason)
        sys.exit(1)
    print(json.dumps(result, ensure_ascii=False))
