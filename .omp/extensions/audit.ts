// OMP 19.7.0. The application supplies the role. No role or mount options come from the model.
import { execFile } from "node:child_process";
import { appendFileSync, readFileSync } from "node:fs";
import { join } from "node:path";

// ./run starts OMP in the trusted checkout. Keep the roster out of the agents' mounts.
const roster = JSON.parse(readFileSync(join(process.cwd(), "pipeline/roster.json"), "utf8"));
const roles = new Map(["main", "document-retriever", "reviewer"].map(name => [name, roster[name]]));
const lead = ["document-retriever", "reviewer"];
const children = new Map([["main", lead]]);
for (const [alias, team] of Object.entries(roster.teams)) {
  const researcher = alias + "-researcher";
  const assistant = alias + "-research-assistant";
  roles.set(researcher, team);
  roles.set(assistant, team);
  lead.push(researcher);
  children.set(researcher, [assistant]);
}

function role(ctx) {
  if (ctx.agent.kind === "main") return "main";
  return ctx.agent.name === "main" ? undefined : ctx.agent.name;
}

function mismatch(ctx) {
  const profile = roles.get(role(ctx));
  if (!profile || profile.model !== ctx.model?.provider + "/" + ctx.model?.id) return "provider-blocked";
  if (profile.skills === false && ctx.skills?.length !== 0) return "skills-blocked";
}

function allowed(ctx) {
  const name = role(ctx);
  if (!roles.has(name)) return [];
  const tools = ["audit_shell"];
  if (children.has(name)) tools.push("task", "wait");
  if (name !== "main" && name !== "reviewer") tools.push("web_search");
  if (name === "document-retriever") tools.push("fetch_official", "playwright_official");
  return tools;
}

function record(ctx, event, more = {}) {
  // Local operational record. No prompts, file contents, credentials or shell commands.
  if (!process.env.AUDIT_EVENTS) return;
  const row = { utc: new Date().toISOString(), role: role(ctx), id: ctx.agent.id,
    parent: ctx.agent.parentId, provider: ctx.model?.provider, model: ctx.model?.id, event, ...more };
  appendFileSync(process.env.AUDIT_EVENTS, JSON.stringify(row) + "\n", {mode: 0o600});
}

function permission(ctx, tool, input) {
  if (!allowed(ctx).includes(tool)) return "Tool unavailable for this role. Use audit_shell for files.";
  if (mismatch(ctx)) return "Unexpected role configuration. Report blocked work to the Lead.";
  if (tool === "web_search" && (input?.model !== undefined ||
      ![undefined, "auto", "brave"].includes(input?.provider))) {
    return "Only Brave search is allowed. Omit model and provider.";
  }
}

// Relative targets for a capped audit. The CLI owns the one real deadline.
// Use the same launch timestamp in every session, including nested delegates.
function timing() {
  const start = Number(process.env.AUDIT_CLOCK_START) * 1000;
  const match = process.env.AUDIT_TIME_LIMIT?.trim().match(/^(\d+(?:\.\d+)?)([smh]?)$/);
  if (!match || !start) return "";
  const duration = Number(match[1]) * ({s: 1, m: 60, h: 3600}[match[2]] ?? 1) * 1000;
  if (!duration || !Number.isFinite(new Date(start + duration).getTime())) return "";
  const stamp = ms => new Date(ms).toISOString().slice(11, 19);
  const at = fraction => stamp(start + fraction * duration);
  const left = Math.max(0, Math.floor((start + duration - Date.now()) / 1000));
  return "[Audit timing UTC " + stamp(Date.now()) + ", " + left + "s left overall. " +
    "Targets: sources " + at(.15) + ", first assistants " + at(.38) + ", drafts " + at(.5) +
    ", tidy assistants " + at(.65) + ", finals " + at(.75) + ", review " + at(.93) +
    ", hard stop " + at(1) + ". If behind, save gaps now and hand off.]\n";
}

