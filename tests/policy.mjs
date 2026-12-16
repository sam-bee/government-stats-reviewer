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
const roles = {main:"openai-codex",reviewer:"deepseek","document-retriever":"deepseek"};
for (const suffix of ["researcher","research-assistant"]) {
  roles["openai-"+suffix] = "openai-codex";
  roles["gemini-"+suffix] = "google-ai-ultra";
}
for (const [name, provider] of Object.entries(roles)) {
  const ctx = {agent: {name, kind: name==="main" ? "main":"sub"},model:{provider},cwd:process.cwd()};
  await hooks.session_start({},ctx);
  for (const toolName of pi.getActiveTools()) {
    const allowed = toolName==="audit_shell" ||
      (name === "document-retriever" && ["web_search","fetch_official"].includes(toolName)) ||
      ((name === "main" || name.endsWith("researcher")) && ["task","wait"].includes(toolName));
    assert.equal(pi.enabled.includes(toolName), allowed);
    assert.equal(!hooks.tool_call({toolName},ctx)?.block, allowed);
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
}
console.log("All seven role policies and shell bindings passed");
