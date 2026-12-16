// Test the extension hooks without launching OMP or making model calls.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
const code = readFileSync(".omp/extensions/audit.ts", "utf8");
const {default: install} = await import("data:text/javascript;base64," + Buffer.from(code).toString("base64"));
const hooks = {}, tools = {};
const pi = {
  zod: {object: x => x, string: () => "string"},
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
const roles = {main:"openai-codex",reviewer:"deepseek","document-retriever":"deepseek"};
for (const suffix of ["researcher","research-assistant"]) {
  roles["openai-"+suffix] = "openai-codex";
  roles["gemini-"+suffix] = "google-ai-ultra";
}
for (const [name, provider] of Object.entries(roles)) {
  const ctx = {agent: {name, kind: name==="main" ? "main":"sub"},model:{provider},cwd:process.cwd()};
  await hooks.session_start({},ctx);
  const canSearch = name !== "main" && name !== "reviewer";
  if (name !== "main") {
    const profile = readFileSync(`.omp/agents/${name}.md`, "utf8");
    const listed = profile.match(/^tools: (.+)$/m)[1].split(/,\s*/);
    assert.equal(listed.includes("web_search"), canSearch);
    assert.equal(listed.includes("fetch_official"), name === "document-retriever");
  }
  for (const toolName of pi.getActiveTools()) {
    const allowed = toolName==="audit_shell" ||
      (canSearch && toolName === "web_search") ||
      (name === "document-retriever" && toolName === "fetch_official") ||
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
  for (const agent of [...Object.keys(roles),"task"]) {
    const ok = name === "main" ? ["document-retriever","reviewer","openai-researcher","gemini-researcher"].includes(agent)
       : name.endsWith("researcher") && agent === name.slice(0,-2)+"-assistant";
    assert.equal(!hooks.before_subagent_spawn({agent},ctx)?.block, ok);
  }
  const result = await tools.audit_shell.execute("test",{command:"cat /RULES.md"},undefined,undefined,ctx);
  assert.equal(result.isError,false);
  assert.match(result.content[0].text,/Political neutrality/);
  assert.equal(hooks.before_provider_request({},ctx),undefined);
  ctx.model.provider="wrong";
  let aborted = false;
  ctx.abort = () => { aborted = true; };
  assert.deepEqual(hooks.before_provider_request({},ctx),{});
  assert.ok(aborted);
  assert.ok(hooks.tool_call({toolName:"audit_shell"},ctx).block);
  assert.equal(search(query).block, true);
}
console.log("All seven role policies and shell bindings passed");
const main = {agent:{kind:"main"}, model:{provider:"openai-codex"},cwd:process.cwd()};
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
