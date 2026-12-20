"""Exercise the real Playwright renderer with offline publisher fixtures."""
import json
from pathlib import Path
import subprocess
from unittest import TestCase
from urllib.parse import urljoin

SCRIPT = Path(__file__).resolve().parent.parent / "pipeline/snapshot.cjs"
URL = "https://www.gov.uk/release"


def run_node(*args):
    return subprocess.run(["/usr/bin/node", *args], capture_output=True, text=True, check=False)


class PlaywrightTests(TestCase):
    def test_invalid_inputs_fail_before_browser(self):
        invalid_urls = (
            "http://www.gov.uk/",
            "https://localhost/",
            "https://127.0.0.1/",
            "https://user:pass@www.gov.uk/",
            "https://www.gov.uk:8443/",
            URL + "?token=private",
            URL + "?api%5Fkey=secret",
            "https://www.gov.uk/a\\b",
            "https://www.gov.uk/café",
        )
        for url in invalid_urls:
            proc = run_node(str(SCRIPT), json.dumps({"url": url}))
            self.assertEqual(proc.returncode, 1, url)
            self.assertTrue(proc.stdout.startswith("Playwright inspection failed."), proc.stdout)
        for steps in ([{"name": "x", "script": "x"}], [{"name": ""}], [{"name": "Year", "option": ""}], "click"):
            proc = run_node(str(SCRIPT), json.dumps({"url": URL, "steps": steps}))
            self.assertEqual(proc.returncode, 1, repr(steps))
            self.assertTrue(proc.stdout.startswith("Playwright inspection failed."), proc.stdout)
        check_js = f"""
        const {{ checked, inspect, MAX_REQUESTS }} = require({json.dumps(str(SCRIPT))});
        if (MAX_REQUESTS !== 96) throw new Error("bad MAX_REQUESTS");
        if (checked("https://www.gov.uk:443/a?q=%ZZ#frag") !== "https://www.gov.uk/a?q=%ZZ") throw new Error("bad checked");
        (async () => {{
          let msg = "";
          try {{ await inspect("http://www.gov.uk/", [], {{executablePath: "/nonexistent"}}); }}
          catch (e) {{ msg = e.message; }}
          if (!msg.includes("HTTPS hostname")) throw new Error("unexpected: " + msg);
        }})().catch(e => {{ console.error(e); process.exit(1); }});
        """
        proc = run_node("-e", check_js)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_dynamic_download_link_and_filters(self):
        harness = f"""
        const {{ inspect }} = require({json.dumps(str(SCRIPT))});
        const html = `
        <html><body>
          <label>Year<select onchange="show()"><option>Choose</option><option>2018</option></select></label>
          <img src="https://cdn.example.org/logo.png">
          <iframe src="https://ads.example.org/embed"></iframe>
          <script src="https://cdn.example.org/app.js"></script>
        </body></html>`;
        const script = `
        fetch('/submit', {{method:'POST',body:'no'}}).catch(()=>{{}});
        fetch('https://www.gov.uk/leak?token=secret').catch(()=>{{}});
        function show() {{
          if (location.hash !== '#downloads') return;
          const b = document.createElement('button');
          b.innerText = 'Show downloads';
          b.onclick = async () => {{
            history.pushState(null, '', '/edition/2018/');
            const path = await (await fetch('/files.json')).text();
            const a = document.createElement('a');
            a.innerText = 'Expenditure tables'; a.href = path;
            document.body.append(a);
          }};
          document.body.append(b);
        }}`;
        const fixtures = {{
          "https://www.gov.uk/edition/": {{status: 200, contentType: "text/html", body: html}},
          "https://cdn.example.org/app.js": {{status: 200, contentType: "text/javascript", body: script}},
          "https://www.gov.uk/files.json": {{status: 200, contentType: "text/plain", body: "table.xlsx"}},
        }};
        const seen = [];
        inspect(
          "https://www.gov.uk/edition/#downloads",
          [{{name: "Year", option: "2018"}}, {{name: "Show downloads"}}],
          {{fulfill: req => {{ seen.push(req.url()); return fixtures[req.url()] ?? null; }}}}
        ).then(result => console.log(JSON.stringify({{result, seen}})), err => {{ console.error(err); process.exit(1); }});
        """
        proc = run_node("-e", harness)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        result = payload["result"]
        self.assertEqual(result["url"], "https://www.gov.uk/edition/2018/")
        self.assertEqual(result["base"], "https://www.gov.uk/edition/2018/")
        self.assertIn("Expenditure tables", result["snapshot"])
        link = result["snapshot"].split("/url: ")[1].splitlines()[0]
        self.assertEqual(urljoin(result["base"], link), "https://www.gov.uk/edition/2018/table.xlsx")
        self.assertEqual(result["skipped"], 3)
        self.assertEqual(payload["seen"], [
            "https://www.gov.uk/edition/",
            "https://cdn.example.org/app.js",
            "https://www.gov.uk/files.json",
        ])

    def test_rejects_non_html_and_enforces_request_budget(self):
        harness = f"""
        const {{ inspect }} = require({json.dumps(str(SCRIPT))});
        async function expectError(url, fulfill, pattern) {{
          try {{
            await inspect(url, [], {{fulfill}});
            throw new Error("expected failure for " + url);
          }} catch (err) {{
            if (!pattern.test(err.message)) throw new Error("unexpected error: " + err.message);
          }}
        }}
        (async () => {{
          await expectError(
            "https://www.gov.uk/report.pdf",
            () => ({{status: 200, contentType: "application/pdf", body: Buffer.from("%PDF-1.4")}}),
            /fetch_official/
          );
          await expectError(
            "https://www.gov.uk/download",
            () => ({{status: 200, headers: {{"content-type": "text/html", "content-disposition": "attachment; filename=a.html"}}, body: "<html><body>hi</body></html>"}}),
            /fetch_official/
          );
          await expectError(
            "https://www.gov.uk/missing",
            () => ({{status: 404, contentType: "text/html", body: "<html><body>nope</body></html>"}}),
            /fetch_official/
          );
          const seen = [];
          const html = `<html><body><p>Budget</p><script>
            fetch('/a').catch(()=>{{}});
            fetch('/b').catch(()=>{{}});
            fetch('/c').catch(()=>{{}});
          </script></body></html>`;
          const res = await inspect("https://www.gov.uk/budget", [], {{
            maxRequests: 2,
            fulfill: req => {{
              seen.push(req.url());
              return req.url().endsWith("/budget")
                ? {{status: 200, contentType: "text/html", body: html}}
                : {{status: 200, contentType: "text/plain", body: "ok"}};
            }},
          }});
          console.log(JSON.stringify({{seen, skipped: res.skipped}}));
        }})().catch(err => {{ console.error(err); process.exit(1); }});
        """
        proc = run_node("-e", harness)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(len(payload["seen"]), 2)
        self.assertEqual(payload["skipped"], 2)
