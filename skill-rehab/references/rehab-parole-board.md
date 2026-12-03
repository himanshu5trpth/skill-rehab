# The Rehab Parole Board (Subjective Verdicts)

The Rehab Parole Board makes binding decisions on **subjective, gray-area matters** where deterministic scripts cannot decide (for example, whether an output truly satisfies user intent, whether a subtle trigger should fire, or whether a skill is reformed enough to leave rehab).

This deliberation model is inspired by [aiwithremy/claude-skills-llm-council](https://github.com/aiwithremy/claude-skills-llm-council) and [karpathy/llm-council](https://github.com/karpathy/llm-council), adapted into one shared `parole-board.jsonld` record for general AI skill evaluation.

## When to Convene the Parole Board

Do **not** convene the Parole Board for objective checks (file existence, exit codes, regex, JSON schema) or low-weight items. Convene it only when:

1. A subjective rubric check has high weight or a single judge reports low confidence.
2. Stage 2 (**Understand**) faces a subjective trade-off (for example, splitting a bloated skill vs rewriting its trigger).
3. Two requirements conflict and require a binding ruling.

## Mandatory Cost Gate

A full session uses **11 subagents** (5 independent experts, 5 anonymous peer reviewers, 1 Chairman) all connected to one shared `parole-board.jsonld` file. Always run `rehab parole-prep` first, display the framed subjective question and the `11 subagents` cost, and ask the user for approval before spawning any subagent.

If the host does not support parallel subagents, inform the user and offer a sequential single-agent fallback (clearly labeled as lower-independence).

## The Five Parole Board Experts + Chairman

All five experts read and write their assessments to one shared `parole-board.jsonld` file, and the **Chairman (Chief Warden)** sits on top to deliver the final binding decision:

1. **The Contrarian** — Assumes the skill or proposed fix hides a failure mode, silent hallucination, or broken edge case.
2. **The Outsider** — Reads the skill with zero prior context. Catches jargon, missing prerequisites, and ambiguous steps.
3. **The Platform Specialist** — Checks host constraints: trigger description matching, frontmatter format, tool permissions, and context budgets.
4. **The First Principles Thinker** — Strips away surface patches. Judges whether the skill solves the real user intent.
5. **The Executor** — Identifies the smallest concrete edit that raises the Recovery Score without bloat or regressions.

## Protocol

1. **Frame & Confirm**: Run `rehab parole-prep --question "..." --context "..." --item-id "..."` to write `parole-board.jsonld`. Show the framed question and ask the user to confirm.
2. **Round 1 — Independent Judgment (5 parallel subagents)**: Spawn all 5 experts in parallel. Each writes 150 to 250 words leaning fully into their assigned lens and records it in `parole-board.jsonld`.
3. **Round 2 — Anonymous Peer Review (5 parallel subagents)**: Randomize and anonymize expert outputs as `Response A` through `Response E`. Each reviewer identifies the strongest judgment, the biggest blind spot, and what all five missed.
4. **Round 3 — Chairman Ruling (1 subagent)**: The **Chairman (Chief Warden)** reads the full `parole-board.jsonld` record (de-anonymized responses plus peer reviews) and issues:
   - **Where the Parole Board Agrees**
   - **Where the Parole Board Clashes**
   - **Blind Spots Caught**
   - **The Binding Verdict** (Parole Granted / Denied with numeric score `0.0–1.0`, or exact fix choice)
   - **The One Thing to Do First**
