# Six-researcher audit experiment

This experimental branch runs a single self-organising swarm on an existing evidence pack.
The historical two-team workflow stays on master. Use the fixed sibling research-content
directory and follow the workspace's archiving rules between investigations.

## Run on Linux

Install [Oh My Pi 19.7.0](https://github.com/can1357/oh-my-pi/tree/v19.7.0), Python 3.14
with venv, Bubblewrap with unprivileged namespaces, Poppler utilities, ripgrep, unzip,
flock and jq. Configure the two providers in OMP. No web search key is needed.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r pipeline/requirements.txt
```

Stage a clean evidence pack with a brief, catalogue, originals and normalized receipts.
The benchmark recipe and withheld key belong in the outcomes repository. From this
checkout with AUDIT_CONTENT_DIR unset, choose **one** command for the staged inputs.

```bash
./run astra --max-time 110m
./run deepseek --max-time 110m
./run mixed --max-time 110m
```

The default is 110 minutes. OMP enforces the overall deadline. The displayed targets
for the researchers and Reviewer use 7/11 and 10/11 of that budget. Agents may finish
earlier. Read `../research-content/08-lead-summary/summary.md` and run
`python3 -I pipeline/check_run.py` after the process ends. Read [the implementation
notes](docs/AGENTS.md) for the board, safeguards, testing and accounting.
