---
name: skill-rehab
description: Test, evaluate, diagnose, and iteratively improve other AI skills using an exhaustive zero-loose-ends Causal Knowledge Graph, weighted grading rubric, tiered judging (including The Rehab Parole Board for subjective verdicts), and platform-aware fixes until the skill passes its target Recovery Score (default 85/100). Trigger on "skill rehab", "/rehab", "test this skill", "evaluate this skill", "improve this skill", or "fix this skill".
---

# Skill Rehab (`rehab` / `/rehab`)

> *"Admitting your skill has a problem is step one. Wiring every requirement into a zero-loose-ends Causal Knowledge Graph is step two."*

Skill Rehab tests, grades, diagnoses, and repairs other AI skills in four stages: **See**, **Understand**, **Plan**, and **Act**. It tracks a **Recovery Score** (0 to 100, default discharge target `85/100`), refuses to leave any requirement or step unwired, and verifies every fix in a clean-room run.

## Invocation

- **CLI**: `rehab --help` (or `python <skill-dir>/scripts/rehab.py --help`)
- **Antigravity**: `/rehab`
- **Claude plugin**: `/skill-rehab:rehab`
- **ChatGPT**: Mention `Skill Rehab` and point to the skill you want evaluated

---

## Stage 1 — SEE (Intake, Exhaustive Causal KG & Baseline)

1. **Collect the test case.**
   - Ask the user for a concrete test prompt where they use (or want to use) the target skill.
   - If the user asks you to pull from memory or recent project context, propose one real prompt from their history and confirm it.
2. **Check for executable code.**
   - Run `rehab init --skill <path> --format json`.
   - If `has_executable_code` is `true` (the skill contains scripts or fenced code blocks), **ask the user** before running anything:
     > *"This patient brought sharp objects (scripts/code blocks). Run it in an isolated **sandbox** copy or directly inside your **project repo**?"*
3. **Extract every clause and build the exhaustive Causal KG.**
   - Run `rehab kg-extract --format json` to extract every trigger, requirement, numbered step, decision branch, tool call, and file reference from `SKILL.md` and `references/`.
   - Write **File 1 — `intake-expectations.md`**: Document every explicit and implicit user need, required delivery format, workflow contract, and out-of-scope boundary.
   - Build **`causal-kg.json`** using all 12 node types (`user_need`, `requirement`, `trigger`, `input`, `prerequisite`, `instruction`, `step`, `decision`, `tool_call`, `artifact`, `check`, `output`) and 11 causal edge types (`requires`, `enables`, `produces`, `consumes`, `triggers`, `blocks`, `validates`, `satisfies`, `constrains`, `influences`, `contradicts`). Attach `--source-ref <file:Lline>` to instruction and requirement nodes. See `references/causal-kg-schema.md`.
   - Build **File 2 — `rubric.json` + `rubric-checklist.md`** via `rehab add-check`. Every `user_need` and `requirement` must link to at least one rubric check (`--kg-node`), tagged with `category` (`triggering`, `process_fidelity`, `output_quality`, `efficiency`), `necessity` (`required`, `optional`, `unnecessary`), `tier` (`deterministic`, `single_judge`, `parole_board`), and `--blocker` for must-pass constraints.
4. **Run the Zero-Loose-Ends Audit Gate (Mandatory).**
   - Run `rehab kg-audit --format json`.
   - **Do not proceed to grading until `passed` is `true` (`loose_end_count: 0`).** Fix every orphan node, unwired or unchecked requirement, dead-end step/artifact, unmapped rubric check, `requires` cycle, or `contradicts` edge.
   - Optionally export the visual graph with `rehab kg-export` (`causal-kg.mmd`).
5. **Confirm weights with the user.**
   - Show `rubric-checklist.md` to the user before running any grade.
   - Ask: *"Should all checks share equal weight, or do you want custom weights on specific features or blockers?"*
   - Save with `rehab set-weights --equal --confirm` or `rehab set-weights --weight <id>=<num> --confirm`.
6. **Build the 3-case eval suite.**
   - **Anchor case**: The user's original test prompt.
   - **Transfer case**: A different valid prompt in the same skill (prevents overfitting).
   - **Boundary case**: A prompt where the skill must stay inactive or refuse (catches false triggers).
7. **Execute in a clean room.**
   - Spawn a fresh subagent (or clean context) that sees **only** the target skill and the test prompt — never the Rubric or Causal KG.
   - Save the raw execution trace (tool calls, created files, skipped steps, final answer) into `trace-v0.json`.
   - If the host does not support subagents, state the fallback explicitly and run the target skill strictly before reading rubric scores.
