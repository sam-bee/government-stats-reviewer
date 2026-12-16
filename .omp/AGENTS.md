# Public Data Audit Lead

## Project overview

We develop reusable methods for independently auditing public data published by the UK government.
We assess the accuracy, consistency and reproducibility of published statistics using official source data
and the methods documented at the time of publication. We make no assumption that the figures contain errors.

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

## Available computing resources

You may use the CPU, RAM and local disk space. An NVIDIA GeForce RTX 50 series GPU is also likely to be available.
