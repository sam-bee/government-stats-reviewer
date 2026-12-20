// Offline role, quota and prompt checks. No model requests.
import { strict as assert } from "node:assert";
import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
const temp = mkdtempSync(join(tmpdir(), "audit-policy-"));
process.on("exit", () => rmSync(temp, {recursive: true, force: true}));
const source = readFileSync(".omp/extensions/audit.ts", "utf8");
const config = readFileSync(".omp/config.yml", "utf8");
assert.match(config, /maxRecursionDepth: 1/);
assert.match(config, /maxConcurrency: 12/);
assert.match(config, /peerMessaging: false/);
assert.deepEqual(readdirSync(".omp/agents").sort(), ["researcher.md", "reviewer.md"]);
const shared = ["RULES.md", ".omp/SYSTEM_TEMPLATE.md", ".omp/AGENTS.md", ".omp/agents/researcher.md",
  ".omp/agents/reviewer.md"].map(f => readFileSync(f, "utf8")).join("\n");
assert.doesNotMatch(shared, /research.assistant|astra|deepseek|mistral|gpt-6|retriever/i);
assert.equal((shared.match(/thinkingLevel: high/g) ?? []).length, 2);
const astra = "openai-codex/gpt-6.3-astra";
const deepseek = "deepseek/deepseek-flash";
const nano = "mistral/mistral-5-nano";
const models = [astra, deepseek, nano, astra, deepseek, nano];
process.env.MISTRAL_API_KEY = "fixture-only";
process.env.AUDIT_EVENTS = join(temp, "events.jsonl");
const {default:install, exhausted} = await import("data:text/javascript;base64," +
  Buffer.from(source).toString("base64"));
for (const detail of [{errorStatus:402}, {errorId:0x80000}, {errorMessage:"insufficient_quota"},
  {errorMessage:"Insufficient Balance"}, {errorClassificationMessage:"usage limit reached"}]) {
  assert.ok(exhausted({stopReason:"error",...detail}));
}
assert.ok(!exhausted({stopReason:"error", errorStatus:429, errorMessage:"temporary rate limit"}));
assert.ok(!exhausted({stopReason:"stop", errorMessage:"usage limit"}));
const hooks={}, tools={}, providers={};
let enabled, aborted = false;
const all = ["task","wait","eval","bash","audit_shell","audit_board","read","write","web_search"];
const pi = {
  zod:{object:x=>x,string:()=>({optional:()=>""})},
  registerProvider:(name,config)=>providers[name]=config,
  registerTool:t=>tools[t.name]=t, on:(name,f)=>hooks[name]=f,
  getActiveTools:()=>all, setActiveTools:x=>enabled=x, getThinkingLevel:()=>"high"
};
install(pi);
assert.deepEqual(Object.keys(providers), ["mistral"]);
assert.equal(providers.mistral.baseUrl, "https://api.mistral.ai/v1");
assert.equal(providers.mistral.apiKey, "MISTRAL_API_KEY");
assert.equal(providers.mistral.models[0].id, "mistral-5-nano");
const ctx = (id, model) => {
  const [provider, name] = model.split("/");
  return {agent:{kind:id==="Main"?"main":"sub", id, name:id==="Review"?"reviewer":"researcher"},
    model:{provider,id:name}, getSystemPrompt:()=>[shared], abort:()=>aborted=true};
};
const lead = ctx("Main",astra);
const call = (c,toolName,input={},toolCallId="swarm") => hooks.tool_call({toolName,input,toolCallId},c);
await hooks.session_start({},lead);
assert.deepEqual(enabled,["task","audit_shell"]);
assert.equal(hooks.before_provider_request({payload:{reasoning:{effort:"high"}}},lead),undefined);
const batch = call(lead,"task",{tasks:[{agent:"researcher",task:"unexpected"}]}).input;
assert.equal(batch.tasks.length,12);
assert.ok(!JSON.stringify(batch).includes("unexpected"));
for (const [i,item] of batch.tasks.entries()) {
  assert.equal(item.name, (i < 6 ? "F" : "G") + (i % 6 + 1));
  const expected = models[i % 6];
  const effort = i >= 6 && expected !== astra ? "max" : "high";
  const params={parentToolCallId:"swarm",itemIndex:i,agent:"researcher",spawnKey:item.name};
  assert.deepEqual(hooks.before_subagent_spawn(params,lead),{model:expected+":"+effort});
  const child = ctx(item.name, expected);
  await hooks.session_start({},child);
  assert.deepEqual(enabled,["audit_shell","audit_board"]);
  assert.equal(hooks.before_subagent_spawn(params,child).block,true);
  for (const tool of all) assert.equal(!call(child,tool)?.block,enabled.includes(tool));
}
assert.ok(call(lead,"task",{tasks:[{agent:"reviewer"}]},"early").block);
hooks.tool_result({toolName:"task",toolCallId:"swarm",isError:false},lead);
assert.ok(call(lead,"task",batch).block);
assert.equal(call(lead,"task",{tasks:[{agent:"reviewer"}]},"final").input.tasks.length,1);
assert.ok(call(lead,"task",batch).block);
assert.deepEqual(hooks.before_subagent_spawn({
  parentToolCallId:"final",itemIndex:0,agent:"reviewer",spawnKey:"Review"
},lead),{model:deepseek+":high"});
const reviewer = ctx("Review",deepseek);
await hooks.session_start({},reviewer);
assert.deepEqual(enabled,["audit_shell"]);
assert.ok(!aborted);
// A later downgrade must abort even after the initial request was verified.
process.env.AUDIT_EVENTS = join(temp, "downgrade.jsonl");
install({...pi, getThinkingLevel:()=>"max"});
const maxNano = ctx("G6",nano);
hooks.before_provider_request({payload:{reasoning_effort:"max"}},maxNano);
assert.ok(!aborted);
hooks.before_provider_request({payload:{reasoning_effort:"high"}},maxNano);
assert.ok(aborted);
assert.equal(readFileSync(process.env.AUDIT_EVENTS+".stop","utf8"),"effort-blocked");
for (const status of [402,401,403]) {
  const failed = ctx("F3",nano);
  process.env.AUDIT_EVENTS = join(temp, status + ".jsonl");
  install(pi);
  aborted = false;
  hooks.message_end({message:{role:"assistant",stopReason:"error",errorStatus:status,
    errorMessage:"secret",usage:{input:2,output:1,cacheRead:3,cacheWrite:0,totalTokens:6}}},failed);
  assert.ok(aborted);
  assert.ok(call(lead,"audit_shell").block);
  assert.equal(readFileSync(process.env.AUDIT_EVENTS+".stop","utf8"),
    status===402 ? "quota-exhausted" : "setup-blocked");
  assert.ok(!readFileSync(process.env.AUDIT_EVENTS,"utf8").includes("secret"));
}
delete process.env.MISTRAL_API_KEY;
process.env.AUDIT_EVENTS = join(temp, "missing-key.jsonl");
install(pi);
aborted = false;
hooks.before_provider_request({},lead);
assert.ok(aborted);
assert.equal(readFileSync(process.env.AUDIT_EVENTS+".stop","utf8"),"setup-blocked");
console.log("Passed fixed roster, permissions, credential and quota checks");
