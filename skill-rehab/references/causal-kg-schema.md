# Comprehensive Causal KG & Rubric Schemas

All structured state lives inside `.skill-rehab/` (or `--workspace <dir>`).

## 1. Exhaustive Node Taxonomy (`causal-kg.json`)
Every requirement, clause, decision, artifact, and output must be modeled so no loose end survives.

| Node Type | What it represents |
| --- | --- |
| `user_need` | Explicit or implicit user goal |
| `requirement` | Hard rule, constraint, format spec, or negative boundary |
| `trigger` | Skill activation condition or non-trigger boundary |
| `input` | User prompt, file, or memory/context item |
| `prerequisite` | Environment variable, tool, dependency, or prior state |
| `instruction` | Specific clause in `SKILL.md` or `references/` (with `source_ref`) |
| `step` | Concrete procedural action the agent performs |
| `decision` | Conditional branch, gate, or user confirmation |
| `tool_call` | External tool, script, subagent, or Rehab Council call |
| `artifact` | Intermediate file, draft, JSON state, or snapshot |
| `check` | Rubric verification node |
| `output` | Final user-facing deliverable or refusal |

## 2. Causal Edge Taxonomy
`requires`, `enables`, `produces`, `consumes`, `triggers`, `blocks`, `validates`, `satisfies`, `constrains`, `influences`, `contradicts`.

## 3. Automated Python Helpers
- `rehab kg-extract [--import-nodes]`: Scans `SKILL.md` and `references/*.md` to extract candidate triggers, requirements, numbered steps, decision branches, tool calls, and file artifacts with exact `file:Lline` `source_ref` pointers.
- `rehab kg-audit`: Enforces zero loose ends before grading. Checks:
  1. Orphan nodes (zero incoming and zero outgoing edges)
  2. Unwired `user_need` / `requirement` nodes with no path to an `output`
  3. Unchecked `user_need` / `requirement` nodes with no `validates` edge or rubric link
  4. Dead-end required `step`, `artifact`, or `tool_call` nodes that never reach an `output` or `check`
  5. Unmapped checks in `rubric.json`
  6. `contradicts` edges between conflicting skill instructions
  7. Dependency cycles on `requires` edges
- `rehab kg-export [--round N]`: Exports `causal-kg.mmd` (Mermaid `flowchart TD`) with optional trace coloring (`RAN_OK` green, `FAILED` red, `NOT_RUN` amber).

## 4. Root-Cause Tags
Assigned during `rehab trace` backward traversal or refined in Stage 2:
- `MISSING_PREREQUISITE`
- `AMBIGUOUS_INSTRUCTION`
- `TOOL_FAILURE`
- `TRIGGER_MISS`
- `SCOPE_DRIFT`
- `CONTRADICTORY_RULE`
- `UNSATISFIED_REQUIREMENT`
