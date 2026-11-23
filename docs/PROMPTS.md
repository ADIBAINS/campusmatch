# Prompts for your CLI agent

These are for you, not the agent. Paste one per session, run the gate yourself afterwards, and only then move on. The agent reads `AGENTS.md` and the phase brief for the rules, so each prompt stays short.

## Setup (once)

1. Create the repo and unzip this kit into its root. You should have `AGENTS.md`, `CLAUDE.md` and `docs/`.
2. Commit the kit before the agent starts.
3. Start your agent in the repo root. Claude Code reads `CLAUDE.md`, which imports `AGENTS.md`. Other agents read `AGENTS.md` directly.

## Kickoff prompt template

```
Read AGENTS.md, docs/SPEC.md and docs/phases/P<N>.md.
Implement phase P<N> only.
Follow every rule in AGENTS.md. Stop at the gate: run `make gate-p<N>`,
show me the output, update the README Progress section, and stop.
Do not start the next phase.
```

## Phase prompts

**P1** Use the template with N = 1. Add: "Start by inspecting the repo and tell me your plan in five lines before writing code."

**P2** Use the template with N = 2. Add: "Before using any job source, fetch its current docs and terms and record them in docs/SOURCES.md. Do not write relevance labels."

**P3** Use the template with N = 3. Add: "Use the fake provider for all tests. Only run the live-provider smoke test if PROVIDER_API_KEY and SPEND_CEILING_USD are set."

**P4** Use the template with N = 4. Add: "Report calibration metrics as PENDING until I supply hand labels."

**P5** Use the template with N = 5. Add: "Make each external dependency unavailable in turn and show me what the user sees."

**P6** Use the template with N = 6. Add: "Do not invent pilot results. Mark them PENDING until I add real observations."

## Resume prompt (new session, same phase)

```
Read AGENTS.md and the README Progress section. Verify the repository state by
running `make test`. Then continue the current phase from "Next task".
Stop at the gate as before.
```

## Review prompts (you, after each phase)

```
Explain the eligibility function line by line, then show me the EXPLAIN plan and
tell me which index each branch uses and why.
```

```
Walk me through one chat turn end to end: the patch the model emits, how the
server merges it, which SQL runs, and how the response is validated against evidence.
```

```
List every place a user-visible factual claim (pay, location, eligibility) is
produced, and show the test that fails if it becomes unsupported.
```

## If the agent goes wrong

- It claims a gate passed without output: ask it to run `make gate-pN` and paste the full output.
- It edits a test to pass: revert the commit and ask which line of the spec the test contradicts.
- It starts the next phase: stop it, revert, and repeat the kickoff prompt.
- It invents data or labels: stop and point to the "never invent results" rule in AGENTS.md.
