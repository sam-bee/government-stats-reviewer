"""Download one public official URL into an exclusive raw cache. Run from that cache."""
import contextlib
import datetime as dt
import hashlib
import http.client
import ipaddress
import json
import os
import re
import signal
import socket
import ssl
import stat
import sys
import tempfile
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit

DOMAINS = ("gov.uk", "gov.scot", "gov.wales", "parliament.uk", "nhs.uk", "statistics.gov.scot")
MAX_BYTES = 180 * 1024 * 1024
MAX_REDIRECTS = 6
FILE = re.compile(r"\.(?:pdf|csv|tsv|xlsx?|xlsm|ods|odt|docx?|zip|gz|json|xml|parquet|pptx?)$", re.I)
HTML = re.compile(br"<(?:!doctype\s+html|html|head|body)(?:\s|>)", re.I)
SECRET = re.compile(r"(?:^|[&;])(?:[\w-]*token|api[_-]?key|sig(?:nature)?|password|credential|x-amz-\w+)=", re.I)


def checked(url):
    if not url or len(url) > 4096 or not url.isascii() or re.search(r"[\x00-\x20\x7f\\]", url):
        raise ValueError("expected a percent-encoded HTTPS URL")
    u = urlsplit(url)
    if u.scheme != "https" or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?::443)?", u.netloc, re.I):
        raise ValueError("expected an HTTPS hostname without credentials or custom port")
    if not any(u.hostname == domain or u.hostname.endswith("." + domain) for domain in DOMAINS):
        raise ValueError("not an approved official hostname")
    if SECRET.search(unquote(u.query)):
        raise ValueError("credential-bearing links are not accepted")
    return u._replace(fragment="")


def public_socket(address, timeout, source_address=None):
    host, port = address
    answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for _, _, _, _, addr in answers:
        ip = ipaddress.ip_address(addr[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_private:
            raise ValueError("non-public destination")
    # Dial a validated numeric address. HTTPSConnection retains the original name for TLS.
    last = OSError("no address")
    for _, _, _, _, addr in answers:
        try:
            return socket.create_connection((addr[0], port), timeout, source_address)
        except OSError as exc:
            last = exc
    raise last


@contextlib.contextmanager
def request(u):
    conn = http.client.HTTPSConnection(u.hostname, timeout=18, context=ssl.create_default_context())
    conn._create_connection = public_socket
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


def preserve(response, info, folder):
    headers = response.headers
    if headers.get("Content-Encoding", "identity").lower() != "identity":
        raise ValueError("unexpected content encoding")
    expected = int(headers["Content-Length"]) if "Content-Length" in headers else None
    if expected is not None and not 0 < expected <= MAX_BYTES:
        raise ValueError("empty or excessive content length")
    name = name_for(headers.get_filename() or urlsplit(info["final_url"]).path)
    info["name"] = name
    fd, tmp = tempfile.mkstemp(dir="objects")
    try:
        digest, size, prefix = hashlib.sha256(), 0, b""
        with os.fdopen(fd, "wb") as f:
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
        target = next((obj for obj in os.listdir(folder) if obj.startswith(sha + "-")), sha + "-" + name)
        duplicate = False
        try:
            os.link(tmp, target, dst_dir_fd=folder, follow_symlinks=False)
        except FileExistsError:
            # Only reuse an intact regular file. Never follow symlinks or write over an object.
            with os.fdopen(os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder), "rb") as old:
                st = os.fstat(old.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_size != size or hashlib.file_digest(old, "sha256").hexdigest() != sha:
                    raise ValueError("invalid existing object")
            duplicate = True
        info.update(path="objects/" + target, sha256=sha, size=size, duplicate=duplicate, html=html)
    finally:
        os.unlink(tmp)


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
            os.makedirs("objects", exist_ok=True)
            folder = os.open("objects", os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                preserve(response, info, folder)
            finally:
                os.close(folder)
            return


def run(url):
    info = {"ok": False}
    try:
        log = os.open("fetches.jsonl", os.O_APPEND | os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        with os.fdopen(log, "ab", buffering=0) as output:
            st = os.fstat(log)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise ValueError("unsafe fetch log")
            try:
                download(url, info)
                info["ok"] = True
            except Exception as exc:
                info["error"] = (str(exc) if type(exc) is ValueError else type(exc).__name__)[:250]
            info["utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
            output.write((json.dumps(info) + "\n").encode())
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
