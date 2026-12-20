"""Save a public HTTPS response and its provenance. Run from the raw cache."""
import contextlib
import datetime as dt
import hashlib
import http.client
import json
from pathlib import Path
import re
import signal
import ssl
import sys
import tempfile
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit

MAX_BYTES = 180 * 1024 * 1024
MAX_REDIRECTS = 6
FILE = re.compile(r"\.(?:pdf|csv|tsv|xlsx?|xlsm|ods|odt|docx?|zip|gz|json|xml|parquet|pptx?)$", re.I)
HTML = re.compile(br"<(?:!doctype\s+html|html|head|body)(?:\s|>)", re.I)
SECRET = re.compile(r"(?:^|[&;])(?:[\w-]*token|api[_-]?key|sig(?:nature)?|password|credential|x-amz-\w+)=", re.I)


def checked(url):
    if not url or not url.isascii() or re.search(r"[\x00-\x20\x7f\\]", url):
        raise ValueError("expected a percent-encoded HTTPS URL")
    u = urlsplit(url)
    if u.scheme != "https" or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?::443)?", u.netloc, re.I):
        raise ValueError("expected an HTTPS hostname without credentials or custom port")
    if SECRET.search(unquote(u.query)):
        raise ValueError("credential-bearing links are not accepted")
    return u._replace(fragment="")


@contextlib.contextmanager
def request(u, *, timeout=18):
    conn = http.client.HTTPSConnection(u.hostname, timeout=timeout, context=ssl.create_default_context())
    try:
        conn.request("GET", urlunsplit(("", "", u.path or "/", u.query, "")),
                     headers={"User-Agent": "PublicDataAudit/1.0", "Accept-Encoding": "identity"})
        with conn.getresponse() as response:
            yield response
    finally:
        conn.close()


def name_for(value):
    value = unquote(value).split("/")[-1]
    return re.sub(r"[^A-Za-z0-9._-]", "_", value).strip("._-")[-100:] or "download"


def preserve(response, info):
    headers = response.headers
    if headers.get("Content-Encoding", "identity").lower() != "identity":
        raise ValueError("unexpected content encoding")
    expected = int(headers["Content-Length"]) if "Content-Length" in headers else None
    if expected is not None and not 0 < expected <= MAX_BYTES:
        raise ValueError("empty or excessive content length")
    name = name_for(headers.get_filename() or urlsplit(info["final_url"]).path)
    info["name"] = name
    objects_dir = Path("objects")
    objects_dir.mkdir(exist_ok=True)
    tmp = None
    try:
        digest, size, prefix = hashlib.sha256(), 0, b""
        with tempfile.NamedTemporaryFile(dir=objects_dir, delete=False) as f:
            tmp = Path(f.name)
            while chunk := response.read(128 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError("exceeded byte limit")
                if len(prefix) < 4096:
                    prefix += chunk[:4096 - len(prefix)]
                digest.update(chunk)
                f.write(chunk)
        if not size or expected is not None and expected != size:
            raise ValueError("empty or incomplete response")
        html = headers.get_content_type() in ("text/html", "application/xhtml+xml") or bool(HTML.search(prefix))
        if html and any(FILE.search(s) for s in [name, *(unquote(urlsplit(info[k]).path) for k in ("url", "final_url"))]):
            raise ValueError("received HTML instead of the requested document")
        sha = digest.hexdigest()
        existing = next((p.name for p in objects_dir.iterdir() if p.name.startswith(sha + "-") and p.is_file()), None)
        if existing:
            target, duplicate = existing, True
        else:
            target, duplicate = sha + "-" + name, False
            tmp.replace(objects_dir / target)
            tmp = None
        info.update(path="objects/" + target, sha256=sha, size=size, duplicate=duplicate, html=html)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def download(url, info):
    u = checked(url)
    info["url"] = u.geturl()
    for step in range(MAX_REDIRECTS + 1):
        info.update(final_url=u.geturl(), status=None, content_type=None)
        with request(u) as response:
            info.update(status=response.status, content_type=response.headers.get("Content-Type", "")[:150])
            if response.status in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                if not location or step == MAX_REDIRECTS:
                    raise ValueError("missing redirect location or too many redirects")
                u = checked(urljoin(u.geturl(), location))
                continue
            if response.status != 200:
                raise ValueError("HTTP status " + str(response.status))
            preserve(response, info)
            return


def run(url):
    info = {"ok": False}
    try:
        download(url, info)
        info["ok"] = True
    except Exception as exc:
        info["error"] = (str(exc) if type(exc) is ValueError else type(exc).__name__)[:250]
    info["utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    try:
        with Path("fetches.jsonl").open("a", encoding="utf-8") as output:
            output.write(json.dumps(info) + "\n")
    except Exception as exc:
        info.update(ok=False, error="cannot record retrieval: " + type(exc).__name__)
    return info


def deadline(signum, frame):
    raise ValueError("total download timeout")


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(90)
    result = run(sys.argv[1] if len(sys.argv) == 2 else "")
    print(json.dumps(result, separators=(",", ":")))
    sys.exit(0 if result["ok"] else 1)
