# Public Data Research Harness

Ask a question about UK public statistics. Two teams check the same official sources
in separate workspaces. A reviewer compares their findings for you to verify.

## Clone and run

On Linux, install Git, [Oh My Pi (OMP) 19.7.0](https://github.com/can1357/oh-my-pi/tree/v19.7.0),
Python 3.14 with venv, Bubblewrap with unprivileged namespaces, Poppler utilities,
ripgrep, unzip and jq. Configure OpenAI Codex and DeepSeek in OMP. For local API keys,
use [`.env.example`](.env.example) as a template for a private `.env` file. Brave search is optional.

Replace `<repository-url>` with the clone URL.

```bash
git clone '<repository-url>' public-data-research-harness
cd public-data-research-harness
python3 -m venv .venv
.venv/bin/python -m pip install -r pipeline/requirements.txt
./run
```

Enter your question at the prompt. Read `../research-content/08-lead-summary/summary.md`
when the run finishes. Archive the contents of `../research-content/` before starting a
different investigation.
