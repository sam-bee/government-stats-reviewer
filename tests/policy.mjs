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
assert.deepEqual(readdirSync(".omp/agents").sort(), ["document-retriever.md", "researcher.md", "reviewer.md"]);
const shared = ["RULES.md", ".omp/SYSTEM_TEMPLATE.md", ".omp/AGENTS.md", ".omp/agents/researcher.md",
  ".omp/agents/reviewer.md"].map(f => readFileSync(f, "utf8")).join("\n");
const retrieverPrompt = readFileSync(".omp/agents/document-retriever.md", "utf8");
assert.doesNotMatch(shared, /research.assistant|astra|deepseek|mistral|gpt-6/i);
assert.equal((shared.match(/thinkingLevel: high/g) ?? []).length, 2);
const astra = "openai-codex/gpt-6.3-astra";
const deepseek = "deepseek/deepseek-flash";
const nano = "mistral/mistral-5-nano";
const models = [astra, deepseek, nano, astra, deepseek, nano];
process.env.MISTRAL_API_KEY = "fixture-only";
process.env.AUDIT_EVENTS = join(temp, "events.jsonl");
const {default:install, exhausted, timing} = await import("data:text/javascript;base64," +
  Buffer.from(source).toString("base64"));
for (const detail of [{errorStatus:402}, {errorId:0x80000}, {errorMessage:"insufficient_quota"},
  {errorMessage:"Insufficient Balance"}, {errorClassificationMessage:"usage limit reached"}]) {
  assert.ok(exhausted({stopReason:"error",...detail}));
}
assert.ok(!exhausted({stopReason:"error", errorStatus:429, errorMessage:"temporary rate limit"}));
assert.ok(!exhausted({stopReason:"stop", errorMessage:"usage limit"}));
// Timing checks: untimed preserves slot + UTC; timed supports AUDIT_TIME_LIMIT and AUDIT_SECONDS fallback.
const savedClock = [process.env.AUDIT_CLOCK_START, process.env.AUDIT_TIME_LIMIT, process.env.AUDIT_SECONDS];
delete process.env.AUDIT_CLOCK_START;
delete process.env.AUDIT_TIME_LIMIT;
delete process.env.AUDIT_SECONDS;
assert.match(timing("F1"), /^\[F1 \d\d:\d\d:\d\d UTC\]\n$/);
assert.match(timing("document-retriever"), /^\[document-retriever \d\d:\d\d:\d\d UTC\]\n$/);
process.env.AUDIT_CLOCK_START = String(Date.UTC(2026, 0, 1, 0, 0, 0) / 1000);
process.env.AUDIT_TIME_LIMIT = "";
assert.match(timing("F1"), /^\[F1 \d\d:\d\d:\d\d UTC\]\n$/);
for (const limit of ["110m", "6600s", "6600"]) {
  process.env.AUDIT_TIME_LIMIT = limit;
  assert.match(timing("document-retriever"), /handoff 00:20:00 UTC/);
  assert.match(timing("F1"), /handoff 01:10:00 UTC/);
  assert.match(timing("reviewer"), /handoff 01:40:00 UTC/);
  assert.match(timing("main"), /handoff 01:50:00 UTC/);
}
process.env.AUDIT_TIME_LIMIT = "2h";
assert.match(timing("main"), /handoff 02:00:00 UTC/);
delete process.env.AUDIT_TIME_LIMIT;
process.env.AUDIT_SECONDS = "6600";
assert.match(timing("document-retriever"), /handoff 00:20:00 UTC/);
assert.match(timing("H6"), /handoff 01:10:00 UTC/);
for (const [k, v] of [["AUDIT_CLOCK_START", savedClock[0]], ["AUDIT_TIME_LIMIT", savedClock[1]], ["AUDIT_SECONDS", savedClock[2]]]) {
  if (v === undefined) delete process.env[k]; else process.env[k] = v;
}
const hooks={}, tools={}, providers={};
let enabled, aborted = false;
const all = ["task","wait","eval","bash","audit_shell","audit_board","fetch_official","playwright_official","read","write","web_search"];
const pi = {
  zod:{object:x=>x, string:()=>({optional:()=>"string"}), array:x=>({optional:()=>[x]})},
  registerProvider:(name,config)=>providers[name]=config,
  registerTool:t=>tools[t.name]=t, on:(name,f)=>hooks[name]=f,
  getActiveTools:()=>all, setActiveTools:x=>enabled=x, getThinkingLevel:()=>"high"
};
install(pi);
assert.deepEqual(Object.keys(providers), ["mistral"]);
assert.equal(providers.mistral.baseUrl, "https://api.mistral.ai/v1");
assert.equal(providers.mistral.apiKey, "MISTRAL_API_KEY");
assert.equal(providers.mistral.models[0].id, "mistral-5-nano");
assert.equal(tools.fetch_official.hidden, true);
assert.equal(tools.playwright_official.hidden, true);
const ctx = (id, model, agentName, promptText = shared) => {
  const [provider, name] = model.split("/");
  const resolved = agentName ?? (id === "Review" ? "reviewer" : "researcher");
  return {agent:{kind:id==="Main"?"main":"sub", id, name:resolved},
    model:{provider,id:name}, getSystemPrompt:()=>[promptText], abort:()=>aborted=true};
};
const lead = ctx("Main",astra,"main");
const call = (c,toolName,input={},toolCallId="swarm") => hooks.tool_call({toolName,input,toolCallId},c);
const assertSearch = (c, ok) => {
  const query = {query:"site:gov.uk statistics", limit:5};
  for (const choice of [{}, {provider:"auto"}, {provider:"brave"}]) {
    const decision = call(c, "web_search", {...query, ...choice});
    if (ok) assert.deepEqual(decision, {input:{...query, provider:"brave"}});
    else assert.equal(decision.block, true);
  }
  for (const override of [{provider:"hosted"}, {provider:"xai"}, {model:"web/hosted"}]) {
    assert.equal(call(c, "web_search", {...query, ...override}).block, true);
  }
};
await hooks.session_start({},lead);
assert.deepEqual(enabled,["task","audit_shell"]);
assertSearch(lead, false);
assert.throws(() => tools.fetch_official.execute("t",{url:"https://example.invalid"},undefined,undefined,lead), /unavailable/);
assert.throws(() => tools.playwright_official.execute("t",{url:"https://example.invalid"},undefined,undefined,lead), /unavailable/);
assert.throws(() => tools.audit_board.execute("t",{op:"list"},undefined,undefined,lead), /unavailable/);
assert.equal(hooks.before_provider_request({payload:{reasoning:{effort:"high"}}},lead),undefined);
// before_agent_start strips workstation info and tailors Coop note by role.
const samplePrompt = ["Header <workstation>host</workstation>\n⁂ Coop boilerplate"];
assert.equal(hooks.before_agent_start({systemPrompt:samplePrompt},lead).systemPrompt[0], "Header \n⁂ Coop boilerplate");
const retriever = ctx("Retrieve-1",deepseek,"document-retriever",retrieverPrompt);
const retStart = hooks.before_agent_start({systemPrompt:samplePrompt},retriever).systemPrompt[0];
assert.ok(!retStart.includes("<workstation>") && !retStart.includes("⁂ Coop") && retStart.includes("fetch_official"));
const resStart = hooks.before_agent_start({systemPrompt:samplePrompt},ctx("F1",astra)).systemPrompt[0];
assert.ok(!resStart.includes("⁂ Coop") && resStart.includes("audit_board") && resStart.includes("playwright_official"));
const revStart = hooks.before_agent_start({systemPrompt:samplePrompt},ctx("Review",deepseek)).systemPrompt[0];
assert.ok(!revStart.includes("⁂ Coop") && revStart.includes("Only audit_shell accesses files"));
// Intake dispatch checks: no early reviewer, no multi-task or nameless retriever.
assert.ok(call(lead,"task",{tasks:[{agent:"reviewer",name:"Review"}]},"early-rev").block);
assert.ok(call(lead,"task",{tasks:[{agent:"document-retriever",name:"R1"},{agent:"document-retriever",name:"R2"}]},"two-ret").block);
assert.ok(call(lead,"task",{tasks:[{agent:"document-retriever",task:"missing name"}]},"nameless-ret").block);
// Sequential document-retriever calls preserve Lead's task payload and route to deepseek:max.
const ret1 = {context:"Intake 1", tasks:[{name:"Retrieve-1", agent:"document-retriever", task:"Fetch official tables"}]};
assert.equal(call(lead,"task",ret1,"ret1"), undefined);
assert.ok(call(lead,"task",{tasks:[{name:"Retrieve-2",agent:"document-retriever",task:"Overlap"}]},"overlap-ret").block);
assert.ok(call(lead,"task",{tasks:[{agent:"researcher",task:"Overlap"}]},"overlap-res").block);
assert.ok(hooks.before_subagent_spawn({parentToolCallId:"ret1",itemIndex:0,agent:"document-retriever",spawnKey:"Wrong"},lead).block);
assert.deepEqual(hooks.before_subagent_spawn({
  parentToolCallId:"ret1",itemIndex:0,agent:"document-retriever",spawnKey:"Retrieve-1"
},lead),{model:deepseek+":max"});
await hooks.session_start({},retriever);
assert.deepEqual(enabled,["audit_shell","fetch_official","playwright_official","web_search"]);
assert.equal(hooks.before_subagent_spawn({parentToolCallId:"ret1",itemIndex:0,agent:"document-retriever",spawnKey:"Retrieve-1"},retriever).block,true);
for (const tool of all) assert.equal(!call(retriever,tool)?.block, enabled.includes(tool));
assertSearch(retriever, true);
assert.throws(() => tools.audit_board.execute("t",{op:"list"},undefined,undefined,retriever), /unavailable/);
hooks.tool_result({toolName:"task",toolCallId:"ret1",isError:false},lead);
const ret2 = {context:"Intake 2", tasks:[{name:"Retrieve-2", agent:"document-retriever", task:"Fetch missing annex"}]};
assert.equal(call(lead,"task",ret2,"ret2"), undefined);
assert.deepEqual(hooks.before_subagent_spawn({
  parentToolCallId:"ret2",itemIndex:0,agent:"document-retriever",spawnKey:"Retrieve-2"
},lead),{model:deepseek+":max"});
hooks.tool_result({toolName:"task",toolCallId:"ret2",isError:false},lead);
// Research batch standardises all 12 slots and blocks retrieval / review until it returns.
const batch = call(lead,"task",{tasks:[{agent:"researcher",task:"unexpected"}]}).input;
assert.equal(batch.tasks.length,12);
assert.ok(!JSON.stringify(batch).includes("unexpected"));
assert.ok(call(lead,"task",ret1,"ret-during-research").block);
assert.ok(call(lead,"task",{tasks:[{agent:"reviewer"}]},"early").block);
for (const [i,item] of batch.tasks.entries()) {
  assert.equal(item.name, (i < 6 ? "F" : "H") + (i % 6 + 1));
  const expected = models[i % 6];
  const effort = (i < 6 && expected === deepseek) || (i >= 6 && expected === nano) ? "max" : "high";
  const params={parentToolCallId:"swarm",itemIndex:i,agent:"researcher",spawnKey:item.name};
  assert.deepEqual(hooks.before_subagent_spawn(params,lead),{model:expected+":"+effort});
  const child = ctx(item.name, expected);
  await hooks.session_start({},child);
  assert.deepEqual(enabled,["audit_shell","audit_board","playwright_official","web_search"]);
  assert.equal(hooks.before_subagent_spawn(params,child).block,true);
  for (const tool of all) assert.equal(!call(child,tool)?.block,enabled.includes(tool));
  assertSearch(child, true);
  assert.throws(() => tools.fetch_official.execute("t",{url:"https://example.invalid"},undefined,undefined,child), /unavailable/);
}
hooks.tool_result({toolName:"task",toolCallId:"swarm",isError:false},lead);
assert.ok(call(lead,"task",ret1,"ret-after-research").block);
assert.ok(call(lead,"task",batch,"swarm2").block);
assert.equal(call(lead,"task",{tasks:[{agent:"reviewer"}]},"final").input.tasks.length,1);
assert.ok(call(lead,"task",batch,"swarm3").block);
assert.ok(call(lead,"task",ret1,"ret-during-review").block);
assert.deepEqual(hooks.before_subagent_spawn({
  parentToolCallId:"final",itemIndex:0,agent:"reviewer",spawnKey:"Review"
},lead),{model:deepseek+":high"});
const reviewer = ctx("Review",deepseek);
await hooks.session_start({},reviewer);
assert.deepEqual(enabled,["audit_shell"]);
for (const tool of all) assert.equal(!call(reviewer,tool)?.block,enabled.includes(tool));
assertSearch(reviewer, false);
assert.throws(() => tools.fetch_official.execute("t",{url:"https://example.invalid"},undefined,undefined,reviewer), /unavailable/);
assert.throws(() => tools.playwright_official.execute("t",{url:"https://example.invalid"},undefined,undefined,reviewer), /unavailable/);
assert.throws(() => tools.audit_board.execute("t",{op:"list"},undefined,undefined,reviewer), /unavailable/);
hooks.tool_result({toolName:"task",toolCallId:"final",isError:false},lead);
assert.ok(call(lead,"task",{tasks:[{agent:"reviewer"}]},"final2").block);
assert.ok(call(lead,"task",ret1,"ret-after-review").block);
assert.ok(!aborted);
// document-retriever requires max effort on every provider request.
process.env.AUDIT_EVENTS = join(temp, "retriever-effort.jsonl");
install({...pi, getThinkingLevel:()=>"max"});
aborted = false;
assert.equal(hooks.before_provider_request({payload:{reasoning_effort:"max"}},retriever), undefined);
assert.ok(!aborted);
hooks.before_provider_request({payload:{reasoning_effort:"high"}},retriever);
assert.ok(aborted);
assert.equal(readFileSync(process.env.AUDIT_EVENTS+".stop","utf8"),"effort-blocked");
process.env.AUDIT_EVENTS = join(temp, "retriever-level.jsonl");
install({...pi, getThinkingLevel:()=>"high"});
aborted = false;
hooks.before_provider_request({payload:{reasoning_effort:"max"}},retriever);
assert.ok(aborted);
assert.equal(readFileSync(process.env.AUDIT_EVENTS+".stop","utf8"),"effort-blocked");
// A later downgrade must abort even after the initial request was verified.
process.env.AUDIT_EVENTS = join(temp, "downgrade.jsonl");
install({...pi, getThinkingLevel:()=>"max"});
aborted = false;
const maxNano = ctx("H6",nano);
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