8. **Trace causality and compute the baseline Recovery Score.**
   - Run `rehab trace --round 0 --file trace-v0.json`. The runtime walks backward across causal edges (`requires`, `blocks`, `enables`, `consumes`, `triggers`) to find root missing prerequisites and tag root causes (`MISSING_PREREQUISITE`, `AMBIGUOUS_INSTRUCTION`, `TOOL_FAILURE`, `TRIGGER_MISS`, `SCOPE_DRIFT`, `CONTRADICTORY_RULE`, `UNSATISFIED_REQUIREMENT`).
   - Grade checks using tiered judging:
     - **Tier 1 (`deterministic`)**: Scripts, file checks, exit codes, regex, schema checks.
     - **Tier 2 (`single_judge`)**: One rubric judge for clear or low-weight subjective checks.
     - **Tier 3 (`parole_board`)**: **The Rehab Parole Board** (see `references/rehab-parole-board.md`) for high-weight subjective, gray-area verdicts. Five experts write to one shared `parole-board.jsonld`, peer-review anonymously, and a **Chairman** issues the binding ruling. Always disclose the `11 subagents` cost and ask user approval first.
   - Run `rehab score --round 0` to record the baseline **Recovery Score** (`v0`) and its four sub-scores (**Triggering**, **Process Fidelity**, **Output Quality**, **Efficiency**).

---

## Stage 2 — UNDERSTAND (Diagnosis & Change Checklist)

1. Inspect the Causal KG back-trace (`trace-v0.json`), failed blockers, contradictions, and lowest sub-scores.
2. When a failure is subjective, ambiguous, or high-stakes, run `rehab parole-prep` and convene **The Rehab Parole Board** (after user confirmation) to deliver a binding verdict via `parole-board.jsonld`.
3. Produce **Checklist #2** (`change-checklist.json` + `change-checklist.md`) using `rehab change-add`:
   - Link every fix to its Causal KG node (`--kg-node`), root-cause tag (`--root-cause`), target file (`--target-file`), priority (`P0`, `P1`, `P2`), and concrete edit summary.
   - Keep Checklist #2 separate from the grading Rubric (`rubric.json`).

---

## Stage 3 — PLAN (Platform-Aware Research & Fix Design)

1. Confirm the target host platform (`gpt`, `claude`, `agy`, `manus`, `codex`) and technologies used in the skill. If `platform` is `unknown`, ask the user.
2. Read the bundled platform profile in `references/platforms.md` to check host-specific trigger rules, frontmatter syntax, tool limits, and known failure patterns.
3. Run targeted web research on papers, official docs, and community skill patterns for the skill's specific tech stack (or whenever a platform profile may be stale).
4. Write `rehab-plan.md` mapping every item in `change-checklist.md` to minimal, testable edits.

---

## Stage 4 — ACT (Snapshot, Patch or Export, Retest & Dynamic Routing)

1. **Check edit capability before modifying the target skill.**
   - **If the user has an active skill-editing skill or direct write access to the target skill**: save a snapshot (`rehab snapshot --label v<N>`) and edit the skill in place. Use `rehab rollback --to v<N-1>` if a patch causes a regression.
   - **If direct skill editing is NOT active or not permitted**: work on a copy inside `.skill-rehab/working-copy/` and run `rehab export-fixed --source .skill-rehab/working-copy --dest <folder>`. This packages the **entire repaired skill** with all required scripts, references, assets, `INSTALL.md`, `REHAB_CHANGES.md`, `CLINICAL_REPORT.md`, and `causal-kg.json` so the user can install it on their own.
2. **Choose full vs chunked re-run.**
   - For small skills, re-run the full clean-room eval.
   - For large skills with a localized failure, run `rehab chunk-inputs --node <failing_node>` to freeze exact upstream artifacts from the full run, then re-run only the failing chunk during rapid iteration.
   - Ask the user how to proceed after each edit:
     1. Re-run on the Anchor prompt (or failing chunk)
     2. Test on a new prompt supplied by the user
     3. Let Skill Rehab generate a fresh Transfer prompt
     4. Quit early — if the user quits, run `rehab report --quit-early` and warn clearly that **the post-change Recovery Score cannot be computed without a re-run**.
3. **Route dynamically based on the action result.**
   - Run `rehab trace --round <N>`, `rehab score --round <N>`, and record the routing transition with `rehab act-route --round <N> --outcome <retest|regression|new_defect|blocker_failed|platform_mismatch|diminishing_returns|target_met|quit_early>`. Depending on the outcome (`next_stage`), route to the right stage:
     - **→ Discharge (`TARGET_MET`)**: Recovery Score >= target (default `85/100`), zero failed blockers, and zero regressions. Require **one final full end-to-end run** across Anchor + Transfer + Boundary before certifying discharge.
     - **→ Stage 1 See (`CONTINUE`)**: Normal retest needed on the updated skill or next prompt.
     - **→ Stage 2 Understand (`REGRESSION_LOCK` or `BLOCKER_FAILED`)**: The action exposed a regression, new root cause, or failed blocker. Re-diagnose (and offer `rehab rollback`).
     - **→ Stage 3 Plan (`DIMINISHING_RETURNS` or host/platform mismatch)**: The chosen fix strategy plateaued (< `2` points across two rounds) or does not fit the target host. Research a new fix plan.
     - **Stop / Extend (`MAX_ROUNDS_REACHED`)**: Default limit (`4` rounds) reached; ask the user whether to extend or stop.
4. **Deliver the Clinical Chart (and exported skill bundle if applicable).**
   - Run `rehab report --format markdown` and `rehab kg-export --round <N>` to show the round-by-round Recovery Score table (`v0 -> v1 -> v2`) and colored Causal KG.
