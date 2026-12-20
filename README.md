# Two-team audit harness

One OpenAI GPT-6.3 Astra Lead launches two six-person teams together on the same
frozen evidence. Each team has a private board and workspaces. A single DeepSeek
Flash Reviewer reconciles their work after both finish. The Lead writes the summary.

| Model | Foxtrot | Hotel | Shared roles |
|---|---|---|---|
| OpenAI GPT-6.3 Astra | F1, F4 high | H1, H4 high | Lead high |
| DeepSeek Flash | F2, F5 high | H2, H5 high | Reviewer high |
| Mistral 5 Nano | F3, F6 high | H3, H6 max | — |

The [roster](pipeline/roster.json) fixes all 14 assignments. Both teams choose
their own questions. Only the Lead and Reviewer can read both sets of results.

## Run on Linux

Install [Oh My Pi 19.7.0](https://github.com/can1357/oh-my-pi/tree/v19.7.0), Python 3.14
with venv, Bubblewrap with unprivileged namespaces, Poppler utilities, ripgrep, unzip,
flock and jq. No web search key is needed.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r pipeline/requirements.txt
```

Sign in to OpenAI Codex in OMP. Set `DEEPSEEK_API_KEY` and `MISTRAL_API_KEY` in
the environment or the ignored `.env` in this checkout. The launcher can also
use the Mistral credential saved in OMP. See [.env.example](.env.example).
Use a [Mistral Studio API key](https://docs.mistral.ai/admin/identity-access/api-keys)
with API credit. The harness registers Nano without changing your OMP profile.

Stage a clean evidence pack with a brief, catalogue, originals and normalized receipts
in the fixed sibling `../research-content/` directory. The benchmark recipe and
withheld key belong in the outcomes repository. Run from this checkout with
`AUDIT_CONTENT_DIR` unset.

```bash
./run
```

OMP enforces a 110-minute deadline by default. To change the duration, use
`./run --max-time 90m` with the desired number of minutes. The displayed targets
for the researchers and Reviewer use 7/11 and 10/11 of that budget. Agents may finish
earlier. Team files are under `02-foxtrot-research/` and `03-hotel-research/` in
the live workspace. Read `../research-content/08-lead-summary/summary.md` and run
`python3 -I pipeline/check_run.py` after the process ends. Archive each run
before staging another evidence pack. Read [the implementation
notes](docs/AGENTS.md) for the board, safeguards, testing and accounting.
