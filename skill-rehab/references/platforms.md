# Bundled Platform Profiles (Stage 3 — Plan)

Use these profiles during Stage 3 before running live web research. Run live web search when a skill depends on a specific library/framework or when host specifications may have changed.

## 1. ChatGPT (`gpt`)
- **Packaging**: `skills/<skill-name>/SKILL.md` with optional `scripts/`, `references/`, `assets/`.
- **Triggering**: Relies heavily on the YAML `description` field and natural-language intent matching. Vague descriptions cause both trigger misses and false positives.
- **Common failure modes**:
  - Overlong `SKILL.md` (> 400 lines) causes mid-document instructions to be ignored. Move reference material into `references/`.
  - Assuming persistent local shell state across turns or third-party pip packages that are not preinstalled. Prefer Python stdlib scripts.

## 2. Claude (`claude`)
- **Packaging**: `.claude-plugin/plugin.json` plus `skills/<alias>/SKILL.md`. Invoked as `/<plugin>:<alias>` where supported.
- **Triggering**: Combines explicit slash invocation with `description` auto-matching.
- **Common failure modes**:
  - Missing explicit negative triggers ("Do not use for...") leading to over-triggering.
  - Asking multiple unrelated questions at once instead of concise structured prompts.
  - Unbounded subagent fan-out without user confirmation.

## 3. Antigravity (`agy`)
- **Packaging**: Plugin root with `plugin.json`, `skills/<alias>/SKILL.md`, `assets/logo.svg`, and optional `agents/`, `rules/AGENTS.md`, `mcp_config.json`, `hooks.json`. Slash command `/<alias>`.
- **Triggering**: Matches `name` and `description` in `SKILL.md` frontmatter.
- **Common failure modes**:
  - Unknown top-level keys in `plugin.json` (silently discarded).
  - Non-square or non-relative logo paths in `plugin.json` (silently ignored).
  - Skipping clean-room subagent isolation when evaluating another skill.

## 4. Manus (`manus`)
- **Packaging**: Task-oriented skill instructions and reusable shell/Python scripts run inside an isolated Linux sandbox.
- **Common failure modes**:
  - Assuming interactive TTY input in automated scripts. Always support non-interactive flags (`--yes`, `--format json`).
  - Missing deterministic verification commands after file edits.

## 5. Codex (`codex`)
- **Packaging**: `SKILL.md` with companion scripts and local CLI workflows.
- **Common failure modes**:
  - Editing files without running existing test suites or verifying exit codes.
  - Hardcoding OS-specific path separators instead of using `pathlib.Path`.
