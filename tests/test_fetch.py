"""Offline tests for audit_fetch. See README.md for the test command."""
import contextlib
from email.message import Message
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit_fetch as fetch

URL = "https://www.gov.uk/example"
BINARY = b"PK\x03\x04\xff\xef\xbe"


def response(payload=BINARY, status=200, content_type="application/octet-stream", **headers):
    result = io.BytesIO(payload)
    result.status = status
    result.headers = Message()
    result.headers["Content-Type"] = content_type
    for key, value in headers.items():
        result.headers[key.replace("_", "-")] = str(value)
    return result


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(contextlib.chdir(tmp.name))
        self.network = self.enterContext(patch.object(fetch, "request"))

    def rows(self):
        return [json.loads(row) for row in Path("fetches.jsonl").read_text().splitlines()]

    def test_rejects_unsafe_urls_before_io(self):
        for url in ("http://www.gov.uk/x", URL + "\r\nX", "https://www.gov.uk@external.uk/",
                    "https://name:private@www.gov.uk/", "https://www.gov.uk:444/data",
                    "https://evilgov.uk", "https://gov.uk.external.com", "https://localhost/",
                    "https://[::1]/", "https://127.0.0.1/", URL + "?token=private"):
            with self.subTest(url=url):
                self.assertFalse(fetch.run(url)["ok"])
        self.network.assert_not_called()
        self.assertNotIn("private", str(self.rows()))

    def test_official_hosts(self):
        for host in ("www.ons.gov.uk", "explore-education-statistics.service.gov.uk", "www.gov.scot",
                     "stats.gov.wales", "statistics.gov.scot", "www.parliament.uk", "www.nhs.uk",
                     "legislation.gov.uk", "webarchive.nationalarchives.gov.uk"):
            self.assertEqual(fetch.checked("https://" + host).hostname, host)

    def test_address_validation_and_connect_by_checked_ip(self):
        def answer(ip):
            return (0, 0, 0, "", (ip, 443))
        with patch.object(fetch.socket, "getaddrinfo") as resolve, patch.object(fetch.socket, "create_connection") as dial:
            for ip in ("127.0.0.1", "::1", "10.0.0.1", "169.254.169.254", "224.1.1.1", "198.51.100.1", "100.64.0.1", "fc00::1"):
                resolve.return_value = [answer("1.1.1.1"), answer(ip)]
                with self.assertRaises(ValueError):
                    fetch.public_socket(("www.gov.uk", 443), 2)
            dial.assert_not_called()
            resolve.return_value = [answer("1.1.1.1")]
            fetch.public_socket(("www.gov.uk", 443), 2)
            dial.assert_called_once_with(("1.1.1.1", 443), 2, None)

    def test_redirect_is_validated_each_time(self):
        self.network.side_effect = [response(status=302, Location="/next"),
                                    response(status=301, Location="//disallowed.invalid/path")]
        item = fetch.run(URL)
        self.assertFalse(item["ok"])
        self.assertEqual(item["final_url"], "https://www.gov.uk/next")
        self.assertEqual(self.network.call_count, 2)
        self.assertEqual(self.rows(), [item])

    def test_bytes_metadata_dedup_and_versioning(self):
        self.network.side_effect = [response(status=302, Location="/result.xlsx"),
                                    response(Content_Disposition='attachment; filename="../../result.xlsx"'),
                                    response(), response(b"new bytes")]
        a, b, c = fetch.run(URL), fetch.run(URL + "2"), fetch.run(URL)
        self.assertTrue(a["ok"])
        self.assertEqual(a["sha256"], hashlib.sha256(BINARY).hexdigest())
        self.assertEqual(a["size"], len(BINARY))
        self.assertEqual(a["name"], "result.xlsx")
        self.assertEqual(a["url"], URL)
        self.assertEqual(a["final_url"], "https://www.gov.uk/result.xlsx")
        self.assertEqual(a["path"], b["path"])
        self.assertTrue(b["duplicate"])
        self.assertNotEqual(a["path"], c["path"])
        self.assertEqual(Path(a["path"]).read_bytes(), BINARY)
        self.assertEqual(self.rows(), [a, b, c])

    def test_failure_cleanup(self):
        self.network.side_effect = [response(b"<!doctype HTML>", content_type="application/pdf"),
                                    response(status=404), response(status=206), response(b""),
                                    response(Content_Length=10), response(Content_Length=800),
                                    response(b"x"*101), TimeoutError(), response(Content_Encoding="gzip")]
        with patch.object(fetch, "MAX_BYTES", 100):
            for _ in range(9):
                self.assertFalse(fetch.run(URL + ".pdf")["ok"])
        self.assertEqual(len(self.rows()), 9)
        self.assertEqual(list(Path("objects").iterdir()), [])

    def test_html_landing_page_and_redirect_limit(self):
        self.network.side_effect = [response(b"<html>", content_type="text/html")] + [
            response(status=302, Location="/loop") for _ in range(fetch.MAX_REDIRECTS + 1)]
        self.assertTrue(fetch.run(URL)["html"])
        self.assertFalse(fetch.run(URL)["ok"])

    def test_rejects_symlink_targets(self):
        victim = Path("victim")
        victim.write_bytes(BINARY)
        log = Path("fetches.jsonl")
        log.symlink_to(victim)
        self.assertFalse(fetch.run(URL)["ok"])
        self.network.assert_not_called()
        log.unlink()
        self.network.side_effect = [response(), response()]
        obj = Path("objects")
        obj.symlink_to(Path("."))
        self.assertFalse(fetch.run(URL)["ok"])
        obj.unlink()
        obj.mkdir()
        (obj / (hashlib.sha256(BINARY).hexdigest() + "-example")).symlink_to(victim.resolve())
        self.assertFalse(fetch.run(URL)["ok"])
        self.assertEqual(victim.read_bytes(), BINARY)


if __name__ == "__main__":
    unittest.main()
