# Six-researcher audit harness

Six researchers share a board and a frozen evidence pack. In the `trio` run each
model has two researchers. The Lead coordinates the work and a separate Reviewer
checks the submissions.

| Model | Researchers | Additional role |
|---|---|---|
| OpenAI GPT-6.3 Astra | R1, R4 | Lead |
| DeepSeek Flash | R2, R5 | Reviewer |
| Mistral 5 Nano | R3, R6 | — |

## Run on Linux

Install [Oh My Pi 19.7.0](https://github.com/can1357/oh-my-pi/tree/v19.7.0), Python 3.14
with venv, Bubblewrap with unprivileged namespaces, Poppler utilities, ripgrep, unzip,
flock and jq. No web search key is needed.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r pipeline/requirements.txt
```

Sign in to OpenAI Codex in OMP. Set `DEEPSEEK_API_KEY` and `MISTRAL_API_KEY` in
the environment or the ignored `.env` in this checkout. See [.env.example](.env.example).
Use a [Mistral Studio API key](https://docs.mistral.ai/admin/identity-access/api-keys)
with API credit. The harness registers Nano for `trio` without changing your OMP profile.

Stage a clean evidence pack with a brief, catalogue, originals and normalized receipts
in the fixed sibling `../research-content/` directory. The benchmark recipe and
withheld key belong in the outcomes repository. Run from this checkout with
`AUDIT_CONTENT_DIR` unset.

```bash
./run trio --max-time 110m
```

For a separate investigation, `./run mixed` keeps the original three Astra and
three DeepSeek researchers. `./run astra` and `./run deepseek` use a single model.
Only `trio` uses Mistral. Archive each run before staging another evidence pack.

The default is 110 minutes. OMP enforces the overall deadline. The displayed targets
for the researchers and Reviewer use 7/11 and 10/11 of that budget. Agents may finish
earlier. Read `../research-content/08-lead-summary/summary.md` and run
`python3 -I pipeline/check_run.py` after the process ends. Read [the implementation
notes](docs/AGENTS.md) for the board, safeguards, testing and accounting.
