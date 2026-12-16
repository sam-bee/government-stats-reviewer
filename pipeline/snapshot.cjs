// Run only inside the isolated browser namespace. The parent supplies approved GET responses.
const { createRequire } = require("node:module");
const { realpathSync } = require("node:fs");
const { createInterface } = require("node:readline");
const { chromium } = createRequire(realpathSync("/usr/local/bin/playwright-cli"))("playwright-core");
const input = createInterface({input: process.stdin})[Symbol.asyncIterator]();
const receive = async () => JSON.parse((await input.next()).value);
const send = message => console.log(JSON.stringify(message));

async function inspect() {
  const {page: landing, steps} = await receive();
  // The outer Bubblewrap namespace isolates Chrome, including its driver and temporary profile.
  const browser = await chromium.launch({executablePath:"/chrome/chrome", args:["--disable-gpu"]});
  try {
    const context = await browser.newContext({acceptDownloads:false, serviceWorkers:"block"});
    const page = await context.newPage();
    // A load event can predate the click that starts an asynchronous catalogue update.
    const active = new Set();
    let changed;
    page.on("request", req => active.add(req));
    for (const event of ["requestfinished", "requestfailed"]) {
      page.on(event, req => { active.delete(req); changed = Date.now(); });
    }
    async function settle() {
      const start = changed = Date.now();
      while (active.size || Date.now() - changed < 500) {
        if (Date.now() - start > 5000) { skipped++; break; }
        await new Promise(resolve => setTimeout(resolve, 100));
      }
    }
    let pending = Promise.resolve(), first = true, skipped = 0;
    await context.route("**/*", async route => {
      const req = route.request();
      let result;
      if (first && req.isNavigationRequest()) {
        first = false;
        result = landing;
      } else if (req.method() === "GET" && ["script","stylesheet","fetch","xhr"].includes(req.resourceType())) {
        // Serialise pipe traffic even when the page requests several resources at once.
        pending = pending.then(() => { send({get:req.url()}); return receive(); });
        result = await pending;
      } else {
        if (req.isNavigationRequest() || req.method() !== "GET") skipped++;
        return route.abort();
      }
      if (!result) {
        skipped++;
        return route.abort();
      }
      await route.fulfill({headers:result.headers, body:Buffer.from(result.body,"base64")});
    });
    page.setDefaultTimeout(4000);
    await page.goto(landing.url, {waitUntil:"domcontentloaded", timeout:45000});
    await settle();
    for (const [index, step] of steps.entries()) {
      const byName = {name:step.name, exact:true};
      try {
        if (step.option !== undefined) {
          await page.getByRole("combobox", byName).selectOption({label:step.option});
        } else {
          const button = page.getByRole("button", byName).or(page.getByRole("tab", byName));
          await button.click();
        }
        await settle();
      } catch {
        return {error:"Could not use control " + (index + 1) + ". Check its exact name in a fresh snapshot."};
      }
    }
    const body = page.locator("body");
    const snapshot = await body.ariaSnapshot();
    const base = await page.evaluate(() => document.baseURI);
    return {base, snapshot:snapshot.length > 11500 ? snapshot.slice(0,11500) + "\n[truncated]" : snapshot, skipped};
  } finally {
    await browser.close();
  }
}

inspect().then(send, () => send({error:"Could not render the page. Check the browser installation or use the source catalogue."}));
