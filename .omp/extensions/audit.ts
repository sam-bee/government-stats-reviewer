// OMP 19.7.0. All roles, slot assignments, model routing and board actors are trusted.
import { execFile } from "node:child_process";
import { appendFileSync, readFileSync, existsSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const roster = JSON.parse(readFileSync(join(process.cwd(), "pipeline/roster.json"), "utf8"));
const slots = Object.values(roster.teams).flatMap(team => team.slots);

function role(ctx) {
  if (ctx.agent.kind === "main") return "main";
  if (ctx.agent.name === "document-retriever") return "document-retriever";
  if (ctx.agent.name === "reviewer" && ctx.agent.id === "Review") return "reviewer";
  if (ctx.agent.name === "researcher" && slots.includes(ctx.agent.id)) return ctx.agent.id;
}

function expected(name) {
  return roster.models[roster.roles[name]?.model];
}

function allowed(name) {
  if (name === "main") return ["audit_shell", "task"];
  if (name === "document-retriever") return ["audit_shell", "fetch_official", "playwright_official", "web_search"];
  if (name === "reviewer") return ["audit_shell"];
  return slots.includes(name) ? ["audit_shell", "audit_board", "playwright_official", "web_search"] : [];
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

export function timing(name) {
  const now = Date.now();
  const at = t => new Date(t).toISOString().slice(11, 19);
  const start = Number(process.env.AUDIT_CLOCK_START) * 1000;
  const match = process.env.AUDIT_TIME_LIMIT?.trim().match(/^(\d+(?:\.\d+)?)([smh]?)$/);
  const totalMs = match
    ? Number(match[1]) * ({s: 1, m: 60, h: 3600}[match[2]] ?? 1) * 1000
    : Number(process.env.AUDIT_SECONDS) * 1000;
  if (!(start > 0) || !(totalMs > 0) || !Number.isFinite(new Date(start + totalMs).getTime())) {
    return "[" + name + " " + at(now) + " UTC]\n";
  }
  const fraction = name === "document-retriever" ? 2/11
    : slots.includes(name) ? 7/11
    : name === "reviewer" ? 10/11 : 1;
  const target = start + totalMs * fraction;
  const left = Math.floor((target - now) / 1000);
  return "[" + name + " " + at(now) + " UTC | handoff " + at(target) + " UTC | " +
    (left <= 0 ? "overdue, save partial work and finish immediately" : left + "s to handoff") + "]\n";
}

function invoke(ctx, tool, value, signal) {
  const name = role(ctx);
  if (!matches(ctx) || !allowed(name).includes(tool)) throw new Error("Tool unavailable for this role");
  const browser = tool === "playwright_official";
  if (browser && (!existsSync("/opt/google/chrome/chrome") || !existsSync("/usr/local/bin/playwright-cli"))) {
    record(ctx, "result", {tool, success: false});
    return Promise.resolve({
      content: [{type: "text", text: "Playwright inspection failed. Playwright CLI or Chrome unavailable"}],
      details: {success: false}, isError: true,
    });
  }
  const env = {PATH: "/usr/bin:/bin", LANG: "C.UTF-8"};
  if (process.env.AUDIT_CONTENT_DIR) env.AUDIT_CONTENT_DIR = process.env.AUDIT_CONTENT_DIR;
  let cmd = "/usr/bin/python3";
  let args;
  const opts = {
    env, signal, timeout: 125000, maxBuffer: browser ? Infinity : 1024 * 1024,
    killSignal: "SIGKILL", encoding: "utf8",
  };
  if (tool === "audit_board") {
    args = ["-Es", join(ctx.cwd, "pipeline/board.py"), name, JSON.stringify(value)];
  } else if (tool === "audit_shell") {
    args = ["-Es", join(ctx.cwd, "pipeline/workspace.py"), name, "shell", value];
  } else if (tool === "fetch_official") {
    const contentDir = process.env.AUDIT_CONTENT_DIR || join(ctx.cwd, "..", roster.defaultContent);
    opts.cwd = join(contentDir, "01-raw-official-documents");
    args = ["-Es", join(ctx.cwd, "pipeline/audit_fetch.py"), value];
  } else if (browser) {
    cmd = "/usr/bin/bwrap";
    args = [
      "--die-with-parent", "--unshare-all", "--share-net", "--new-session", "--clearenv",
      "--ro-bind", "/usr", "/usr",
      "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
      "--ro-bind", "/etc/resolv.conf", "/etc/resolv.conf",
      "--ro-bind", "/etc/ssl/certs", "/etc/ssl/certs",
      "--ro-bind", "/etc/nsswitch.conf", "/etc/nsswitch.conf",
      "--ro-bind", "/etc/hosts", "/etc/hosts",
      "--ro-bind", "/opt/google/chrome", "/chrome",
      "--ro-bind", join(ctx.cwd, "pipeline/snapshot.cjs"), "/snapshot.cjs",
      "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
      "--setenv", "HOME", "/tmp", "--setenv", "LANG", "C.UTF-8", "--setenv", "PATH", "/usr/bin:/bin",
      "--chdir", "/tmp", "--", "/usr/bin/prlimit", "--core=0", "--",
      "/usr/bin/node", "/snapshot.cjs", value,
    ];
  } else {
    throw new Error("Tool unavailable for this role");
  }
  const stamped = tool === "audit_shell" || tool === "audit_board";
  return new Promise(resolve => {
    execFile(cmd, args, opts, (err, stdout, stderr) => {
      record(ctx, "result", {tool, success: !err});
      const text = [stdout, stderr].filter(Boolean).join("\n");
      const prefix = err ? "Failed (" + (err.code ?? err.signal ?? "interrupted") + ")\n" : "";
      const body = !browser && text.length > 16000 ? text.slice(0, 14500) + "\n[truncated]\n" + text.slice(-1400) : text;
      resolve({content: [{type: "text", text: (stamped ? timing(name) : "") + prefix + (body || "(no output)")}],
        details: {success: !err}, isError: !!err});
    });
  });
}

// Standardise the single research and review batches independently of Lead phrasing.
const research = {
  context: "Your team of six shares one empty board and the shared brief and official evidence. Follow RULES.md.",
  tasks: slots.map(name => ({name, agent: "researcher",
    task: "Take part as " + name + ". Read the brief and catalogue. Choose your own checks with the board, file evidence and complete your handoff.",
    solutionSpace: "Open choice of questions, methods, evidence, priorities and peer follow-ups within the brief."})),
};
const review = {
  context: "The single research batch has returned. Audit only the brief, sources and submissions.",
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
  let phase = "intake";
  let checked = false;
  function halt(ctx, reason) {
    record(ctx, reason);
    if (stop && !stopped()) writeFileSync(stop, reason, {mode: 0o600});
    ctx.abort();
  }
  pi.registerTool({
    name: "audit_shell", label: "Audit workspace", loadMode: "essential",
    description: "Offline Bash in /work. Read /RULES.md, /brief and /sources. Write your own files with heredocs. Each call has a fresh /tmp. No background jobs.",
    parameters: z.object({command: z.string()}),
    execute: (_id, args, signal, _update, ctx) => invoke(ctx, "audit_shell", args.command, signal),
  });
  pi.registerTool({
    name: "audit_board", label: "Swarm board", loadMode: "essential",
    description: "Researchers only. op is list, claim, offer, note, release, done or blocked. Optional key for list, otherwise required. Use a lowercase slug. Provide one-line text up to 360 characters. Claim a new key with a topic or take an open offer. Close after saving /work/outcomes/<key>.md.",
    parameters: z.object({op: z.string(), key: z.string().optional(), text: z.string().optional()}),
    execute: (_id, args, signal, _update, ctx) => invoke(ctx, "audit_board", args, signal),
  });
  pi.registerTool({
    name: "fetch_official", label: "Retrieve official publication", loadMode: "essential", hidden: true,
    description: "Retriever only. Save an official publication from a public HTTPS URL to /sources. The receipt records the requested and final URLs, path, time, byte count and SHA-256.",
    parameters: z.object({url: z.string()}),
    execute: (_id, args, signal, _update, ctx) => invoke(ctx, "fetch_official", args.url, signal),
  });
  pi.registerTool({
    name: "playwright_official", label: "Inspect official page", loadMode: "essential", hidden: true,
    description: "Retriever and researchers. Render a public HTTPS page in a fresh Playwright browser. Omit steps for a snapshot. Use exact button or tab names, or a dropdown name and option label. Retriever uses fetch_official to preserve originals.",
    parameters: z.object({url: z.string(), steps: z.array(z.object({
      name: z.string(), option: z.string().optional(),
    })).optional()}),
    execute: (_id, args, signal, _update, ctx) => invoke(ctx, "playwright_official", JSON.stringify(args), signal),
  });
  pi.on("session_start", async (_event, ctx) => {
    const names = allowed(role(ctx));
    await pi.setActiveTools(pi.getActiveTools().filter(name => names.includes(name)));
    record(ctx, "start", {tools: pi.getActiveTools(), skillCount: ctx.skills?.length});
  });
  pi.on("before_agent_start", (event, ctx) => {
    // Drop OMP's generic child instructions about host paths and background tools.
    const name = role(ctx);
    const note = name === "document-retriever"
      ? "Use audit_shell for local files in /work, and fetch_official, playwright_official and web_search for official sources. Complete your files before your final text, which goes to the Lead."
      : slots.includes(name)
      ? "Use audit_shell for local files in /work, audit_board for the team board, and playwright_official and web_search for official pages. Complete your files before your final text, which goes to the Lead."
      : "Only audit_shell accesses files. It starts in /work. Complete your files before your final text, which goes to the Lead.";
    const systemPrompt = event.systemPrompt.map(part => {
      const clean = part.replace(/<workstation>[\s\S]*?<\/workstation>/g, "");
      if (ctx.agent.kind === "main" || !clean.includes("⁂ Coop")) return clean;
      return clean.split("⁂ Coop")[0] + note;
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
    const accurate = !/research.assistant|foxtrot-research|hotel-research|delegate early/i.test(prompt)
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
    if (event.toolName === "web_search") {
      if (event.input?.model !== undefined || ![undefined, "auto", "brave"].includes(event.input?.provider)) {
        record(ctx, "denied", {tool: event.toolName});
        return {block: true, reason: "Only Brave search is allowed. Omit model and provider."};
      }
      record(ctx, "tool", {tool: event.toolName});
      return {input: {...event.input, provider: "brave"}};
    }
    record(ctx, "tool", {tool: event.toolName});
    if (event.toolName !== "task") return;
    if (route.size > 0) {
      record(ctx, "blocked");
      return {block: true, reason: "Wait for the active task batch to finish before starting another."};
    }
    const tasks = Array.isArray(event.input?.tasks) ? event.input.tasks : [];
    if (phase === "intake") {
      if (tasks.length === 1 && tasks[0]?.agent === "document-retriever" &&
          typeof tasks[0]?.name === "string" && tasks[0].name.trim()) {
        route.set(event.toolCallId, {batchName: "retrieval", tasks: [tasks[0]]});
        record(ctx, "batch-start", {batch: "retrieval"});
        return undefined;
      }
      if (tasks.length && tasks.every(item => item?.agent === "researcher")) {
        phase = "researching";
        route.set(event.toolCallId, {batchName: "research", tasks: research.tasks});
        record(ctx, "batch-start", {batch: "research"});
        return {input: research};
      }
      record(ctx, "blocked");
      return {block: true, reason: "During intake, dispatch one document-retriever or the research batch."};
    }
    if (phase === "researched") {
      if (tasks.length && tasks.every(item => item?.agent === "reviewer")) {
        phase = "reviewing";
        route.set(event.toolCallId, {batchName: "review", tasks: review.tasks});
        record(ctx, "batch-start", {batch: "review"});
        return {input: review};
      }
      record(ctx, "blocked");
      return {block: true, reason: "Only the reviewer batch is allowed after research."};
    }
    record(ctx, "blocked");
    return {block: true, reason: "No more dispatches."};
  });
  pi.on("tool_result", (event, ctx) => {
    const entry = route.get(event.toolCallId);
    if (event.toolName !== "task" || !entry) return;
    record(ctx, "batch-end", {batch: entry.batchName, success: !event.isError});
    if (entry.batchName === "research") phase = "researched";
    if (entry.batchName === "review") phase = "done";
    route.delete(event.toolCallId);
  });
  pi.on("before_subagent_spawn", (event, ctx) => {
    const item = route.get(event.parentToolCallId)?.tasks[event.itemIndex];
    if (stopped() || role(ctx) !== "main" || !matches(ctx) || !item || item.agent !== event.agent ||
        event.spawnKey !== item.name) {
      record(ctx, "blocked", {child: event.agent});
      return {block: true, reason: "Only the scheduled retriever, researchers and review are available."};
    }
    const name = item.agent === "researcher" ? item.name : item.agent;
    record(ctx, "delegate", {child: name});
    return {model: expected(name) + ":" + roster.roles[name].effort};
  });
}
