// Test the extension hooks without launching OMP or making model calls.
import { strict as assert } from "node:assert";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const temp = mkdtempSync(join(tmpdir(), "audit-policy-"));
process.on("exit", () => rmSync(temp, {recursive: true, force: true}));
process.env.AUDIT_CONTENT_DIR = join(temp, "research-content");
process.env.AUDIT_EVENTS = join(temp, "events.jsonl");
execFileSync("python3", ["-I", "pipeline/workspace.py", "prepare"]);
const code = readFileSync(".omp/extensions/audit.ts", "utf8");
const {default: install} = await import("data:text/javascript;base64," + Buffer.from(code).toString("base64"));
const hooks = {}, tools = {};
const pi = {
  zod: {object: x => x, string: () => ({optional: () => "string"}), array: x => ({optional: () => [x]})},
  on: (key, fn) => hooks[key] = fn,
  registerTool: t => tools[t.name] = t,
  getActiveTools: () => ["bash", "read", "task", "eval", "wait", "web_search", ...Object.keys(tools)],
  setActiveTools: a => { pi.enabled = a; }
};
install(pi);
const config = readFileSync(".omp/config.yml", "utf8");
assert.match(config, /^  web: web\/brave$/m);
assert.match(config, /^  webSearchProviderChoice: true$/m);
assert.match(config, /^  webKeyless: false$/m);
assert.match(config, /^    web: \[\]$/m);
const astra = "openai-codex/gpt-6.3-astra";
assert.doesNotMatch(config, /google|gemini/i);
const flash = "deepseek/deepseek-flash";
const roles = {main:astra,reviewer:flash,"document-retriever":flash};
const teams = {alpha:astra, charlie:flash};
const guides = ["audit-public-statistics", "reconstruct-rates", "detect-mixed-periods",
  "trace-discrepancies", "test-population-rules", "audit-revisions", "check-narrative-claims"];
const core = readFileSync(".omp/skills/audit-public-statistics/SKILL.md", "utf8");
for (const name of guides) {
  const guide = readFileSync(join(".omp/skills", name, "SKILL.md"), "utf8");
  assert.equal(guide.match(/^name: (.+)$/m)[1], name);
  assert.match(guide, /^description: \S.+$/m);
  if (name !== "audit-public-statistics") assert.ok(core.includes("`" + name + "`"), name);
}
const lead = readFileSync(".omp/AGENTS.md", "utf8");
const rules = readFileSync("RULES.md", "utf8");
const reviewer = readFileSync(".omp/agents/reviewer.md", "utf8");
assert.ok(reviewer.includes("/output/review.md"));
assert.ok(lead.includes("/review/output/review.md"));
const visible = text => text.replace(/^model: .*$/gm, "");
const identities = /openai|gemini|google-ai-ultra|deepseek|gpt-6|astra|neon/i;
assert.doesNotMatch(lead + rules + visible(reviewer), identities);
assert.doesNotMatch(lead + rules + reviewer, /\b(bravo|delta|echo)\b/i);
assert.doesNotMatch(rules, /reconstruct-rates|detect-mixed-periods|trace-discrepancies/);
assert.match(config, /^  maxConcurrency: 6$/m);
assert.match(config, /^  perCallModel: "off"$/m);
assert.match(config, /^  enableEffort: false$/m);
assert.ok(config.includes("default: " + astra + ":high"));
for (const [alias, model] of Object.entries(teams)) {
  roles[alias+"-researcher"] = model;
  roles[alias+"-research-assistant"] = model;
  assert.ok(lead.includes(alias + "-researcher"));
  for (const prompt of [lead, rules, reviewer]) assert.ok(prompt.includes("/" + alias));
}
assert.deepEqual(readdirSync(".omp/agents").filter(f => f.endsWith(".md")).sort(),
  Object.keys(roles).filter(name => name !== "main").map(name => name + ".md").sort());
