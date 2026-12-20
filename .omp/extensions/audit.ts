// OMP 19.7.0. All roles, slot assignments, model routing and board actors are trusted.
import { execFile } from "node:child_process";
import { appendFileSync, readFileSync, existsSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const roster = JSON.parse(readFileSync(join(process.cwd(), "pipeline/roster.json"), "utf8"));
const slots = Object.values(roster.teams).flatMap(team => team.slots);

function role(ctx) {
  if (ctx.agent.kind === "main") return "main";
  if (ctx.agent.name === "reviewer" && ctx.agent.id === "Review") return "reviewer";
  if (ctx.agent.name === "researcher" && slots.includes(ctx.agent.id)) return ctx.agent.id;
}

function expected(name) {
  return roster.models[roster.roles[name]?.model];
}

function allowed(name) {
  if (name === "main") return ["audit_shell", "task"];
  if (name === "reviewer") return ["audit_shell"];
  return slots.includes(name) ? ["audit_shell", "audit_board"] : [];
}

function matches(ctx) {
  return expected(role(ctx)) === ctx.model?.provider + "/" + ctx.model?.id;
}

function record(ctx, event, more = {}) {
  // No source contents, commands, request payloads or credentials in telemetry.
  if (!process.env.AUDIT_EVENTS) return;
  const row = {utc: new Date().toISOString(), role: role(ctx) ?? "unknown", id: ctx.agent.id,
    parent: ctx.agent.parentId, provider: ctx.model?.provider, model: ctx.model?.id, event, ...more};
  appendFileSync(process.env.AUDIT_EVENTS, JSON.stringify(row) + "\n", {mode: 0o600});
}

function timing(name) {
  const start = Number(process.env.AUDIT_CLOCK_START) * 1000;
  const total = Number(process.env.AUDIT_SECONDS) * 1000;
  if (!start || !total) return "[" + name + "]\n";
  const now = Date.now();
  const at = t => new Date(t).toISOString().slice(11, 19);
  const target = start + total * (slots.includes(name) ? 7/11 : name === "reviewer" ? 10/11 : 1);
  const left = Math.floor((target - now) / 1000);
  return "[" + name + " " + at(now) + " UTC | handoff " + at(target) + " UTC | " +
    (left <= 0 ? "overdue, save partial work and finish immediately" : left + "s to handoff") + "]\n";
}

function invoke(ctx, tool, value, signal) {
  const name = role(ctx);
  if (!matches(ctx) || !allowed(name).includes(tool)) throw new Error("Tool unavailable for this role");
  const env = {PATH: "/usr/bin:/bin", LANG: "C.UTF-8", AUDIT_CONTENT_DIR: process.env.AUDIT_CONTENT_DIR};
  const args = tool === "audit_board"
    ? ["-I", join(ctx.cwd, "pipeline/board.py"), name, JSON.stringify(value)]
    : ["-I", join(ctx.cwd, "pipeline/workspace.py"), name, "shell", value];
  return new Promise(resolve => {
    execFile("/usr/bin/python3", args, {env, signal, timeout: 125000, maxBuffer: 1024 * 1024,
      killSignal: "SIGKILL", encoding: "utf8"}, (err, stdout, stderr) => {
      record(ctx, "result", {tool, success: !err});
      const text = [stdout, stderr].filter(Boolean).join("\n");
      const prefix = err ? "Failed (" + (err.code ?? err.signal ?? "interrupted") + ")\n" : "";
      const body = text.length > 16000 ? text.slice(0,14500) + "\n[truncated]\n" + text.slice(-1400) : text;
      resolve({content: [{type: "text", text: timing(name) + prefix + (body || "(no output)")}],
        details: {success: !err}, isError: !!err});
    });
  });
}

// These are the only two batches. Standardise assignments independently of Lead phrasing.
const research = {
  context: "Your team of six shares one empty board and the same frozen evidence. Follow RULES.md.",
  tasks: slots.map(name => ({name, agent: "researcher",
    task: "Take part as " + name + ". Read the brief and catalogue. Choose your own checks with the board, file evidence and complete your handoff.",
    solutionSpace: "Open choice of questions, methods, evidence, priorities and peer follow-ups within the brief."})),
};
const review = {
  context: "The single research batch has returned. Audit only the frozen inputs and submissions.",
  tasks: [{name: "Review", agent: "reviewer",
    task: "Reconcile /foxtrot and /hotel. Check both boards and all twelve handoffs against /brief/README.md. Follow the Reviewer instructions including the final receipt check.",
    solutionSpace: "Select important claims and passes to test independently. Record limitations."}],
};

export function exhausted(message) {
  if (message.stopReason !== "error") return false;
  const reason = [message.errorMessage, message.errorClassificationMessage].join(" ");
  return message.errorStatus === 402 || Boolean(message.errorId & 0x00080000) ||
    /insufficient[ _-]*(balance|credit|quota)|usage[ _-]*limit|quota[ _-]*(exceeded|exhausted)|out of (tokens|credits)|payment required|credit balance is too low|exceeded your current quota/i.test(reason);
}

export default function audit(pi) {
  // OMP 19.7.0 predates Nano. Register the Studio key only when it is set.
  const hasKey = Boolean(process.env.MISTRAL_API_KEY?.trim());
  if (hasKey) pi.registerProvider("mistral", roster.mistral);
  const z = pi.zod;
  const stop = process.env.AUDIT_EVENTS && process.env.AUDIT_EVENTS + ".stop";
  const stopped = () => stop && existsSync(stop);
  const route = new Map();
  let dispatch = 0;
  let researchReturned = false;
  let checked = false;
  function halt(ctx, reason) {
    record(ctx, reason);
    if (stop && !stopped()) writeFileSync(stop, reason, {mode: 0o600});
    ctx.abort();
  }
  pi.registerTool({
    name: "audit_shell", label: "Audit workspace", loadMode: "essential",
    description: "Offline Bash in /work. Read /brief/README.md and /sources/catalogue/index.md. Research submissions are read-only. Write your own files with heredocs. No background jobs.",
    parameters: z.object({command: z.string()}),
    execute: (_id, args, signal, _update, ctx) => invoke(ctx, "audit_shell", args.command, signal),
  });
  pi.registerTool({
    name: "audit_board", label: "Swarm board", loadMode: "essential",
    description: "Researchers only. op is list, claim, offer, note, release, done or blocked. Optional key for list, otherwise required. Use a lowercase slug. Provide one-line text up to 360 characters. Claim a new key with a topic or take an open offer. Close after saving /work/outcomes/<key>.md.",
    parameters: z.object({op: z.string(), key: z.string().optional(), text: z.string().optional()}),
    execute: (_id, args, signal, _update, ctx) => invoke(ctx, "audit_board", args, signal),
  });
  pi.on("session_start", async (_event, ctx) => {
    const names = allowed(role(ctx));
    await pi.setActiveTools(pi.getActiveTools().filter(name => names.includes(name)));
    record(ctx, "start", {tools: pi.getActiveTools(), skillCount: ctx.skills?.length});
  });
  pi.on("before_agent_start", (event, ctx) => {
    // Drop OMP's generic child instructions about host paths and background tools.
    const systemPrompt = event.systemPrompt.map(part => {
      const clean = part.replace(/<workstation>[\s\S]*?<\/workstation>/g, "");
      if (ctx.agent.kind === "main" || !clean.includes("⁂ Coop")) return clean;
      return clean.split("⁂ Coop")[0] +
        "Only audit_shell accesses files. It starts in /work. Complete your files before your final text, which goes to the Lead.";
    });
    return {systemPrompt};
  });
  pi.on("before_provider_request", (event, ctx) => {
    if (stopped()) { ctx.abort(); return {}; }
    if (!hasKey) { halt(ctx, "setup-blocked"); return {}; }
    if (!matches(ctx)) { halt(ctx, "provider-blocked"); return {}; }
    const level = pi.getThinkingLevel();
    const wire = event.payload?.reasoning?.effort ?? event.payload?.reasoning_effort;
    const effort = roster.roles[role(ctx)].effort;
    if (level !== effort || wire !== effort) {
      halt(ctx, "effort-blocked");
      return {};
    }
    if (checked) return;
    const prompt = ctx.getSystemPrompt().join("\n");
    const peer = slots.includes(role(ctx));
    const accurate = !/research.assistant|foxtrot-research|hotel-research|delegate early|document-retriever/i.test(prompt)
      && (!peer || (prompt.includes("one of six equal researchers") && prompt.includes("audit_board")
        && prompt.includes("cannot delegate") && prompt.includes("handoff.md")));
    record(ctx, "prompt", {accurate, level, wire});
    if (!accurate) { halt(ctx, "setup-blocked"); return {}; }
    checked = true;
  });
  pi.on("message_end", ({message}, ctx) => {
    if (message.role !== "assistant") return;
    const usage = {};
    for (const field of ["input","cacheRead","cacheWrite","output","totalTokens","reasoningTokens"]) {
      const count = message.usage?.[field];
      if (Number.isSafeInteger(count) && count >= 0) usage[field] = count;
    }
    record(ctx, "usage", {usage, stopReason: message.stopReason, actualModel: message.model,
      actualProvider: message.provider, level: pi.getThinkingLevel()});
    if (exhausted(message)) halt(ctx, "quota-exhausted");
    else if (message.stopReason === "error" && [401, 403].includes(message.errorStatus)) halt(ctx, "setup-blocked");
    else if (message.stopReason !== "error" && message.provider && message.model &&
      expected(role(ctx)) !== message.provider + "/" + message.model) halt(ctx, "provider-blocked");
  });
  pi.on("tool_call", (event, ctx) => {
    const name = role(ctx);
    if (stopped() || !matches(ctx) || !allowed(name).includes(event.toolName)) {
      record(ctx, "denied", {tool: event.toolName});
      return {block: true, reason: "Tool unavailable. Follow the workflow for your role."};
    }
    record(ctx, "tool", {tool: event.toolName});
    if (event.toolName !== "task") return;
    const batch = [research, review][dispatch];
    if (dispatch === 1 && !researchReturned) {
      return {block: true, reason: "Both groups must return before review."};
    }
    if (!batch || !event.input.tasks?.length || event.input.tasks.some(item => item.agent !== batch.tasks[0].agent)) {
      record(ctx, "blocked");
      return {block: true, reason: batch ? "Only the next scheduled batch is allowed." : "No more dispatches."};
    }
    route.set(event.toolCallId, batch);
    record(ctx, "batch-start", {batch: batch === research ? "research" : "review"});
    dispatch++;
    return {input: batch};
  });
  pi.on("tool_result", (event, ctx) => {
    const batch = route.get(event.toolCallId);
    if (event.toolName !== "task" || !batch) return;
    record(ctx, "batch-end", {batch: batch === research ? "research" : "review", success: !event.isError});
    if (batch === research) researchReturned = true;
    route.delete(event.toolCallId);
  });
  pi.on("before_subagent_spawn", (event, ctx) => {
    const item = route.get(event.parentToolCallId)?.tasks[event.itemIndex];
    if (stopped() || role(ctx) !== "main" || !matches(ctx) || !item || item.agent !== event.agent ||
        event.spawnKey !== item.name) {
      record(ctx, "blocked", {child: event.agent});
      return {block: true, reason: "Only the scheduled researchers and review are available."};
    }
    const name = item.agent === "reviewer" ? "reviewer" : item.name;
    record(ctx, "delegate", {child: name});
    return {model: expected(name) + ":" + roster.roles[name].effort};
  });
}