function invoke(ctx, tool, value, signal) {
  const denial = permission(ctx, tool);
  if (denial) throw new Error(denial);
  const env = { PATH: "/usr/bin:/bin", LANG: "C.UTF-8" };
  if (process.env.AUDIT_CONTENT_DIR) env.AUDIT_CONTENT_DIR = process.env.AUDIT_CONTENT_DIR;
  const action = {audit_shell:"shell", fetch_official:"fetch", playwright_official:"playwright"}[tool];
  const args = ["-I", join(ctx.cwd, "pipeline/workspace.py"), role(ctx), action, value];
  const browser = tool === "playwright_official";
  const limits = browser ? {maxBuffer: Infinity} : {timeout: 125000, maxBuffer: 1024 * 1024};
  return new Promise(resolve => {
    execFile("/usr/bin/python3", args, {env, signal, ...limits,
      killSignal: "SIGKILL", encoding: "utf8"}, (err, stdout, stderr) => {
      record(ctx, "result", {tool, success: !err});
      const text = [stdout, stderr].filter(Boolean).join("\n");
      const prefix = err ? "Failed (" + (err.code ?? err.signal ?? "interrupted") + ")\n" : "";
      const body = !browser && text.length > 16000 ? text.slice(0, 14500) + "\n[truncated]\n" + text.slice(-1400) : text;
      resolve({content: [{type: "text", text: (tool === "audit_shell" ? timing() : "") + prefix + (body || "(no output)")}],
        details: {success: !err}, isError: !!err});
    });
  });
}

export default function audit(pi) {
  const z = pi.zod;
  pi.registerTool({
    name: "audit_shell", label: "Audit workspace", loadMode: "essential",
    description: "Run Bash in the role's offline Linux workspace (/work). Read with cat, ls or rg. Write files with cat heredocs. Use python for scripts. Read /RULES.md, /brief and /sources. Each invocation gets fresh /tmp.",
    parameters: z.object({command: z.string()}),
    execute: (_id, args, signal, _update, ctx) => invoke(ctx, "audit_shell", args.command, signal),
  });
  pi.registerTool({
    name: "fetch_official", label: "Retrieve official publication", loadMode: "essential", hidden: true,
    description: "Retriever only. Save an official publication from a public HTTPS URL to /sources. The receipt records the requested and final URLs, path, time, byte count and SHA-256.",
    parameters: z.object({url: z.string()}),
    execute: (_id, args, signal, _update, ctx) => invoke(ctx, "fetch_official", args.url, signal),
  });
  pi.registerTool({
    name: "playwright_official", label: "Inspect official page", loadMode: "essential", hidden: true,
    description: "Retriever only. Render a public HTTPS page in a fresh Playwright browser. Omit steps for a snapshot. Use exact button or tab names, or a dropdown name and option label. Use fetch_official to preserve originals.",
    parameters: z.object({url: z.string(), steps: z.array(z.object({
      name: z.string(), option: z.string().optional(),
    })).optional()}),
    execute: (_id, args, signal, _update, ctx) => invoke(ctx, "playwright_official", JSON.stringify(args), signal),
  });
  pi.on("session_start", async (_event, ctx) => {
    const names = allowed(ctx);
    await pi.setActiveTools(pi.getActiveTools().filter(name => names.includes(name)));
    record(ctx, "start", {tools: pi.getActiveTools(), skillCount: ctx.skills?.length});
  });
  // Record one usage row per assistant response. Streaming updates repeat partial counts.
  pi.on("message_end", ({message}, ctx) => {
    if (message.role !== "assistant") return;
    const usage = {};
    for (const field of ["input", "cacheRead", "cacheWrite", "output", "totalTokens", "reasoningTokens"]) {
      const count = message.usage?.[field];
      if (Number.isSafeInteger(count) && count >= 0) usage[field] = count;
    }
    record(ctx, "usage", {usage});
  });
  // OMP can resolve an unavailable profile to its parent's model at initial dispatch.
  pi.on("before_provider_request", (_event, ctx) => {
    const issue = mismatch(ctx);
    if (issue) {
      record(ctx, issue);
      ctx.abort();
      return {};
    }
  });
  pi.on("tool_call", (event, ctx) => {
    const reason = permission(ctx, event.toolName, event.input);
    record(ctx, reason ? "denied" : "tool", {tool: event.toolName});
    if (reason) return {block: true, reason};
    // OMP routes certain site-specific searches outside the web chain unless pinned.
    if (event.toolName === "web_search") return {input: {...event.input, provider: "brave"}};
  });
  pi.on("before_subagent_spawn", (event, ctx) => {
    const ok = !mismatch(ctx) && children.get(role(ctx))?.includes(event.agent);
    record(ctx, ok ? "delegate" : "blocked", {child: event.agent});
    if (!ok) return {block: true, reason: "Choose an assigned specialist for your role."};
  });
}