function context(name, model) {
  const [provider, id] = model.split("/");
  return {agent:{name, id:name, kind:name==="main" ? "main":"sub"}, model:{provider,id},
    cwd:process.cwd(), skills:[{name:"example"}]};
}
function assertBlocked(ctx) {
  let aborted = false;
  ctx.abort = () => { aborted = true; };
  assert.deepEqual(hooks.before_provider_request({},ctx),{});
  assert.ok(aborted);
  assert.ok(hooks.tool_call({toolName:"audit_shell"},ctx).block);
  assert.ok(hooks.tool_call({toolName:"web_search"},ctx).block);
}
const unassigned = ["task", "openai-researcher", "gemini-researcher", "deepseek-research-assistant"];
for (const team of ["bravo", "delta", "echo"]) {
  unassigned.push(team+"-researcher", team+"-research-assistant");
}
for (const name of unassigned) assertBlocked(context(name, astra));
for (const [name, model] of Object.entries(roles)) {
  const ctx = context(name, model);
  await hooks.session_start({},ctx);
  const canSearch = name !== "main" && name !== "reviewer";
  if (name !== "main") {
    const profile = readFileSync(`.omp/agents/${name}.md`, "utf8");
    assert.equal(profile.match(/^name: (.+)$/m)[1], name);
    assert.equal(profile.match(/^model: (.+)$/m)[1], model);
    assert.doesNotMatch(visible(profile), identities);
    if (name.endsWith("researcher")) {
      const assistant = name.replace(/researcher$/, "research-assistant");
      assert.equal(profile.match(/^spawns: (.+)$/m)[1], "[" + assistant + "]");
      assert.ok(profile.split("---")[2].includes(assistant));
      assert.match(profile, /research-outcomes\/final\.md/);
    } else assert.doesNotMatch(profile, /^spawns:/m);
    if (name !== "document-retriever") {
      assert.equal(profile.match(/^skills: (.+)$/m)[1], "[" + guides.join(", ") + "]");
      assert.match(profile, /^autoloadSkills: \[audit-public-statistics\]$/m);
    }
    const listed = profile.match(/^tools: (.+)$/m)[1].split(/,\s*/);
    assert.equal(listed.includes("task"), name.endsWith("researcher"));
    assert.equal(listed.includes("web_search"), canSearch);
    assert.equal(listed.includes("fetch_official"), name === "document-retriever");
    assert.equal(listed.includes("playwright_official"), name === "document-retriever");
    for (const key of ["skills", "autoloadSkills"]) {
      const list = profile.match(new RegExp("^"+key+": (.+)$", "m"))[1];
      assert.equal(list.includes("playwright-cli"), name === "document-retriever");
    }
  }
  for (const toolName of pi.getActiveTools()) {
    const allowed = toolName==="audit_shell" ||
      (canSearch && toolName === "web_search") ||
      (name === "document-retriever" && ["fetch_official","playwright_official"].includes(toolName)) ||
      ((name === "main" || name.endsWith("researcher")) && ["task","wait"].includes(toolName));
    assert.equal(pi.enabled.includes(toolName), allowed);
    assert.equal(!hooks.tool_call({toolName},ctx)?.block, allowed);
  }
  const search = input => hooks.tool_call({toolName: "web_search", input}, ctx);
  const query = {query: "site:gov.uk statistics", limit: 5};
  for (const choice of [{}, {provider: "auto"}, {provider: "brave"}]) {
    const decision = search({...query, ...choice});
    if (canSearch) assert.deepEqual(decision, {input: {...query, provider: "brave"}});
    else assert.equal(decision.block, true);
  }
  for (const override of [{provider: "hosted"}, {provider: "xai"}, {model: "web/hosted"}]) {
    assert.equal(search({...query, ...override}).block, true);
  }
  for (const agent of [...Object.keys(roles), ...unassigned]) {
    const ok = name === "main" ? ["document-retriever","reviewer",...Object.keys(teams).map(t=>t+"-researcher")].includes(agent)
       : name.endsWith("researcher") && agent === name.slice(0,-2)+"-assistant";
    assert.equal(!hooks.before_subagent_spawn({agent},ctx)?.block, ok);
  }
  const result = await tools.audit_shell.execute("test",{command:"cat /RULES.md"},undefined,undefined,ctx);
  assert.equal(result.isError,false,result.content[0].text);
  assert.match(result.content[0].text,/Political neutrality/);
  const inspect = () => tools.playwright_official.execute("test", {url:"https://example.invalid/"}, undefined, undefined, ctx);
  if (name === "document-retriever") {
    const refused = await inspect();
    assert.ok(refused.isError);
    assert.match(refused.content[0].text, /not an approved official hostname/);
  } else assert.throws(inspect, /unavailable/);
  assert.equal(hooks.before_provider_request({},ctx),undefined);
  const usage = {input:12, cacheRead:20, cacheWrite:0, output:8, totalTokens:40, reasoningTokens:3};
  const message = {role:"assistant", usage:{...usage, ignored:"private"}, content:"private"};
  hooks.message_end({message:{...message, role:"toolResult"}},ctx);
  hooks.message_end({message},ctx);
  assertBlocked({...ctx, model:{...ctx.model, id:"wrong"}});
  assertBlocked({...ctx, model:{...ctx.model, provider:"wrong"}});
  assertBlocked({...ctx, model:undefined});
}
console.log("All", Object.keys(roles).length, "role policies, profiles and shell bindings passed");
const trace = readFileSync(process.env.AUDIT_EVENTS, "utf8");
assert.ok(!trace.includes("private"));
const usageRows = trace.trim().split("\n").map(JSON.parse).filter(row => row.event === "usage");
assert.deepEqual(usageRows.map(row => row.role), Object.keys(roles));
for (const row of usageRows) {
  assert.equal(row.id, row.role);
  assert.deepEqual(row.usage, {input:12,cacheRead:20,cacheWrite:0,output:8,totalTokens:40,reasoningTokens:3});
}
console.log("Per-response token records passed");
const main = context("main", astra);
const clockCheck = () => tools.audit_shell.execute("test",{command:"echo ok"},undefined,undefined,main);
process.env.AUDIT_CLOCK_START = String(Date.UTC(2026,0,1,23,0)/1000);
for (const value of ["2h", "120m", "7200s", "7200"]) {
  process.env.AUDIT_TIME_LIMIT = value;
  const result = await clockCheck();
  assert.match(result.content[0].text,/sources 23:18:00.*drafts 00:00:00.*finals 00:30:00.*hard stop 01:00:00/);
}
delete process.env.AUDIT_TIME_LIMIT;
assert.equal((await clockCheck()).content[0].text.trim(), "ok");
console.log("Timed and untimed handoff checks passed");
