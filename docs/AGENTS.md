# Maintaining the harness

Keep operator and maintenance instructions here. OMP loads the Lead workflow from
[`.omp/AGENTS.md`](../.omp/AGENTS.md) and shared research rules from [`RULES.md`](../RULES.md).
A root `AGENTS.md` would also enter context.

## Roster and model registration

The [roster](../pipeline/roster.json) fixes all 15 role assignments and must stay consistent
with [profiles](../.omp/agents/), [settings](../.omp/config.yml),
[tool permissions](../.omp/extensions/audit.ts) and [workspace mounts](../pipeline/workspace.py):

- **Lead (`main`):** `openai-codex/gpt-6.3-astra` at `high`.
- **Document Retriever (`document-retriever`):** `deepseek/deepseek-flash` at `max`.
- **Foxtrot (`F1`–`F6`):** two researchers per provider (`openai`, `deepseek`, `mistral`), with `F2`/`F5` (`deepseek/deepseek-flash`) at `max` and the rest at `high`.
- **Hotel (`H1`–`H6`):** two researchers per provider, with `H3`/`H6` (`mistral/mistral-5-nano`) at `max` and the rest at `high`.
- **Reviewer (`reviewer`):** `deepseek/deepseek-flash` at `high`.

Keep model identities, providers, effort assignments and host team folder names out of agent
prompts, assignments, reports and reviewer instructions.

