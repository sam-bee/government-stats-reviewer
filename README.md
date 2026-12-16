# Public Data Research Harness

Run `omp` from the root of this repository. The checkout includes the Lead and six specialist profiles.
No sibling agent repository or symbolic links are required.

## Getting started

1. Install [Oh My Pi](https://github.com/can1357/oh-my-pi#install).
2. Start `omp` and use `/login` to connect the providers you need. The Lead and OpenAI researchers use
   OpenAI Codex. The Gemini researchers use Google AI Ultra. The Reviewer and Document Retriever use DeepSeek.
   Keep credentials local. For optional API keys, see [the example environment file](.env.example).
3. Set out the question, scope, official sources, methods and shared notes in the project's research brief.
   The default location is `../research-content/00-research-brief/README.md`. For a different project, give the
   Lead the brief's location and include it in assignments. Keep source files and research results in that project.

## Configuration

- [OMP settings](.omp/config.yml) select the Lead model and allow two levels of delegation.
- [Shared rules](RULES.md) cover research ethics and independent work for the Lead and all specialists.
  These instructions do not enforce filesystem isolation.
- [Lead guidance](.omp/AGENTS.md) and the [system template](.omp/SYSTEM_TEMPLATE.md) define the main session.
- [Specialist profiles](.omp/agents/) define the models, tools and responsibilities for each role.
  Each researcher can delegate to its own provider's research assistant.

Use `omp render-system` to inspect the Lead context and `omp render-system --tool task` to check which roles
OMP discovers without sending an investigation to a model.
