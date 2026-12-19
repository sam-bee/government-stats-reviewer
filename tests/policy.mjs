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
assert.match(config, /maxConcurrency: 6/);
assert.match(config, /peerMessaging: false/);
assert.deepEqual(readdirSync(".omp/agents").sort(), ["researcher.md", "reviewer.md"]);
const shared = ["RULES.md", ".omp/SYSTEM_TEMPLATE.md", ".omp/AGENTS.md", ".omp/agents/researcher.md",
  ".omp/agents/reviewer.md"].map(f => readFileSync(f, "utf8")).join("\n");
assert.doesNotMatch(shared, /research.assistant|alpha|charlie|astra|deepseek|mistral|gpt-6|retriever|two teams/i);
assert.equal((shared.match(/thinkingLevel: high/g) ?? []).length, 2);
const astra = "openai-codex/gpt-6.3-astra";
const deepseek = "deepseek/deepseek-flash";
const nano = "mistral/mistral-5-nano";
const researchers = {
  astra: Array(6).fill(astra),
  deepseek: Array(6).fill(deepseek),
  mixed: [astra, deepseek, astra, deepseek, astra, deepseek],
  trio: [astra, deepseek, nano, astra, deepseek, nano],
};
process.env.MISTRAL_API_KEY = "fixture-only";
for (const [arm, models] of Object.entries(researchers)) {
  process.env.AUDIT_ARM = arm;
  process.env.AUDIT_EVENTS = join(temp,arm + ".jsonl");
  const {default:install, exhausted} = await import("data:text/javascript;base64," +
    Buffer.from(source).toString("base64") + "#" + arm);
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
  assert.deepEqual(Object.keys(providers),arm==="trio"?["mistral"]:[]);
  if (arm==="trio") {
    assert.equal(providers.mistral.baseUrl, "https://api.mistral.ai/v1");
    assert.equal(providers.mistral.apiKey, "MISTRAL_API_KEY");
    assert.equal(providers.mistral.models[0].id, "mistral-5-nano");
  }
  const ctx = (id, model) => {
    const [provider, name] = model.split("/");
    return {agent:{kind:id==="Main"?"main":"sub", id, name:id==="Review"?"reviewer":"researcher"},
      model:{provider,id:name}, getSystemPrompt:()=>[shared], abort:()=>aborted=true};
  };
  const lead = ctx("Main",arm === "deepseek" ? deepseek : astra);
  const call = (c,toolName,input={},toolCallId="swarm") => hooks.tool_call({toolName,input,toolCallId},c);
  await hooks.session_start({},lead);
  assert.deepEqual(enabled,["task","audit_shell"]);
  assert.equal(hooks.before_provider_request({},lead),undefined);
  const batch = call(lead,"task",{tasks:[{agent:"researcher",task:"unexpected"}]}).input;
  assert.equal(batch.tasks.length,6);
  assert.ok(!JSON.stringify(batch).includes("unexpected"));
  for (const [i,item] of batch.tasks.entries()) {
    const expected = models[i];
    const params={parentToolCallId:"swarm",itemIndex:i,agent:"researcher",spawnKey:item.name};
    assert.deepEqual(hooks.before_subagent_spawn(params,lead),{model:expected+":high"});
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
  const reviewModel = arm==="astra"?astra:deepseek;
  assert.deepEqual(hooks.before_subagent_spawn({
    parentToolCallId:"final",itemIndex:0,agent:"reviewer",spawnKey:"Review"
  },lead),{model:reviewModel+":high"});
  const reviewer = ctx("Review",reviewModel);
  await hooks.session_start({},reviewer);
  assert.deepEqual(enabled,["audit_shell"]);
  assert.ok(!aborted);
  for (const status of arm==="trio" ? [402,401,403] : [402]) {
    const failed = arm==="trio" ? ctx("R3",nano) : reviewer;
    process.env.AUDIT_EVENTS = join(temp, arm + "-" + status + ".jsonl");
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
  console.log(arm, "passed role routing, permissions and quota stop");
}