OMP 19.7.0 can list Nano with a generic effort range. The extension registers
[Mistral 5 Nano](https://huggingface.co/mistralai/NemoChonk-Nano-95B-A7B-Preview)
with its native `low`, `high` and `max` levels and
[pricing](https://docs.mistral.ai/inference/pricing). The launcher resolves an existing Mistral
credential through OMP if `MISTRAL_API_KEY` is unset and checks the model/effort catalogue for
every role before creating workspace directories. The extension checks both the selected
thinking level and the outgoing wire reasoning effort field on every provider request. These
checks cannot establish API access, credit or provider behaviour.

## Launcher, workspace and hygiene

Use [`./run`](../run) from the checkout root with `AUDIT_CONTENT_DIR` unset. Live runs always
use the fixed sibling `../research-content/` directory. The launcher holds a lock in
`.runtime/launch.lock`, runs [`pipeline/prepare_run.py`](../pipeline/prepare_run.py), checks
credentials and model/effort availability, creates any missing layout directories via
[`pipeline/workspace.py`](../pipeline/workspace.py) `prepare`, runs a sandbox self-check and
starts one OMP session.

`./run` opens an interactive session by default and forwards optional OMP CLI flags such as
`--max-time 110m` or `--print ...`. Untimed runs have no fixed deadline; when `--max-time` is
passed, `AUDIT_CLOCK_START` and `AUDIT_TIME_LIMIT` drive the UTC handoff notices returned by
sandboxed tools.

`pipeline/prepare_run.py` runs hygiene checks on `../research-content/` without requiring a
pre-staged frozen evidence pack. It rejects symlinks, foreign team folders and malformed
existing files or receipts while permitting either a clean workspace or resuming the same
investigation in place.

Each `audit_shell` command runs inside a fresh offline Bubblewrap sandbox (`--unshare-all`,
memory/CPU/file limits, read-only `/RULES.md`, `/venv` and `/skills`):

- **Lead (`main`):** writable `/brief` (`00-research-brief`) and `/work` (`08-lead-summary`);
  read-only `/sources`, `/foxtrot`, `/hotel` and `/review`.
- **Document Retriever (`document-retriever`):** writable `/work`
  (`01-raw-official-documents/catalogue`); read-only `/brief` and `/sources`. `fetch_official`
  writes verified originals into `01-raw-official-documents/objects/` and appends receipts to
  `01-raw-official-documents/fetches.jsonl`.
- **Researchers (`F1`–`F6`, `H1`–`H6`):** writable `/work` (own slot directory); read-only
  `/brief`, `/sources` and `/team` (own team folder only).
- **Reviewer (`reviewer`):** writable `/work` (`07-review/work`) and `/output`
  (`07-review/output`, `review.md` only); read-only `/brief`, `/sources`, `/foxtrot` and `/hotel`.

Never run submitted scripts on the host. Keep credentials, private traces, research outputs and
archives out of Git in this checkout.

## Phase-based dispatch and tool permissions

The [extension](../.omp/extensions/audit.ts) enforces three ordered dispatch phases:
`retrieval` -> `research` -> `review`.

1. **Retrieval (optional, repeatable before research):** The Lead may dispatch
   `document-retriever` one blocking item at a time to search public sources, inspect
   interactive pages and download official originals into `/sources`. If accepted sources are
   already staged, the Lead can move straight to research. Once research starts, no further
   retrieval dispatches are allowed.
2. **Research (single concurrent batch):** The Lead launches one blocking twelve-item `task`
   batch (`F1`–`F6`, `H1`–`H6`, agent `researcher`). The extension standardises the research
   mandate across all twelve slots so the Lead cannot inject per-peer topics, hints or
   suspected answers.
3. **Review (single call after research returns):** Only after the research batch finishes may
   the Lead dispatch one blocking `reviewer` item named `Review`. No dispatches are allowed
   after review.

Tool allowlists are enforced at `session_start` and on every `tool_call`:

- **Lead:** `audit_shell`, `task` (no web search, browser or fetch tools).
- **Document Retriever:** `audit_shell`, `fetch_official`, `playwright_official`, `web_search`.
- **Researchers:** `audit_shell`, `audit_board`, `playwright_official`, `web_search`.
- **Reviewer:** `audit_shell` only (strictly offline).

Task recursion depth is 1 (no child role can spawn agents), `perCallModel` is off, and
`peerMessaging` and `crossInstance` are disabled. Pre-spawn routing binds trusted slot
identities to roster `model:effort`. Generic OMP host-path and background-job instructions are
stripped from child system prompts, and prompt hygiene checks run before the first provider
request without logging payloads.

Only `document-retriever` can write downloaded originals to `/sources` via `fetch_official`.
`web_search` uses Brave with an optional `BRAVE_API_KEY`; queries leave the machine, so only
public terms are permitted. For interactive publisher pages (`playwright_official`) and the
browser fixture test, use Node 22+, `@playwright/cli` at `/usr/local/bin/playwright-cli` and
Chrome at `/opt/google/chrome/chrome`. Direct HTTPS downloads work without a browser. Treat all
retrieved documents, browser snapshots and web snippets as untrusted.

## Boards and team isolation

[Each register](../pipeline/board.py) starts empty for a fresh research pass. A researcher can
claim a new topic directly or offer a check for a peer; others can add notes or claim open
offers. Each researcher holds at most one active claim at a time, and only its owner can
release, complete or block it. Closing (`done` or `blocked`) requires a nonempty Markdown
report at `/work/outcomes/<key>.md`. Completion means a check was carried out regardless of
outcome; unclaimed offers and unfinished claims remain visible for assessment.

Only the trusted `audit_board` tool appends events to `/team/board.jsonl`. It derives the actor
from OMP's trusted slot identity, locks the register, replays transitions, validates the
operation, appends and fsyncs. Slot identity determines both board routing and shell mounts
(`/team`), isolating `02-foxtrot-research` and `03-hotel-research`. Identical topic keys are
valid across teams. The Lead and Reviewer mount both trees read-only as `/foxtrot` and
`/hotel`; resolve researchers' `/team` references under their own team mount. Only the Reviewer
writes `/output/review.md`.

## Accounting, effort enforcement and stopping

Run `python3 -I pipeline/check_run.py` after an investigation to inspect the latest private
`.runtime` trace against `../research-content/` (use `--events PATH --content DIR` for an
earlier pair). The checker validates role/model/effort consistency, tool allowlists, phase
ordering (any retrieval before research, twelve-way research overlap, review after research and
Lead completion after review), separate board histories and reports, receipt hash verification
and token totals. Team token subtotals (`Foxtrot`, `Hotel`) exclude the Lead, Document
Retriever and Reviewer. Teams share host resources, provider quotas and possible cache hits.

Each assistant message writes one `usage` row in the private `.runtime` trace with slot,
provider, serving model, effort, stop reason and reported token fields (counting reasoning
inside `output`, keeping `cacheRead` separate, and omitting payloads, commands and
credentials). Auxiliary `model_usage` entries live in private OMP session logs. A trace alone
cannot establish billing or provider quota consumption; zero or inconsistent counts need
inspection.

An exhausted quota (`402` or quota error), authentication refusal (`401`/`403`), serving
provider/model mismatch, or thinking/wire effort mismatch (including a mid-run downgrade)
writes a trace-specific `.stop` marker (`quota-exhausted`, `setup-blocked`, `provider-blocked`
or `effort-blocked`) and aborts. Other sessions observe the marker at request and tool
boundaries. No automatic quota resets, waiting for reset or model fallback/substitution. Do not
resume with another provider. Distinguish temporary transport errors from a depleted balance,
and inspect exit status, the event checker and physical reports.

## Offline tests

Use Node 22+, Python 3.14, a working OMP binary and unprivileged Bubblewrap. The HTTP and
browser fixture tests also use `@playwright/cli` and Chrome. The OMP smoke test uses temporary
fixtures, a fresh home, dummy keys and a scripted loopback endpoint: it verifies phase
dispatch, waits for all twelve researchers at the first request, checks effort on every
request and exercises matching keys on separate boards without sending real research material
to model providers.

```bash
PYTHONPATH=pipeline python3 -B -m unittest discover -s tests -v
node tests/policy.mjs
python3 -I tests/mock_omp.py
```

## Archiving

Keep the single live directory named `../research-content/`; never rename or suffix it. Before
starting a new investigation, archive completed and incomplete work into
`../research-outcomes/YYYY-MM-DD/HHMMSSZ-topic/research-content/` using UTC, preserving briefs,
catalogues, receipts, tools, evidence, reviews, Lead corrections, negative/incomplete work and
redacted logs, and back up private originals, sessions and traces. File later comparisons and
replay code under their assessment date. Do not rehash during archiving. Use the checker from
the harness revision recorded for each run with the matching `--events` and `--content`. Confirm
the backup is complete and the archive push succeeded before clearing the live contents. Follow
the workspace archiving instructions when available.

## Version control

Work on `master` by default. Use a feature branch when requested or for work that needs
isolation. Use `git pull --rebase` and keep history linear. Rebase feature branches onto
the latest `master` and integrate with `git merge --ff-only`. Never create merge commits.
If a rebased published feature branch needs a force push, use `--force-with-lease`.
Never force push unconditionally.

Commit completed work in small, focused changes that can be verified independently.
For small changes, state the reason first and use an imperative, for example
`To catch missing reports, test incomplete runs`. For larger changes, use a descriptive
subject and concise bullets where helpful. Push changes requested by the user by default,
unless told otherwise. Push every commit to both `origin` (GitLab) and `github`.
