# Maintaining the harness

Keep maintenance instructions here. OMP loads the Lead workflow from `.omp/AGENTS.md`
and shared research rules from `RULES.md`. A root `AGENTS.md` would also enter its context.

Use `./run` with `AUDIT_CONTENT_DIR` unset. Keep credentials, private traces, research
outputs and archives out of Git in this checkout. Never run submitted scripts on the host.

## Maintaining the workflow

* Start in the repository root. The [roster](../pipeline/roster.json) assigns roles and models.
  Keep it consistent with [profiles](../.omp/agents/), [settings](../.omp/config.yml),
  [tool permissions](../.omp/extensions/audit.ts) and [workspace mounts](../pipeline/workspace.py).
  Keep model identities out of assignments, reports and reviewer instructions.
* Keep the teams separate. Each researcher may delegate only to its own assistants.
  The Lead commissions drafts, targeted follow-ups and a comparison. Use the
  [Lead workflow](../.omp/AGENTS.md) and [research rules](../RULES.md) for handoffs.
  Document shared sources and methods when assessing agreement.
* Use the launcher for investigations. It checks the sandbox before starting OMP.
  Keep secrets out of prompts and logs. Only the Retriever may add source documents.
  Searches leave the machine, so use public terms only. Treat downloaded material as untrusted.
* For interactive publication pages and the browser test, use Node 22 or later,
  `@playwright/cli` (tested with 0.1.25) at `/usr/local/bin/playwright-cli` and Chrome
  at `/opt/google/chrome/chrome`. Direct downloads work without a browser.
* The launcher has no default deadline. Pass `--max-time` to limit a run. Check the Lead's
  stage log and provisional summary after an interruption. Preserve failed checks and gaps.

## Checks

From the checkout root, run the offline tests with unprivileged Bubblewrap and Node 22 or later.

```bash
PYTHONPATH=pipeline python3 -B -m unittest discover -s tests -v
node tests/policy.mjs
```

After an investigation, run `python3 -I pipeline/check_run.py` to check the latest private
trace against the workspace. Use `--events PATH --content DIR` for a matching earlier pair.
Check the reports separately. The checker flags missing or stale handoffs and reports
recorded token counts, including assistants in their team totals.

## Archiving

Keep the single live directory named `../research-content/`. Never rename or suffix it.
Before a new investigation, preserve completed and incomplete work in the separate
`../research-outcomes/YYYY-MM-DD/HHMMSSZ-topic/research-content/` archive using UTC.
Preserve briefs, plans, source receipts, tools, evidence, reviews and Lead corrections.
File later comparisons and replay code under their assessment date. Keep original downloads,
sessions and traces in a private backup. Confirm the backup is complete and the archive push
succeeded before clearing the live contents. Follow the workspace archiving instructions when available.

## Version control

Work on `master` by default. Use a feature branch when requested or for work that needs
isolation. Use `git pull --rebase` and keep history linear. Rebase feature branches onto
the latest `master` and integrate with `git merge --ff-only`. Never create merge commits.
If a rebased published feature branch needs a force push, use `--force-with-lease`.
Never force push unconditionally.

Commit completed work in small, focused changes that can be verified independently.
For small changes, state the reason first and use an imperative, for example
`To catch missing reports, test incomplete runs`. For larger changes, use a descriptive
subject and concise bullets where helpful. Push completed work to `origin` unless told otherwise.
