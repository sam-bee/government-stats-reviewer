"""Exercise the real Playwright renderer with offline publisher fixtures."""
import contextlib
import hashlib
import io
import json
import tempfile
from email.message import Message
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urljoin

import audit_playwright as pw

URL = "https://www.gov.uk/release"


def response(body, kind="text/html", redirect=None):
    value = io.BytesIO(body)
    value.status = 302 if redirect else 200
    value.headers = Message()
    value.headers["Content-Type"] = kind
    if redirect:
        value.headers["Location"] = redirect
    return value


class PlaywrightTests(TestCase):
    def setUp(self):
        self.request = self.enterContext(patch.object(pw.fetch, "request"))

    def test_invalid_inputs_never_reach_network(self):
        for url in ("http://www.gov.uk/", "https://example.invalid/", URL + "?token=private"):
            with self.assertRaises(ValueError):
                pw.snapshot(url)
        for steps in ([{"name": "x", "script": "x"}], [{"name":"x"}]*5, "click"):
            with self.assertRaises(ValueError):
                pw.snapshot(URL, steps)
        self.request.assert_not_called()

    def test_redirect_and_resource_checks(self):
        self.request.return_value = response(b"", redirect="https://external.invalid/")
        with self.assertRaisesRegex(ValueError, "approved official hostname"):
            pw.PublicPage().get(URL)
        self.request.assert_called_once()
        self.request.return_value = response(b"pdf", "application/pdf")
        with self.assertRaisesRegex(ValueError, "fetch_official"):
            pw.PublicPage().get(URL)
        self.request.return_value = response(b"Too long")
        broker = pw.PublicPage()
        broker.remaining = 4
        with self.assertRaisesRegex(ValueError, "too large"):
            broker.get(URL)

    def test_dynamic_download_link(self):
        html = b"""
        <html><body>
          <label>Year<select onchange="show()"><option>Choose</option><option>2018</option></select></label>
          <script src="https://external.invalid/example.js"></script>
          <script src="app.js"></script>
        </body></html>"""
        script = b"""
        fetch('/submit', {method:'POST',body:'no'}).catch(()=>{});
        function show() {
          if (location.hash !== '#downloads') return;
          const b = document.createElement('button');
          b.innerText = 'Show downloads';
          b.onclick = async () => {
            history.pushState(null, '', '/edition/2018/');
            const path = await (await fetch('/files.json')).text();
            const a = document.createElement('a');
            a.innerText = 'Expenditure tables'; a.href = path;
            document.body.append(a);
          };
          document.body.append(b);
        }"""
        fixtures = {
            "/release": response(b"", redirect="/edition/"),
            "/edition/": response(html),
            "/edition/app.js": response(script, "text/javascript"),
            "/files.json": response(b"table.xlsx", "text/plain"),
        }
        self.request.side_effect = lambda url: fixtures[url.path]
        result = pw.snapshot(URL + "#downloads", [{"name": "Year", "option": "2018"}, {"name": "Show downloads"}])
        self.assertEqual(result["url"], "https://www.gov.uk/edition/#downloads")
        self.assertEqual(result["base"], "https://www.gov.uk/edition/2018/")
        self.assertIn("Expenditure tables", result["snapshot"])
        link = result["snapshot"].split("/url: ")[1].splitlines()[0]
        url = urljoin(result["base"], link)
        self.assertEqual(url, "https://www.gov.uk/edition/2018/table.xlsx")
        self.assertGreaterEqual(result["skipped"], 2)
        self.assertEqual([call.args[0].path for call in self.request.call_args_list], list(fixtures))

        # The browser found the link. Only the evidence fetch creates an object and receipt.
        data = b"PK\x03\x04example"
        fixtures["/edition/2018/table.xlsx"] = response(data, "application/octet-stream")
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
            receipt = pw.fetch.run(url)
            self.assertTrue(receipt["ok"])
            self.assertEqual(Path(receipt["path"]).read_bytes(), data)
            self.assertEqual(receipt["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(json.loads(Path("fetches.jsonl").read_text()), receipt)
