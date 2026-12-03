<div align="center">

<img src="assets/logo.png" alt="Skill Rehab logo" width="220" />

# Skill Rehab

*Admitting your skill has a problem is step one. Reaching 85/100 is discharge.*

[![MIT license](https://img.shields.io/badge/license-MIT-287c65)](LICENSE) [![Version 0.2.0](https://img.shields.io/badge/version-0.2.0-4268b2)](#status) [![Platforms](https://img.shields.io/badge/packages-ChatGPT%20%7C%20Claude%20%7C%20Antigravity%20%7C%20GitHub-6957a0)](#platform-packages) [![CI workflow](https://img.shields.io/badge/CI-unittest-3b82f6)](.github/workflows/ci.yml)

</div>

Skill Rehab tests, grades, diagnoses, and iteratively improves other AI skills until they pass a target Recovery Score (default 85 out of 100). The short command is `rehab` in the terminal and `/rehab` in hosts that support slash commands.

## Why it matters and who benefits

AI skills often fail silently. A skill may skip a prerequisite, trigger on the wrong prompt, ignore a format rule, or regress after a quick edit. Guessing fixes by hand wastes time and hides broken assumptions. Skill Rehab replaces guesswork with a zero-loose-ends Causal Knowledge Graph, clean-room testing, and measurable before-and-after scores.

- **Developers** catch broken triggers, missing prerequisites, and regressions before shipping skills across ChatGPT, Claude, Antigravity, Manus, or Codex.
- **Researchers** get reproducible, auditable evaluation rubrics, weighted sub-scores, and structured multi-expert verdicts for subjective quality checks.
- **Students and learners** see how each instruction connects to the final output, so prompt and skill engineering becomes concrete rather than trial and error.
- **Everyday users** turn unreliable custom prompts into dependable workflows without writing evaluation harnesses from scratch, and receive a ready-to-install bundle when direct editing is unavailable.

## How it works

![Quick overview of the four-stage Skill Rehab loop and The Rehab Parole Board](assets/overview.png)

## Platform packages

| Package | Skill location | Invocation |
| --- | --- | --- |
| ChatGPT | `skills/skill-rehab/SKILL.md` | Mention `Skill Rehab` and name the target skill |
| Claude | `skills/rehab/SKILL.md` with `.claude-plugin/plugin.json` | `/skill-rehab:rehab` where plugin skills are supported |
| Antigravity | `skills/rehab/SKILL.md` with `plugin.json` | `/rehab` where skill slash commands are supported |
| GitHub | `skill-rehab/SKILL.md` with runtime, launchers, and tests | Run `rehab` locally or load the skill in a compatible host |

All runtime scripts, references, and logo assets ship inside each package. Host execution requires Python 3.10 or later and zero third-party packages. Subagent execution and web search come from the host environment.

## Install from GitHub or direct download

This single repository works directly for **Claude**, **Antigravity**, **ChatGPT / Codex**, and local CLI use.

```shell
# Claude (run inside Claude)
/plugin marketplace add himanshu5trpth/skill-rehab
/plugin install skill-rehab@skill-rehab-marketplace

# Antigravity (Windows PowerShell)
git clone https://github.com/himanshu5trpth/skill-rehab.git "$HOME\.gemini\config\plugins\skill-rehab"

# Antigravity (macOS / Linux)
git clone https://github.com/himanshu5trpth/skill-rehab.git ~/.gemini/config/plugins/skill-rehab

# ChatGPT / Codex (Windows PowerShell)
git clone https://github.com/himanshu5trpth/skill-rehab.git "$HOME\.codex\skills\skill-rehab"

# Direct ZIP download
curl -L -o skill-rehab.zip https://github.com/himanshu5trpth/skill-rehab/archive/refs/heads/main.zip
```

## Quick start

Put the package directory on `PATH` to run `rehab.cmd` on Windows or `sh ./rehab` on Unix. You can also invoke the Python script directly.

```shell
rehab --help
rehab --version
rehab --workspace .skill-rehab init --skill ./path/to/target-skill
rehab --workspace .skill-rehab kg-extract --import-nodes
rehab --workspace .skill-rehab kg-audit --format json
rehab --workspace .skill-rehab parole-prep --question "Does the output satisfy user intent?"
rehab --workspace .skill-rehab score --round 0
rehab --workspace .skill-rehab act-route --round 0 --outcome platform_mismatch
rehab --workspace .skill-rehab export-fixed --dest ./rehabbed-skill
rehab --workspace .skill-rehab report --format markdown
```

Use `python <skill-directory>/scripts/rehab.py` in place of `rehab` when not using a launcher. Place global flags (`--workspace`, `--config`, `--output`, `--format`, `--verbose`, `--quiet`, `--dry-run`) before the subcommand. Every subcommand accepts `--help`.

## Four-stage workflow

![Skill Rehab detailed architecture diagram showing inputs, outputs, Causal KG, and The Rehab Parole Board](assets/architecture.png)

1. **See (Intake, Exhaustive Causal KG, and Baseline).** Ask the user for a test prompt or pull one from recent context. If the target skill contains code blocks or scripts, ask whether to execute in a sandbox or in the project repository. Run `rehab kg-extract` to capture every trigger, requirement, step, decision, tool call, and file reference. Build `intake-expectations.md`, a weighted grading rubric (`rubric.json` and `rubric-checklist.md`), and a 12-node-type Causal Knowledge Graph (`causal-kg.json`). Run `rehab kg-audit` until zero loose ends remain. Confirm weights with the user, execute in a clean-room subagent across Anchor, Transfer, and Boundary cases, trace causality backward over the graph, and record the baseline Recovery Score (`v0`).
2. **Understand (Diagnosis and Subjective Verdicts).** Inspect root-cause tags (`MISSING_PREREQUISITE`, `AMBIGUOUS_INSTRUCTION`, `TOOL_FAILURE`, `TRIGGER_MISS`, `SCOPE_DRIFT`, `CONTRADICTORY_RULE`, `UNSATISFIED_REQUIREMENT`) and failed blockers. For subjective, gray-area decisions, convene **The Rehab Parole Board** (five experts connected to one shared `parole-board.jsonld` record, anonymous peer review, and a Chairman on top issuing the binding ruling) after confirming the 11-subagent cost with the user. Write Checklist #2 (`change-checklist.json` and `change-checklist.md`).
3. **Plan (Platform-Aware Research).** Detect the host platform (ChatGPT, Claude, Antigravity, Manus, or Codex) and technologies in the target skill. Load the bundled platform profile in `references/platforms.md`, run targeted web research for the skill stack, and draft `rehab-plan.md`.
4. **Act (Snapshot, Patch or Export, Retest, and Dynamic Routing).** If an edit skill or write permission is active, save a versioned snapshot (`rehab snapshot`) and edit the skill in place (with `rehab rollback` available). If direct skill editing is unavailable, run `rehab export-fixed` to package the complete repaired skill with all scripts, references, assets, and an `INSTALL.md` guide so the user can install it independently. For large skills, use `rehab chunk-inputs` to freeze upstream artifacts and re-run only the failing chunk, then run one full end-to-end check before discharge. Run `rehab act-route` after each action to route dynamically back to **See** (standard retest), **Understand** (new defect, blocker failure, or regression), or **Plan** (platform mismatch or diminishing returns). The skill passes discharge when its Recovery Score reaches the target with zero failed blockers and zero regressions. If the user quits before re-running, `rehab report --quit-early` records that no post-change Recovery Score could be computed.

## Recovery Score breakdown

Each scored round reports an overall Recovery Score from 0 to 100 alongside four sub-scores.

| Sub-score | What it measures |
| --- | --- |
| Triggering | Whether the skill activates on valid prompts and stays inactive on boundary prompts |
| Process Fidelity | Causal Knowledge Graph step coverage and prerequisite order |
| Output Quality | Alignment with user expectations checked via deterministic tests, single judge, or The Rehab Parole Board |
| Efficiency | Penalty for unnecessary steps or bloat flagged in the rubric |

## World-model principles

Skill Rehab applies world-model principles through a symbolic Causal Knowledge Graph (`causal-kg.json`), sandboxed behavioral simulation of the target skill, and a closed See, Understand, Plan, and Act feedback loop.

1. **Causal state model.** `causal-kg.json` records every user need, requirement, step, decision, tool call, artifact, and output with typed causal edges. Backward traversal identifies which missing prerequisite blocked a downstream step.
2. **Sandboxed simulation.** Clean-room subagents run the full skill or a targeted chunk (using frozen upstream artifacts from `rehab chunk-inputs`) to collect real execution traces before computing the Recovery Score.
3. **Closed-loop updates.** Each round snapshots the skill, compares observed traces against prior checks to enforce a regression lock, and routes back to See, Understand, or Plan based on the action result.

## Inspiration and credits

The Rehab Parole Board deliberation model (five independent agents connected to one shared JSON-LD record, anonymous peer review, and a Chairman making the final decision) is inspired by [aiwithremy/claude-skills-llm-council](https://github.com/aiwithremy/claude-skills-llm-council) and [karpathy/llm-council](https://github.com/karpathy/llm-council).

## Status

Version 0.2.0 is a local release verified with `unittest` in the `smk` Conda environment on Python 3.10+. A GitHub Actions CI workflow is included in the GitHub distribution for automated test runs after publishing.

## License

MIT. Copyright (c) 2026 Himanshu Tripathi.
