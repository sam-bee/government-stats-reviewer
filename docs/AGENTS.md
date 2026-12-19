# Maintaining the swarm harness

Keep operator instructions here. Only the Lead loads [.omp/AGENTS.md](../.omp/AGENTS.md).
[Shared rules](../RULES.md) and the [research profile](../.omp/agents/researcher.md)
describe the board. The [roster](../pipeline/roster.json) fixes the assignments.
Each team has two researchers per provider. Alpha uses high throughout. In Charlie,
only the four DeepSeek and Mistral researchers use max. The shared OpenAI Lead and
DeepSeek Reviewer use high. Keep the effort assignments out of agent prompts.

OMP 19.7.0 can list Nano with a generic effort range. The extension registers
[Mistral 5 Nano](https://huggingface.co/mistralai/NemoChonk-Nano-95B-A7B-Preview)
with its native low, high and max levels and [pricing](https://docs.mistral.ai/inference/pricing).
The launcher resolves an existing Mistral credential through OMP if needed. It
checks the catalogue for every model and effort before creating output directories.
The extension checks both the selected effort and the outgoing request field on
every call. These checks cannot establish API access, credit or provider behaviour.

## Dispatch

The operator stages a fixed brief, catalogue, receipts and original files in the empty
sibling research-content directory. [The launcher](../run) requires fresh inputs and
holds a launch lock. It starts one OMP session. The [extension](../.omp/extensions/audit.ts)
substitutes twelve fixed tasks on the first Lead research call. Both teams run in
one blocking batch with the same mandate. The Lead cannot send topics or suggested
answers. The only subsequent batch is a single Reviewer after the first call returns.

No researcher can spawn another agent. The role definitions contain no assistant,
retrieval or search roles. The task recursion ceiling is one, child tools are allowlisted,
per-call model changes are disabled, and pre-spawn routing uses trusted slot identities.
The extension removes generic OMP host-path and background-job instructions from the
child prompt, checks the role, model and assigned effort, and records
prompt checks without logging request payloads. Cross-instance and peer messaging are off.
The old acquisition utilities remain in the tree for maintenance tests, outside tool access.

## Boards and workspaces

[Each register](../pipeline/board.py) starts empty. A researcher can claim a new topic
directly or offer a check for a peer. Others can add questions or pick up open work.
A researcher has one active claim at a time. Only its owner can release, complete or
block it. Closing requires a nonempty Markdown report named for the key. A completion
means a check was carried out, regardless of its result. Unclaimed offers and unfinished
claims remain for assessment. [The sandbox](../pipeline/workspace.py) maps /work to
the researcher's own subdirectory and /team to the read-only team tree. Only the trusted
board tool can append events to /team/board.jsonl. It derives the actor from OMP,
locks the register, replays transitions, validates the new operation, appends and syncs.
The slot determines the team for both board operations and shell mounts. Identical
keys are valid across teams. The Lead and Reviewer read both trees as /alpha and
/charlie. Use the team prefix to resolve each researcher's /team references.
Only the Reviewer writes the combined review. Never run submitted scripts.

## Accounting and stopping

The checker verifies twelve-way overlap, separate board histories and reports,
and the ordering of research, review and summary. Team token subtotals exclude the
Lead and Reviewer. Teams share host resources, provider quotas and possible cache hits.

Read the private .runtime trace for the exact launch. Each assistant message produces
one usage row with a slot, provider, serving model, effort, stop reason and reported
token fields. Count reasoning inside output. Keep cached reads separate. Auxiliary
model_usage entries live in the private OMP session logs. A trace alone cannot establish
billing or provider quota consumption. A zero or inconsistent response needs inspection.

An exhausted quota, authentication refusal or provider/setup mismatch writes a trace-specific .stop marker
and aborts. Other sessions see it at request and tool boundaries. Stop the series and
inspect the record. No automatic quota resets, waiting for reset or model substitution.
Do not resume with another provider. Distinguish temporary transport errors from a
depleted balance. Check exit status, the event checker and the physical reports.

## Offline tests

Use Node 22+, Python 3.14 and a working OMP binary. The HTTP and browser fixture tests
also use the existing Playwright CLI and Chrome. The OMP smoke test uses temporary
fixtures, a fresh home, dummy keys and a scripted loopback endpoint.
It waits for all twelve researchers at the first request, checks effort on every
researcher request and exercises matching keys on separate boards. It sends no real research material to model providers.

```bash
PYTHONPATH=pipeline python3 -B -m unittest discover -s tests -v
node tests/policy.mjs
python3 -I tests/mock_omp.py
```

## Archiving and version control

Follow the workspace instructions beside the checkout. Use the checker from the
harness revision recorded for each run with the matching --events and --content.
Do not rehash during archiving. Preserve negative
and incomplete work, private originals and redacted logs. Keep all results and subsequent
comparisons in research-outcomes. Confirm the archive and push before clearing the live
contents. Never rename research-content. The swarm harness lives on master.
Use linear history and git pull --rebase. Push to origin only.
