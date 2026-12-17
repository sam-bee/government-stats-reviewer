"""Exercise the real Playwright renderer with offline publisher fixtures."""
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urljoin

import audit_playwright as pw
from http_fixture import response

URL = "https://www.gov.uk/release"


class PlaywrightTests(TestCase):
    def setUp(self):
        self.request = self.enterContext(patch.object(pw.fetch, "request"))

    def test_invalid_inputs_never_reach_network(self):
        for url in ("http://www.gov.uk/", "https://localhost/", URL + "?token=private"):
            with self.assertRaises(ValueError):
                pw.snapshot(url)
        for steps in ([{"name": "x", "script": "x"}], [{"name": ""}], "click"):
            with self.assertRaises(ValueError):
                pw.snapshot(URL, steps)
        self.request.assert_not_called()

    def test_redirect_and_resource_checks(self):
        self.request.return_value = response(b"", status=302, Location="http://files.example.org/")
        with self.assertRaisesRegex(ValueError, "HTTPS hostname"):
            pw.PublicPage().get(URL)
        self.request.assert_called_once()
        self.request.return_value = response(b"pdf", "application/pdf")
        with self.assertRaisesRegex(ValueError, "fetch_official"):
            pw.PublicPage().get(URL)

    def test_redirects_and_assets_share_one_budget(self):
        broker = pw.PublicPage()
        large = b"x" * (5 * 1024 * 1024)
        self.request.side_effect = [
            *(response(b"", status=302, Location=f"https://cdn.example.org/{n}") for n in range(7)),
            response(large, "text/javascript"), response(b"more", "text/plain"),
        ]
        broker.get(URL)
        self.assertEqual(broker.requests, pw.MAX_REQUESTS - 8)
        self.assertEqual(broker.remaining, pw.MAX_BYTES - len(large))
        broker.remaining = 3
        with self.assertRaisesRegex(ValueError, "byte budget"):
            broker.get(URL)
        broker = pw.PublicPage()
        self.request.side_effect = lambda *args, **kwargs: response(b"", status=302, Location="/loop")
        self.request.reset_mock()
        with self.assertRaisesRegex(ValueError, "request budget"):
            broker.get(URL)
        self.assertEqual(self.request.call_count, pw.MAX_REQUESTS)

    def test_dynamic_download_link(self):
        html = b"""
        <html><body>
          <label>Year<select onchange="show()"><option>Choose</option><option>2018</option></select></label>
          <script src="https://cdn.example.org/app.js"></script>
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
            "/release": response(b"", status=302, Location="/edition/"),
            "/edition/": response(html, "text/html"),
            "/app.js": response(script, "text/javascript"),
            "/files.json": response(b"table.xlsx", "text/plain"),
        }
        self.request.side_effect = lambda url, **kwargs: fixtures[url.path]
        result = pw.snapshot(URL + "#downloads", [{"name": "Year", "option": "2018"}, {"name": "Show downloads"}])
        self.assertEqual(result["url"], "https://www.gov.uk/edition/#downloads")
        self.assertEqual(result["base"], "https://www.gov.uk/edition/2018/")
        self.assertIn("Expenditure tables", result["snapshot"])
        link = result["snapshot"].split("/url: ")[1].splitlines()[0]
        url = urljoin(result["base"], link)
        self.assertEqual(url, "https://www.gov.uk/edition/2018/table.xlsx")
        self.assertGreaterEqual(result["skipped"], 1)
        self.assertEqual(self.request.call_args_list[2].args[0].hostname, "cdn.example.org")
        self.assertEqual([call.args[0].path for call in self.request.call_args_list], list(fixtures))
