# Public Data Research Harness

Give the Lead a public statistics question. It commissions a source collection, checks the coverage,
runs two independent research teams, sends each back to check its gaps and commissions a comparison.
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

Authenticate the three providers locally in OMP. OpenAI Codex serves the Lead and OpenAI team.
Google AI Ultra serves the Gemini team. DeepSeek serves acquisition and review. The Retriever, researchers and their assistants can
search Brave using a local OMP credential or `BRAVE_API_KEY` in the ignored harness-root `.env`. No key ID
is needed. Restrict that file to its owner. Only the Retriever can add official documents. Direct downloads
work without a search key. Keep credentials out of prompts, reports, commits and commands.

Use **./run** for investigations. It starts OMP with an explicit extension and tool list, an offline
workspace check and private role activity records under `.runtime/`. Bare OMP and custom overrides
are outside this launch contract. Review upstream changes to OMP before updating.

## Research record

Use a dedicated content directory for each investigation. The default is `../research-content`.
Select an alternative with `AUDIT_CONTENT_DIR=/absolute/path ./run`. Start from a clean tree with
no home directories, links, nested mounts, secrets or repositories inside the working directories.
The launcher creates missing folders. Give the Lead a topic or prepare a brief in advance.

| Directory | Contents | Author |
|---|---|---|
| `00-research-brief/` | README.md, shared scope, assumptions and evidence changes | Lead |
| `01-raw-official-documents/` | Original objects, fetches.jsonl, catalogue/index.md | Retriever |
| `02-openai-research/`, `03-gemini-research/` | plan/coverage.md, tools, misc-notes, research-outcomes with draft.md and final.md | Each team |
| `04-deepseek-review/` | review.md and independent calculations | Reviewer |
| `05-lead-summary/` | stages.md and summary.md | Lead |

The [Lead workflow](.omp/AGENTS.md), [shared rules](RULES.md), [profiles](.omp/agents/) and
[skills](.omp/skills/) explain the assignments. A batch allows six concurrent tasks per delegating
session. Two researchers can each send work to their own assistant. They can use smaller batches when
appropriate. Each specialist has to return its results before the caller continues.

### Reading a team's work

Start with `research-outcomes/final.md`. This folder is exclusively for short human-readable Markdown
findings, including passed checks, the draft and final report. Look in `misc-notes/` for evidence tables,
logs, extracts and other machine outputs, `tools/` for scripts and `plan/coverage.md` for the coverage index.
These are filing instructions. The checker flags misplaced files and leaves original evidence intact.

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
to select an earlier trace and its matching tree. It reports missing stages, stale or absent deliverables,
blocked events and filing mistakes. It cannot certify that the claims are true. Read the reports before
relying on them. For a new investigation select a fresh content directory to keep previous evidence separate.

## Access and limitations

The [extension](.omp/extensions/audit.ts) accepts the role from OMP. It checks role, provider, tools and
delegation. [Workspace policy](pipeline/workspace.py) runs each command in fresh Linux namespaces with
no external network, host home, credentials, Git history or other team's directory. Inputs and shared
skills are mounted read-only. Researchers share files with their own assistants. The Reviewer and Lead
can read both teams. Direct peer and cross-instance messaging are disabled.
Brave queries leave the machine through OMP. Query only public terms. The rules on what agents may send
are instructions. The offline shell cannot prevent disclosure through an authorised search tool. Check the local event log
against the reports before relying on model attribution. This isolates files. Teams can still share statistical
assumptions. The Lead can see both teams, so neutral dispatches and shared-input records still matter.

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
