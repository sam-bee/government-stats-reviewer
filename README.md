# Public Data Research Harness

Give the Lead a public statistics question. It commissions a source collection, checks the coverage,
runs two research teams in separate workspaces, sends each back to check its gaps and commissions a comparison.
The output is a set of testable claims for human review. No step publishes a finding.

## Setup

This Linux harness targets [Oh My Pi 19.7.0](https://github.com/can1357/oh-my-pi/tree/v19.7.0)
and Python 3.14. Install Bubblewrap, Python venv support, Poppler utilities, ripgrep, unzip and jq.
Use a trusted checkout on a machine where unprivileged Bubblewrap works.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r pipeline/requirements.txt
./run
```

Authenticate OpenAI Codex and DeepSeek locally in OMP. The Lead uses Astra.
The Retriever and Reviewer use DeepSeek Flash. The Retriever, researchers and their assistants can
search Brave using a local OMP credential or `BRAVE_API_KEY` in the ignored harness-root `.env`. No key ID
is needed. Restrict that file to its owner. Only the Retriever can add official documents. Direct downloads
work without a search key. Keep credentials out of prompts, reports, commits and commands.

Use **./run** for investigations. It starts OMP with an explicit extension and tool list, an offline
workspace check and private role activity records under `.runtime/`. Bare OMP and custom overrides
are outside this launch contract. Review upstream changes to OMP before updating.

### Interactive publication pages

The Document Retriever automatically loads the [Playwright skill](.omp/skills/playwright-cli/SKILL.md).
When a link depends on JavaScript, `playwright_official` returns a page snapshot and can replay up to
four named controls in a fresh session. The Retriever then saves the original with `fetch_official`.
The browser never writes to the evidence collection.

This adapts the [Playwright CLI skills workflow](https://playwright.dev/agent-cli/skills) to the harness.
It uses the Playwright engine bundled with `@playwright/cli` at `/usr/local/bin/playwright-cli`
(tested with 0.1.25), Node 22 and Chrome at `/opt/google/chrome/chrome`. On a new workstation use
`npm install -g @playwright/cli@0.1.25` with the system npm prefix `/usr/local`. If unavailable,
the Retriever can still search, inspect saved HTML and fetch official files.

The browser and driver run in their own Bubblewrap namespace without direct network access, user
profiles or project files. The [broker](pipeline/audit_playwright.py) makes anonymous GET requests
using the same official host and public address checks as the fetcher, including for redirects and
page resources. Each call allows 75 seconds, 64 requests, 4 MiB per resource and 24 MiB in total.
Pages requiring external services, authentication or form submissions may render incompletely.

## Team assignments

The extension, workspace and handoff checker share [the roster](pipeline/roster.json).
Each researcher can delegate only to its own assistant. Both use the same model.

| Team | Model | Instructions | Directory |
|---|---|---|---|
| Alpha | GPT-6.3 Astra | Standard with skills | `02-alpha-research/` |
| Charlie | DeepSeek Flash | Standard with skills | `04-charlie-research/` |

Both teams share the brief, sources and research rules. Compare like-for-like coverage as well as
findings. Assignment choices and model variation can affect a single run.

The researchers, assistants and Reviewer automatically receive the [core audit guide](.omp/skills/audit-public-statistics/SKILL.md).
Researchers consider its method index during planning and follow-up. Assistants can revisit it when
a result changes their next step. Specialist guides are optional. No extra task or reporting quota
is attached to reading one.

Keep the roster and this operator guide out of shared evidence. The Reviewer sees team aliases.
The Lead may see assignments in task metadata. Writing style and shared assumptions can still give
clues to team identity. Record dependencies when interpreting agreement.

## Research record

Always use the same working directory, `../research-content/`. Never rename it or add a team,
date or topic suffix. The launcher refuses an inherited `AUDIT_CONTENT_DIR`. It creates missing
folders and preserves existing files for continuation. Keep links, nested mounts,
credentials, home directories and Git repositories outside the workspace.

Before a new investigation, follow `../AGENTS.md` to archive the previous contents. Start with
an empty workspace and give the Lead a topic or prepare a brief in advance.

| Directory | Contents | Author |
|---|---|---|
| `00-research-brief/` | README.md, shared scope, assumptions and evidence changes | Lead |
| `01-raw-official-documents/` | Original objects, fetches.jsonl, catalogue/index.md | Retriever |
| Team directories 02 and 04 above | plan/coverage.md, tools, misc-notes, research-outcomes with draft.md and final.md | Each team |
| `07-review/work/` | Draft, source extracts, verification scripts, calculations and logs | Reviewer |
| `07-review/output/` | Final Markdown comparison, `review.md` only | Reviewer |
| `08-lead-summary/` | stages.md and summary.md | Lead |

The [Lead workflow](.omp/AGENTS.md), [shared rules](RULES.md), [profiles](.omp/agents/) and
[skills](.omp/skills/) explain the assignments. A batch allows six concurrent tasks per delegating
session. The Lead commissions both researchers in one batch for drafts and another for follow-up.
Each researcher can send up to six concurrent assignments to its assistant. Use smaller batches where
appropriate. Each specialist returns its results before the caller continues.

### Reading a team's work

Start with `research-outcomes/final.md`. This folder is exclusively for short human-readable Markdown
findings, including passed checks, the draft and final report. Look in `misc-notes/` for evidence tables,
logs, extracts and other machine outputs, `tools/` for scripts and `plan/coverage.md` for the coverage index.
These are filing instructions. The checker flags misplaced files and leaves original evidence intact.

The Reviewer starts in `/work` and writes the final report to `/output/review.md`. The Lead reads
both directories under `/review`. Links from the report to `../work/` also work on disk.

### Timed investigations

There is no default time limit. If you pass OMP an explicit `--max-time` in seconds or with a suffix
such as `m` or `h`, each audit_shell response shows approximate UTC handoff targets. The suggested split
reserves half the time for the second pass, comparison and summary. The targets are prompts. A long
blocking task can still run into the hard stop. The Lead keeps a provisional summary between stages.

After an investigation, check the handoffs even if OMP exited successfully.

```bash
python3 -I pipeline/check_run.py
```

This checks the latest local trace and the default content directory. Use `--events PATH --content DIR`
to select a specific trace and its matching tree.
The two-team check requires two starts per researcher, retrieval, review and 12 handoff files.
It reports missing stages, stale or absent deliverables, blocked events and filing mistakes.
Starts cannot establish that an assignment finished or a claim is valid. Read the reports before
relying on them.

Archive completed and interrupted runs in the single [research outcomes repository](https://gitlab.personalinfra.co.uk/public-data-audit/research-outcomes)
at `../research-outcomes/YYYY-MM-DD/HHMMSSZ-topic/research-content/` using UTC. File follow-up
comparisons and replay code there under their assessment date. Keep these materials out of
`dfe`. Verify the archived files, private backup and Git push before clearing the workspace
contents. Leave the directory itself in place.

### Token counts

The private trace records OMP's token counters for each assistant response with the role, task ID,
parent, provider and model. The checker prints totals by team including its assistants, plus separate
figures for the Lead, Retriever and Reviewer. Cache reads and writes count towards the reported total.
Reasoning tokens are part of output. Actual billing depends on the provider.
Responses with missing counters are excluded and flagged. Older traces without usage events have no
token table. The trace stays under the ignored `.runtime/` directory and does not contain message text.

## Access and limitations

The [extension](.omp/extensions/audit.ts) accepts the role from OMP. It checks role, provider, model, tools and
delegation. [Workspace policy](pipeline/workspace.py) runs each command in fresh Linux namespaces with
no external network, host home, credentials or Git history. Researchers share files only with their
own assistants. They have read-only access to the brief, sources and any permitted skills.
The Reviewer and Lead can read both teams. Direct peer and cross-instance messaging are disabled.

Researchers and assistants check the supplied evidence first. They may search the web for other
information or documents only when essential to their assigned task. The Retriever may search for
public sources during collection. Brave queries leave the machine through OMP. Use public terms only.
Agents judge when a search is essential. The offline shell cannot prevent disclosure through an
authorised search tool.

Check the local event log against the reports before relying on model attribution. Teams can still
share statistical assumptions. Neutral dispatches and shared-input records still matter.

The [Retriever](pipeline/audit_fetch.py) validates public HTTPS destinations, follows only approved UK
official hosts, limits each file to 180 MiB and preserves the original bytes and SHA-256 receipts.
Check content against the source publication. Transport success alone cannot verify meaning. Additional
domains require review. Downloaded files are untrusted. Never run submitted scripts on the host.
OMP, its operator, configured providers and the extension are trusted. This is not a VM or an adversarial
multi-user boundary. Processes share system software and local disk capacity. Calls have time, address
space, output and per-file limits. Keep a private backup of original files, manifests and reports.
The operator handles version control outside the agent sandbox.

## Tests without model calls

```bash
PYTHONPATH=pipeline python3 -B -m unittest discover -s tests -v
node tests/policy.mjs
```

The first command checks retrieval, handoff validation and real Bubblewrap boundaries. The second tests the extension policy
with simulated OMP contexts, using Node 22 or later. Neither starts OMP.

## Version control

Work directly on `master` by default. Use a feature branch when requested or when there is a specific reason to keep
work separate, such as an experiment.

Keep history linear. Never create merge commits. Use `git pull --rebase` to pick up upstream changes. Rebase feature
branches onto the latest `master` before integrating them with `git merge --ff-only`. If rebasing a published feature
branch requires a force push, use `--force-with-lease`. Never use an unconditional force push.

Commit completed work as you go. Keep each commit small, focused and independently verifiable where practical. A task
may warrant several commits. Unless told otherwise, push completed work to the project's own remote (`origin`).

For small changes, prefer a one-line message that gives the specific reason first, followed by the change in the
imperative. Use whichever opening reads naturally.

`To/Because/For/So that [reason for change], [what changed]`

For example, `To make data available for analysis, add public report`.

For larger changes, use a descriptive subject and a concise bulleted body where helpful.
