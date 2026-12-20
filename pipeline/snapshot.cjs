// Sandboxed Playwright snapshot runner for public HTTPS pages.
const { createRequire } = require("node:module");
const { existsSync, realpathSync } = require("node:fs");

const MAX_REQUESTS = 96, INSPECTION_SECONDS = 120;
const HOST = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?::443)?$/i;
const SECRET = /(?:^|[&;])(?:[\w-]*token|api[_-]?key|sig(?:nature)?|password|credential|x-amz-\w+)=/i;
const PAGE_TYPES = new Set(["text/html", "application/xhtml+xml"]);
const ASSET_TYPES = new Set(["script", "stylesheet", "fetch", "xhr"]);
const BAD_PAGE = "unsupported page resource. Use fetch_official for files";
const unquote = s => s.replace(/(?:%[0-9a-f]{2})+/gi, m => Buffer.from(m.replace(/%/g, ""), "hex").toString("utf8"));

function checked(url) {
  if (typeof url !== "string" || !url || /[^\x21-\x7e]|\\/.test(url)) throw new Error("expected a percent-encoded HTTPS URL");
  let parsed;
  try { parsed = new URL(url); } catch {}
  const authority = /^https:\/\//i.test(url) ? url.slice(8).split(/[/?#]/, 1)[0] : "";
  if (!parsed || parsed.protocol !== "https:" || parsed.username || parsed.password ||
      !HOST.test(authority) || !HOST.test(parsed.host)) {
    throw new Error("expected an HTTPS hostname without credentials or custom port");
  }
  if (SECRET.test(unquote(parsed.search.slice(1)))) throw new Error("credential-bearing links are not accepted");
  parsed.hash = "";
  return parsed.href;
}

function validateSteps(steps) {
  if (!Array.isArray(steps)) throw new Error("expected a list of controls");
  for (const step of steps) {
    const proto = step && typeof step === "object" ? Object.getPrototypeOf(step) : false;
    if ((proto !== Object.prototype && proto !== null) || typeof step.name !== "string" || !step.name ||
        Object.keys(step).some(k => k !== "name" && k !== "option") ||
        (step.option !== undefined && (typeof step.option !== "string" || !step.option))) {
      throw new Error("expected a control name and optional option label");
    }
  }
}

async function inspect(url, steps = [], options = {}) {
  checked(url);
  validateSteps(steps);
  const cliPath = options.cliPath ?? "/usr/local/bin/playwright-cli";
  const executablePath = options.executablePath ?? (existsSync("/chrome/chrome") ? "/chrome/chrome" : "/opt/google/chrome/chrome");
  if (!existsSync(cliPath) || !existsSync(executablePath)) throw new Error("Playwright CLI or Chrome unavailable");
  const { chromium } = createRequire(realpathSync(cliPath))("playwright-core");
  const deadline = Date.now() + (options.timeoutSeconds ?? INSPECTION_SECONDS) * 1000;
  const left = () => { const ms = deadline - Date.now(); if (ms <= 0) throw new Error("Playwright inspection timed out"); return ms; };
  let remaining = options.maxRequests ?? MAX_REQUESTS, skipped = 0;
  const browser = await chromium.launch({executablePath, args: ["--disable-gpu"], timeout: left()});
  try {
    const context = await browser.newContext({acceptDownloads: false, serviceWorkers: "block"});
    const page = await context.newPage();
    const active = new Set();
    let changed = Date.now();
    page.on("request", req => active.add(req));
    for (const ev of ["requestfinished", "requestfailed"]) page.on(ev, req => { active.delete(req); changed = Date.now(); });
    const settle = async () => {
      changed = Date.now();
      while (active.size || Date.now() - changed < 500) { left(); await new Promise(r => setTimeout(r, 100)); }
    };
    await context.route("**/*", async route => {
      const req = route.request(), type = req.resourceType();
      const mainNav = req.isNavigationRequest() && req.frame() === page.mainFrame() && type === "document";
      if (req.method() !== "GET" || (!mainNav && !ASSET_TYPES.has(type))) {
        if (req.method() !== "GET" || req.isNavigationRequest()) skipped++;
        return route.abort();
      }
      try { checked(req.url()); } catch { skipped++; return route.abort(); }
      if (remaining <= 0) { skipped++; return route.abort(); }
      remaining--;
      if (!options.fulfill) return route.continue();
      const res = await options.fulfill(req);
      return res ? route.fulfill(res) : (skipped++, route.abort());
    });
    let response;
    try { response = await page.goto(url, {waitUntil: "domcontentloaded", timeout: left()}); } catch (err) {
      if (Date.now() >= deadline) throw new Error("Playwright inspection timed out");
      throw /Download is starting/i.test(err?.message) ? new Error(BAD_PAGE) : err;
    }
    if (!response) throw new Error(BAD_PAGE);
    checked(response.url());
    const h = response.headers(), head = k => (h[k] || "").split(";")[0].trim().toLowerCase();
    if (response.status() !== 200 || !PAGE_TYPES.has(head("content-type")) || head("content-disposition") === "attachment") throw new Error(BAD_PAGE);
    await settle();
    for (const [index, step] of steps.entries()) {
      const byName = {name: step.name, exact: true}, timeout = Math.min(left(), 30_000);
      try {
        if (step.option !== undefined) await page.getByRole("combobox", byName).selectOption({label: step.option}, {timeout});
        else await page.getByRole("button", byName).or(page.getByRole("tab", byName)).click({timeout});
        await settle();
      } catch {
        if (Date.now() >= deadline) throw new Error("Playwright inspection timed out");
        throw new Error("Could not use control " + (index + 1) + ". Check its exact name in a fresh snapshot.");
      }
    }
    const snapshot = await page.locator("body").ariaSnapshot({timeout: left()});
    checked(page.url());
    return {url: page.url(), base: checked(await page.evaluate(() => document.baseURI)), snapshot, skipped};
  } finally {
    await browser.close();
  }
}

module.exports = { checked, validateSteps, inspect, MAX_REQUESTS };

if (require.main === module) {
  const timer = setTimeout(() => { console.log("Playwright inspection failed. Playwright inspection timed out"); process.exit(1); }, INSPECTION_SECONDS * 1000).unref();
  (async () => {
    const args = JSON.parse(process.argv[2]);
    console.log(JSON.stringify(await inspect(args?.url, args?.steps)));
  })().catch(err => {
    console.log("Playwright inspection failed. " + (err?.message || "unexpected error"));
    process.exitCode = 1;
  }).finally(() => clearTimeout(timer));
}
