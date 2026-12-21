# Public Data Research Harness

Ask about public financial and statistical claims, including figures from earnings calls.

One OpenAI GPT-6.3 Astra Lead agrees the brief with you, dispatches a DeepSeek Flash Document
Retriever to collect and catalogue official sources when needed, and launches two isolated
six-person research teams concurrently. Each team
self-organises on a private board in separate workspaces. A single DeepSeek Flash Reviewer
reconciles and verifies their work offline after both teams finish, and the Lead writes the
final summary.

| Model | Foxtrot | Hotel | Shared roles |
|---|---|---|---|
| OpenAI GPT-6.3 Astra | F1, F4 high | H1, H4 high | Lead high |
| DeepSeek Flash | F2, F5 max | H2, H5 high | Document Retriever max, Reviewer max |
| Mistral 5 Nano | F3, F6 high | H3, H6 max | — |

The [roster](pipeline/roster.json) fixes all 15 assignments. Both teams choose their own
questions independently; only the Lead and Reviewer can read both sets of results.

## Run on Linux

Install [Oh My Pi 19.8.6](https://github.com/can1357/oh-my-pi/tree/v19.8.6), Python 3.14
with venv, Bubblewrap with unprivileged namespaces, Poppler utilities, ripgrep, unzip,
flock and jq. For interactive publisher pages (`playwright_official`), also install Node 22+,
`@playwright/cli` (at `/usr/local/bin/playwright-cli`) and Chrome (at
`/opt/google/chrome/chrome`); direct HTTPS downloads work without Playwright or Chrome.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r pipeline/requirements.txt
```

Sign in to OpenAI Codex in OMP. Set `DEEPSEEK_API_KEY` and a [Mistral Studio API key](https://docs.mistral.ai/admin/identity-access/api-keys)
(`MISTRAL_API_KEY`, with API credit) in the environment or the ignored `.env` in this checkout
(the launcher can also reuse a Mistral credential saved in OMP and registers Mistral 5 Nano
without changing your OMP profile). Optionally set `BRAVE_API_KEY` for Brave web search. See
[`.env.example`](.env.example).

Run from this checkout with `AUDIT_CONTENT_DIR` unset. The live workspace is always the fixed
sibling `../research-content/` directory. No pre-staged evidence pack is required—the Lead
writes the brief and dispatches the Document Retriever to acquire official sources—though an
existing brief and accepted sources for the same investigation can be resumed in place.

```bash
./run
```

`./run` starts an interactive conversation with the Lead by default and passes through OMP CLI
flags when wanted, such as `./run --max-time 110m` for a timed session or
`./run --max-time 110m --print 'Audit ...'` for an unattended run. Run `./run --check` for an
optional preflight check of models, credentials and sandbox packages without touching
`../research-content/`. When `--max-time` is set, the harness displays UTC handoff targets to
pace retrieval, research, review and summary; agents may finish earlier.

Official sources and the catalogue are stored in `../research-content/01-raw-official-documents/`,
team files under `../research-content/02-foxtrot-research/` and
`../research-content/03-hotel-research/`, and the review at
`../research-content/07-review/output/review.md`. Read
`../research-content/08-lead-summary/summary.md` and run `python3 -Es pipeline/check_run.py`
after the process ends. Archive the contents of `../research-content/` before starting a
different investigation (never rename the directory itself). Read
[the implementation notes](docs/AGENTS.md) for dispatch, retrieval, boards, safeguards, testing
and accounting.
