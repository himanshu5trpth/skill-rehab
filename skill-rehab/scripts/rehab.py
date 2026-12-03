#!/usr/bin/env python3
"""Skill Rehab CLI (rehab) - Test, evaluate, and iteratively improve AI skills.

Stdlib-only Python 3.10+ runtime managing:
- Intake & code-block detection (sandbox vs project repo prompt)
- Comprehensive Causal Knowledge Graph (12 node types, 11 edge types)
- Automated skill clause extractor (`kg-extract`) so no requirement is missed
- Zero-loose-ends graph auditor (`kg-audit`) checking orphans, dead ends, cycles,
  unchecked requirements, contradictions, and rubric coverage
- Mermaid/DOT graph export (`kg-export`)
- Grading Rubric (weighted checks, blockers, 4 sub-scores)
- Clean-room trace ingestion, backward causal root-cause tracing & regression lock
- Generalized Rehab Council prompt packet builder (5 advisors + peer review + chairman)
- Versioned skill snapshots, rollback, and standalone installable export (`export-fixed`)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VERSION = "0.2.0"
DEFAULT_TARGET_SCORE = 85.0
DEFAULT_MAX_ROUNDS = 4
DIMINISHING_DELTA = 2.0

VALID_PLATFORMS = ("auto", "gpt", "claude", "agy", "manus", "codex")
VALID_NODE_TYPES = (
    "user_need",
    "requirement",
    "trigger",
    "input",
    "prerequisite",
    "instruction",
    "step",
    "decision",
    "tool_call",
    "artifact",
    "check",
    "output",
)
VALID_EDGE_TYPES = (
    "requires",
    "enables",
    "produces",
    "consumes",
    "triggers",
    "blocks",
    "validates",
    "satisfies",
    "constrains",
    "influences",
    "contradicts",
)
VALID_CATEGORIES = ("triggering", "process_fidelity", "output_quality", "efficiency")
VALID_TIERS = ("deterministic", "single_judge", "parole_board")
VALID_ACT_OUTCOMES = (
    "retest",
    "regression",
    "new_defect",
    "blocker_failed",
    "platform_mismatch",
    "diminishing_returns",
    "target_met",
    "quit_early",
)
VALID_NECESSITY = ("required", "optional", "unnecessary")
VALID_ROOT_CAUSES = (
    "MISSING_PREREQUISITE",
    "AMBIGUOUS_INSTRUCTION",
    "TOOL_FAILURE",
    "TRIGGER_MISS",
    "SCOPE_DRIFT",
    "CONTRADICTORY_RULE",
    "UNSATISFIED_REQUIREMENT",
    "UNKNOWN",
)

QUIPS = {
    "init": "Patient admitted. Please leave all hallucinated confidence at the front desk.",
    "score_pass": "Recovery Score cleared target. Patient is stable enough to rejoin production.",
    "score_fail": "Diagnosis confirmed: still wobbly. Keep the patient on the rehab plan.",
    "blocker": "Score looks cute, but a blocker failed. No early discharge on my watch.",
    "regression": "Regression alert! Your fix broke something that used to work. Classic.",
    "diminishing": "Diminishing returns detected (<2 pts across two rounds). Stop poking it.",
    "rollback": "Time machine engaged. Pretend that last edit never happened.",
    "quit": "Against medical advice: post-change Recovery Score cannot be computed without a re-run.",
    "audit_pass": "Zero loose ends. Every requirement, step, and check is wired end to end.",
    "audit_fail": "Loose ends found in the Causal KG. Tie up every requirement before grading.",
    "export_fixed": "Repaired skill boxed with all necessities and install instructions. Ready to ship.",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Missing state file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict[str, Any], dry_run: bool = False) -> None:
    if dry_run:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_text(path: Path, content: str, dry_run: bool = False) -> None:
    if dry_run:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def scan_skill_directory(skill_path: Path) -> dict[str, Any]:
    """Inspect a skill file or directory for scripts, fenced code blocks, and platform hints."""
    files: list[Path] = []
    if skill_path.is_file():
        files = [skill_path]
        root = skill_path.parent
    elif skill_path.is_dir():
        root = skill_path
        for p in sorted(skill_path.rglob("*")):
            if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts:
                files.append(p)
    else:
        raise FileNotFoundError(f"Skill path does not exist: {skill_path}")

    script_exts = {".py", ".sh", ".ps1", ".cmd", ".bat", ".js", ".ts", ".rb"}
    script_files: list[str] = []
    code_block_files: list[str] = []
    detected_platforms: set[str] = set()
    detected_tech: set[str] = set()

    code_fence_re = re.compile(r"```([a-zA-Z0-9_+-]*)")

    for f in files:
        rel = str(f.relative_to(root)).replace("\\", "/")
        if f.suffix.lower() in script_exts:
            script_files.append(rel)
            detected_tech.add(f.suffix.lower().lstrip("."))
        if f.name == "plugin.json":
            if ".claude-plugin" in f.parts:
                detected_platforms.add("claude")
            else:
                detected_platforms.add("agy")
        if ".agents" in f.parts:
            detected_platforms.add("agy")

        if f.suffix.lower() in {".md", ".txt", ".json", ".yaml", ".yml"}:
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            matches = code_fence_re.findall(text)
            if matches:
                code_block_files.append(rel)
                for lang in matches:
                    lang_clean = lang.strip().lower()
                    if lang_clean:
                        detected_tech.add(lang_clean)
            lower = text.lower()
            for hint, plat in (
                ("claude", "claude"),
                ("chatgpt", "gpt"),
                ("antigravity", "agy"),
                ("manus", "manus"),
                ("codex", "codex"),
            ):
                if hint in lower:
                    detected_platforms.add(plat)

    has_executable_code = bool(script_files or code_block_files)
    return {
        "root": str(root.resolve()),
        "file_count": len(files),
        "files": [str(f.relative_to(root)).replace("\\", "/") for f in files],
        "script_files": script_files,
        "code_block_files": code_block_files,
        "has_executable_code": has_executable_code,
        "detected_platforms": sorted(detected_platforms),
        "detected_tech": sorted(detected_tech),
    }


def extract_skill_clauses(skill_path: Path) -> dict[str, Any]:
    """Parse SKILL.md and markdown references into candidate Causal KG nodes so no clause is missed."""
    md_files: list[Path] = []
    if skill_path.is_file():
        md_files = [skill_path]
        root = skill_path.parent
    else:
        root = skill_path
        for p in sorted(skill_path.rglob("*.md")):
            if ".git" not in p.parts and ".skill-rehab" not in p.parts:
                md_files.append(p)

    candidates: list[dict[str, Any]] = []
    idx = 1

    req_re = re.compile(r"\b(must|never|always|required|do not|shall|cannot|mandatory|only if)\b", re.I)
    dec_re = re.compile(r"^\s*(?:[-*]|\d+\.)?\s*(if|when|unless|otherwise|ask the user)\b", re.I)
    step_re = re.compile(r"^\s*(\d+)\.\s+(.+)$")
    trig_re = re.compile(r"^(description|trigger|triggers)\s*:\s*(.+)$", re.I)
    tool_re = re.compile(r"`([a-zA-Z0-9_./-]+\.(?:py|sh|cmd|json|yaml|yml|md))`")

    for md in md_files:
        rel = str(md.relative_to(root)).replace("\\", "/")
        lines = md.read_text(encoding="utf-8", errors="ignore").splitlines()
        in_code = False
        for lineno, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if stripped.startswith("```"):
                in_code = not in_code
                continue
            if in_code or not stripped:
                continue

            source_ref = f"{rel}:L{lineno}"
            m_trig = trig_re.match(stripped)
            if m_trig:
                candidates.append(
                    {
                        "id": f"ext_{idx:03d}",
                        "type": "trigger",
                        "label": stripped[:140],
                        "source_ref": source_ref,
                        "necessary": True,
                    }
                )
                idx += 1
                continue

            m_step = step_re.match(raw)
            if m_step:
                candidates.append(
                    {
                        "id": f"ext_{idx:03d}",
                        "type": "step",
                        "label": m_step.group(2).strip()[:140],
                        "source_ref": source_ref,
                        "necessary": True,
                    }
                )
                idx += 1
            elif dec_re.match(stripped):
                candidates.append(
                    {
                        "id": f"ext_{idx:03d}",
                        "type": "decision",
                        "label": stripped[:140],
                        "source_ref": source_ref,
                        "necessary": True,
                    }
                )
                idx += 1
            elif req_re.search(stripped):
                candidates.append(
                    {
                        "id": f"ext_{idx:03d}",
                        "type": "requirement",
                        "label": stripped[:140],
                        "source_ref": source_ref,
                        "necessary": True,
                    }
                )
                idx += 1

            for art in tool_re.findall(stripped):
                ntype = "tool_call" if art.endswith((".py", ".sh", ".cmd")) else "artifact"
                candidates.append(
                    {
                        "id": f"ext_{idx:03d}",
                        "type": ntype,
                        "label": f"Reference to {art}",
                        "source_ref": source_ref,
                        "necessary": True,
                    }
                )
                idx += 1

    return {
        "files_scanned": [str(p.relative_to(root)).replace("\\", "/") for p in md_files],
        "candidate_count": len(candidates),
        "candidates": candidates,
    }


def audit_kg(kg: dict[str, Any], rubric: dict[str, Any]) -> dict[str, Any]:
    """Enforce zero loose ends across the Causal KG and grading Rubric."""
    nodes = {n["id"]: n for n in kg.get("nodes", [])}
    edges = kg.get("edges", [])

    in_deg = {nid: 0 for nid in nodes}
    out_deg = {nid: 0 for nid in nodes}
    adj_all: dict[str, list[tuple[str, str]]] = {nid: [] for nid in nodes}
    adj_req: dict[str, list[str]] = {nid: [] for nid in nodes}
    contradictions: list[dict[str, Any]] = []

    for e in edges:
        s, t, et = e["source"], e["target"], e["type"]
        if s in out_deg:
            out_deg[s] += 1
            adj_all[s].append((t, et))
        if t in in_deg:
            in_deg[t] += 1
        if et == "requires" and s in adj_req and t in nodes:
            adj_req[s].append(t)
        if et == "contradicts":
            contradictions.append(e)

    # 1. Orphan nodes (no incoming and no outgoing edges)
    orphans = [nid for nid in nodes if in_deg[nid] == 0 and out_deg[nid] == 0]

    # Helper: BFS reachability in directed graph
    def can_reach_type(start: str, target_types: set[str], reverse: bool = False) -> bool:
        visited: set[str] = {start}
        q: deque[str] = deque([start])
        rev_adj: dict[str, list[str]] = {nid: [] for nid in nodes}
        if reverse:
            for e in edges:
                if e["target"] in rev_adj and e["source"] in nodes:
                    rev_adj[e["target"]].append(e["source"])
        while q:
            curr = q.popleft()
            if curr != start and nodes[curr]["type"] in target_types:
                return True
            nbrs = rev_adj[curr] if reverse else [t for t, _ in adj_all[curr]]
            for nxt in nbrs:
                if nxt in nodes and nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        return False

    # 2. Requirements & user needs must connect to an output and be validated by a check
    unwired_requirements: list[str] = []
    unchecked_requirements: list[str] = []
    validated_nodes = {e["target"] for e in edges if e["type"] == "validates"}
    rubric_linked_nodes = {c.get("kg_node") for c in rubric.get("checks", []) if c.get("kg_node")}

    for nid, node in nodes.items():
        if node["type"] in ("user_need", "requirement"):
            reaches_out = can_reach_type(nid, {"output"}) or can_reach_type(nid, {"output"}, reverse=True)
            if not reaches_out:
                unwired_requirements.append(nid)
            if nid not in validated_nodes and nid not in rubric_linked_nodes:
                unchecked_requirements.append(nid)

    # 3. Dead-end required steps or artifacts that never reach an output or check
    dead_ends: list[str] = []
    for nid, node in nodes.items():
        if node["type"] in ("step", "artifact", "tool_call") and node.get("necessary", True):
            if not can_reach_type(nid, {"output", "check"}):
                dead_ends.append(nid)

    # 4. Unmapped rubric checks
    unmapped_checks = [
        c["id"]
        for c in rubric.get("checks", [])
        if not c.get("kg_node") or c.get("kg_node") not in nodes
    ]

    # 5. Cycle detection on `requires` edges
    color: dict[str, int] = {nid: 0 for nid in nodes}
    cycles: list[list[str]] = []

    def dfs(u: str, stack: list[str]) -> None:
        color[u] = 1
        stack.append(u)
        for v in adj_req.get(u, []):
            if color[v] == 1:
                idx = stack.index(v)
                cycles.append(stack[idx:] + [v])
            elif color[v] == 0:
                dfs(v, stack)
        stack.pop()
        color[u] = 2

    for nid in nodes:
        if color[nid] == 0:
            dfs(nid, [])

    loose_end_count = (
        len(orphans)
        + len(unwired_requirements)
        + len(unchecked_requirements)
        + len(dead_ends)
        + len(unmapped_checks)
        + len(contradictions)
        + len(cycles)
    )
    passed = loose_end_count == 0 and len(nodes) > 0
    return {
        "passed": passed,
        "quip": QUIPS["audit_pass"] if passed else QUIPS["audit_fail"],
        "total_nodes": len(nodes),
        "total_edges": len(edges),
        "loose_end_count": loose_end_count,
        "orphans": orphans,
        "unwired_requirements": unwired_requirements,
        "unchecked_requirements": unchecked_requirements,
        "dead_end_steps_or_artifacts": dead_ends,
        "unmapped_rubric_checks": unmapped_checks,
        "contradictions": contradictions,
        "requires_cycles": cycles,
    }


def export_kg_mermaid(kg: dict[str, Any], trace: dict[str, Any] | None = None) -> str:
    """Export Causal KG to Mermaid flowchart TD with optional trace status colors."""
    diag_map: dict[str, str] = {}
    if trace and "backtrace" in trace:
        for d in trace["backtrace"].get("diagnostics", []):
            diag_map[d["node_id"]] = d["status"]

    lines = ["flowchart TD"]
    for n in kg.get("nodes", []):
        nid = n["id"]
        label = f"{n['type'].upper()}: {n['label']}".replace('"', "'")
        lines.append(f'  {nid}["{label}"]')
        st = diag_map.get(nid)
        if st == "RAN_OK":
            lines.append(f"  style {nid} fill:#14532d,stroke:#22c55e,color:#f8fafc")
        elif st == "FAILED":
            lines.append(f"  style {nid} fill:#7f1d1d,stroke:#ef4444,color:#f8fafc")
        elif st == "NOT_RUN":
            lines.append(f"  style {nid} fill:#78350f,stroke:#f59e0b,color:#f8fafc")

    for e in kg.get("edges", []):
        arrow = "-.->" if e["type"] in ("influences", "contradicts") else "-->"
        lines.append(f"  {e['source']} {arrow}|{e['type']}| {e['target']}")
    return "\n".join(lines) + "\n"


def take_snapshot(skill_path: Path, workspace: Path, label: str, dry_run: bool = False) -> dict[str, Any]:
    snap_dir = workspace / "snapshots" / label
    meta = {
        "label": label,
        "timestamp": utc_now(),
        "source": str(skill_path.resolve()),
        "snapshot_path": str(snap_dir.resolve()),
    }
    if not dry_run:
        if snap_dir.exists():
            shutil.rmtree(snap_dir)
        snap_dir.parent.mkdir(parents=True, exist_ok=True)
        if skill_path.is_dir():
            shutil.copytree(
                skill_path,
                snap_dir,
                ignore=shutil.ignore_patterns(".git", "__pycache__", ".skill-rehab"),
            )
        else:
            snap_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(skill_path, snap_dir / skill_path.name)
    return meta


def render_rubric_md(rubric: dict[str, Any]) -> str:
    lines = [
        "# Skill Rehab — Grading Rubric Checklist",
        "",
        f"- **Target Recovery Score**: `{rubric.get('target_score', DEFAULT_TARGET_SCORE)}/100`",
        f"- **Weight Mode**: `{rubric.get('weight_mode', 'equal')}`",
        "",
        "| ID | Feature / Check | Category | Necessity | Tier | Blocker | Weight | KG Node |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in rubric.get("checks", []):
        lines.append(
            f"| `{item['id']}` | {item['title']} | `{item['category']}` | "
            f"`{item['necessity']}` | `{item['tier']}` | "
            f"{'YES' if item.get('blocker') else 'no'} | {item['weight']} | "
            f"`{item.get('kg_node', '-')}` |"
        )
    if not rubric.get("checks"):
        lines.append("| - | _No checks added yet. Use `rehab add-check`._ | - | - | - | - | - | - |")
    lines.append("")
    return "\n".join(lines)


def render_changes_md(changes: dict[str, Any]) -> str:
    lines = [
        "# Skill Rehab — Change Checklist (Checklist #2)",
        "",
        "| ID | Priority | KG Node | Root Cause | Target File | Fix Summary | Status |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in changes.get("items", []):
        lines.append(
            f"| `{item['id']}` | `{item['priority']}` | `{item['kg_node']}` | "
            f"`{item['root_cause']}` | `{item['target_file']}` | "
            f"{item['summary']} | `{item['status']}` |"
        )
    if not changes.get("items"):
        lines.append("| - | - | - | - | - | _No changes logged yet._ | - |")
    lines.append("")
    return "\n".join(lines)


def backtrace_kg(kg: dict[str, Any], executed_ids: set[str], failed_ids: set[str]) -> dict[str, Any]:
    """Trace backward across causal edges to identify why nodes did not run or failed."""
    nodes = {n["id"]: n for n in kg.get("nodes", [])}
    incoming_deps: dict[str, list[str]] = {nid: [] for nid in nodes}
    contradicted: set[str] = set()

    for edge in kg.get("edges", []):
        src, dst, etype = edge["source"], edge["target"], edge["type"]
        if dst in incoming_deps and etype in ("requires", "blocks", "enables", "consumes", "triggers"):
            incoming_deps[dst].append(src)
        if etype == "contradicts":
            contradicted.add(src)
            contradicted.add(dst)

    diagnostics: list[dict[str, Any]] = []
    for nid, node in nodes.items():
        if nid in executed_ids and nid not in failed_ids:
            status = "RAN_OK"
            root_cause = None
            missing_upstream: list[str] = []
        else:
            status = "FAILED" if nid in failed_ids else "NOT_RUN"
            visited: set[str] = set()
            q: deque[str] = deque(incoming_deps.get(nid, []))
            missing_upstream = []
            while q:
                curr = q.popleft()
                if curr in visited:
                    continue
                visited.add(curr)
                if curr not in executed_ids or curr in failed_ids:
                    missing_upstream.append(curr)
                    for prev in incoming_deps.get(curr, []):
                        if prev not in visited:
                            q.append(prev)
            if nid in contradicted:
                root_cause = "CONTRADICTORY_RULE"
            elif missing_upstream:
                root_cause = "MISSING_PREREQUISITE"
            elif node["type"] in ("input", "trigger"):
                root_cause = "TRIGGER_MISS"
            elif node["type"] in ("user_need", "requirement"):
                root_cause = "UNSATISFIED_REQUIREMENT"
            elif status == "FAILED":
                root_cause = "TOOL_FAILURE"
            else:
                root_cause = "AMBIGUOUS_INSTRUCTION"

        diagnostics.append(
            {
                "node_id": nid,
                "label": node["label"],
                "type": node["type"],
                "source_ref": node.get("source_ref", ""),
                "status": status,
                "missing_upstream": missing_upstream,
                "root_cause": root_cause,
            }
        )

    total = len(nodes)
    ran_ok = sum(1 for d in diagnostics if d["status"] == "RAN_OK")
    coverage = round((ran_ok / total) * 100.0, 2) if total else 0.0
    return {
        "total_nodes": total,
        "ran_ok": ran_ok,
        "not_run": sum(1 for d in diagnostics if d["status"] == "NOT_RUN"),
        "failed": sum(1 for d in diagnostics if d["status"] == "FAILED"),
        "kg_coverage_pct": coverage,
        "diagnostics": diagnostics,
    }


def compute_chunk_inputs(kg: dict[str, Any], target_node: str) -> dict[str, Any]:
    """Find minimal upstream nodes/artifacts needed to run a localized chunk around target_node."""
    nodes = {n["id"]: n for n in kg.get("nodes", [])}
    if target_node not in nodes:
        raise ValueError(f"Unknown KG node: {target_node}")

    incoming: dict[str, list[tuple[str, str]]] = {nid: [] for nid in nodes}
    for edge in kg.get("edges", []):
        if edge["target"] in incoming and edge["type"] in ("requires", "produces", "consumes", "enables"):
            incoming[edge["target"]].append((edge["source"], edge["type"]))

    direct_inputs = [src for src, _ in incoming.get(target_node, [])]
    all_upstream: list[str] = []
    visited: set[str] = set()
    q: deque[str] = deque(direct_inputs)
    while q:
        curr = q.popleft()
        if curr in visited:
            continue
        visited.add(curr)
        all_upstream.append(curr)
        for prev, _ in incoming.get(curr, []):
            if prev not in visited:
                q.append(prev)

    frozen_artifacts = [
        {"id": nid, "label": nodes[nid]["label"], "type": nodes[nid]["type"]}
        for nid in direct_inputs
        if nid in nodes
    ]
    return {
        "target_node": target_node,
        "target_label": nodes[target_node]["label"],
        "freeze_these_direct_inputs": frozen_artifacts,
        "full_upstream_chain": all_upstream,
    }


def compute_recovery_score(
    rubric: dict[str, Any],
    trace_results: dict[str, Any],
    prior_round: dict[str, Any] | None,
    round_num: int,
    max_rounds: int,
    prior_scores: list[float],
) -> dict[str, Any]:
    checks = rubric.get("checks", [])
    check_scores: dict[str, float] = trace_results.get("check_scores", {})
    if not checks:
        raise ValueError("Rubric has no checks. Add checks with `rehab add-check` before scoring.")

    cat_weighted_sum: dict[str, float] = {c: 0.0 for c in VALID_CATEGORIES}
    cat_weight_total: dict[str, float] = {c: 0.0 for c in VALID_CATEGORIES}

    total_weighted = 0.0
    total_weight = 0.0
    failed_blockers: list[str] = []
    regressions: list[str] = []
    per_check: list[dict[str, Any]] = []

    prior_map: dict[str, float] = {}
    if prior_round:
        for item in prior_round.get("per_check", []):
            prior_map[item["id"]] = float(item["score"])

    for chk in checks:
        cid = chk["id"]
        w = float(chk.get("weight", 1.0))
        cat = chk["category"]
        raw = float(check_scores.get(cid, 0.0))
        raw = max(0.0, min(1.0, raw))
        passed = raw >= 0.7

        total_weighted += raw * w
        total_weight += w
        cat_weighted_sum[cat] += raw * w
        cat_weight_total[cat] += w

        if chk.get("blocker") and not passed:
            failed_blockers.append(cid)

        if cid in prior_map and prior_map[cid] >= 0.7 and raw < 0.7:
            regressions.append(cid)

        per_check.append(
            {
                "id": cid,
                "title": chk["title"],
                "category": cat,
                "weight": w,
                "score": round(raw, 3),
                "passed": passed,
                "blocker": bool(chk.get("blocker", False)),
            }
        )

    overall = round((total_weighted / total_weight) * 100.0, 2) if total_weight else 0.0
    sub_scores = {
        cat: round((cat_weighted_sum[cat] / cat_weight_total[cat]) * 100.0, 2)
        if cat_weight_total[cat] > 0
        else None
        for cat in VALID_CATEGORIES
    }

    target = float(rubric.get("target_score", DEFAULT_TARGET_SCORE))
    diminishing = False
    if len(prior_scores) >= 2:
        d1 = overall - prior_scores[-1]
        d2 = prior_scores[-1] - prior_scores[-2]
        if d1 < DIMINISHING_DELTA and d2 < DIMINISHING_DELTA:
            diminishing = True

    passed_target = overall >= target and len(failed_blockers) == 0 and len(regressions) == 0
    if passed_target:
        stop_reason = "TARGET_MET"
        next_stage = "DISCHARGE"
        quip = QUIPS["score_pass"]
    elif regressions:
        stop_reason = "REGRESSION_LOCK"
        next_stage = "UNDERSTAND"
        quip = QUIPS["regression"]
    elif failed_blockers and overall >= target:
        stop_reason = "BLOCKER_FAILED"
        next_stage = "UNDERSTAND"
        quip = QUIPS["blocker"]
    elif round_num >= max_rounds:
        stop_reason = "MAX_ROUNDS_REACHED"
        next_stage = "STOP_OR_EXTEND"
        quip = QUIPS["score_fail"]
    elif diminishing:
        stop_reason = "DIMINISHING_RETURNS"
        next_stage = "PLAN"
        quip = QUIPS["diminishing"]
    else:
        stop_reason = "CONTINUE"
        next_stage = "SEE"
        quip = QUIPS["score_fail"]

    return {
        "round": round_num,
        "timestamp": utc_now(),
        "recovery_score": overall,
        "target_score": target,
        "sub_scores": sub_scores,
        "failed_blockers": failed_blockers,
        "regressions": regressions,
        "passed": passed_target,
        "stop_reason": stop_reason,
        "next_stage": next_stage,
        "quip": quip,
        "per_check": per_check,
    }


def build_parole_board_packet(question: str, context: str, item_id: str | None) -> dict[str, Any]:
    advisors = [
        {
            "id": "agent_contrarian",
            "name": "The Contrarian",
            "lens": "Assume the skill or fix has a hidden failure mode, edge case, or silent hallucination risk. Find what breaks.",
        },
        {
            "id": "agent_outsider",
            "name": "The Outsider",
            "lens": "Read the skill with zero prior context. Catch jargon, missing prerequisites, and ambiguous steps.",
        },
        {
            "id": "agent_platform",
            "name": "The Platform Specialist",
            "lens": "Check host-specific limits: trigger descriptions, frontmatter rules, tool constraints, and context budgets.",
        },
        {
            "id": "agent_first_principles",
            "name": "The First Principles Thinker",
            "lens": "Strip away surface patches. Ask whether the skill solves the real user intent or needs structural simplification.",
        },
        {
            "id": "agent_executor",
            "name": "The Executor",
            "lens": "Find the smallest concrete edit that raises Recovery Score without adding bloat or regressions.",
        },
    ]
    return {
        "@context": "https://schema.org",
        "@type": "RehabParoleBoardSession",
        "name": "The Rehab Parole Board",
        "purpose": "Binding verdicts on subjective, gray-area skill evaluation and design decisions",
        "item_id": item_id,
        "shared_state_file": "parole-board.jsonld",
        "chairman_role": "Chairman (Chief Warden)",
        "estimated_subagents": 11,
        "confirmation_required": True,
        "confirmation_prompt": "Convene The Rehab Parole Board for a subjective ruling (11 subagents: 5 experts, 5 anonymous peer reviewers, 1 Chairman via shared parole-board.jsonld)?",
        "framed_question": question,
        "context": context,
        "advisors": advisors,
        "peer_review_questions": [
            "Which expert judgment is strongest on this subjective call and why?",
            "Which response has the biggest blind spot?",
            "What did all five experts miss?",
        ],
        "chairman_sections": [
            "Where the Parole Board Agrees",
            "Where the Parole Board Clashes",
            "Blind Spots Caught",
            "The Binding Verdict (Parole Granted / Denied or Exact Fix)",
            "The One Thing to Do First",
        ],
    }


def route_after_action(outcome: str, round_num: int, notes: str = "") -> dict[str, Any]:
    """Route dynamically from Stage 4 (Act) to See, Understand, Plan, Discharge, or Quit."""
    mapping = {
        "retest": ("SEE", "Run clean-room retest on updated skill or chunk and ingest trace."),
        "regression": ("UNDERSTAND", "Regression detected. Inspect causal back-trace, consider rollback, and update Change Checklist."),
        "new_defect": ("UNDERSTAND", "Action exposed a new root cause. Re-diagnose and convene The Rehab Parole Board if subjective."),
        "blocker_failed": ("UNDERSTAND", "Blocker still failing. Re-diagnose root cause before patching again."),
        "platform_mismatch": ("PLAN", "Fix failed due to host platform constraints. Re-check platforms.md and research a new fix plan."),
        "diminishing_returns": ("PLAN", "Score gain plateaued (<2 pts across two rounds). Redesign fix strategy in Stage 3 Plan."),
        "target_met": ("DISCHARGE", "Recovery Score >= target with zero blockers and zero regressions. Grant parole and export."),
        "quit_early": ("QUIT_EARLY", QUIPS["quit"]),
    }
    if outcome not in mapping:
        raise ValueError(f"Unsupported action outcome: {outcome}")
    next_stage, reason = mapping[outcome]
    return {
        "round": round_num,
        "timestamp": utc_now(),
        "outcome": outcome,
        "next_stage": next_stage,
        "reason": reason,
        "notes": notes,
    }


def emit_output(payload: Any, fmt: str, output_path: str | None, dry_run: bool, quiet: bool) -> None:
    if fmt == "json":
        text = json.dumps(payload, indent=2, ensure_ascii=False)
    elif fmt == "markdown" and isinstance(payload, dict) and "markdown" in payload:
        text = payload["markdown"]
    else:
        if isinstance(payload, dict):
            lines = []
            for k, v in payload.items():
                if k == "markdown":
                    continue
                if isinstance(v, (dict, list)):
                    lines.append(f"{k}: {json.dumps(v, ensure_ascii=False)}")
                else:
                    lines.append(f"{k}: {v}")
            text = "\n".join(lines)
        else:
            text = str(payload)

    if output_path and not dry_run:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_text(text + "\n", encoding="utf-8")

    if not quiet:
        print(text)


# --- Subcommand Handlers ---


def cmd_init(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    skill_path = Path(args.skill)
    scan = scan_skill_directory(skill_path)

    platform = args.platform
    if platform == "auto":
        if len(scan["detected_platforms"]) == 1:
            platform = scan["detected_platforms"][0]
        else:
            platform = "unknown"

    execution_mode = args.execution_mode
    needs_exec_prompt = scan["has_executable_code"] and execution_mode == "ask"

    snap = take_snapshot(skill_path, ws, "v0", dry_run=args.dry_run)
    case_state = {
        "version": VERSION,
        "created_at": utc_now(),
        "skill_path": str(skill_path.resolve()),
        "platform": platform,
        "target_score": args.target_score,
        "max_rounds": args.max_rounds,
        "execution_mode": execution_mode,
        "edit_mode": args.edit_mode,
        "needs_execution_mode_prompt": needs_exec_prompt,
        "scan": scan,
        "snapshots": [snap],
        "rounds": [],
    }
    rubric = {
        "target_score": args.target_score,
        "weight_mode": "equal",
        "weights_confirmed": False,
        "checks": [],
    }
    kg = {"nodes": [], "edges": []}
    changes = {"items": []}

    write_json(ws / "case.json", case_state, dry_run=args.dry_run)
    write_json(ws / "rubric.json", rubric, dry_run=args.dry_run)
    write_json(ws / "causal-kg.json", kg, dry_run=args.dry_run)
    write_json(ws / "change-checklist.json", changes, dry_run=args.dry_run)
    write_text(ws / "rubric-checklist.md", render_rubric_md(rubric), dry_run=args.dry_run)
    write_text(ws / "change-checklist.md", render_changes_md(changes), dry_run=args.dry_run)

    return {
        "status": "admitted",
        "quip": QUIPS["init"],
        "workspace": str(ws.resolve()),
        "skill_path": str(skill_path.resolve()),
        "platform": platform,
        "edit_mode": args.edit_mode,
        "has_executable_code": scan["has_executable_code"],
        "needs_execution_mode_prompt": needs_exec_prompt,
        "snapshot": "v0",
        "dry_run": args.dry_run,
    }


def cmd_kg_extract(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    case = read_json(ws / "case.json")
    skill_path = Path(args.skill) if args.skill else Path(case["skill_path"])
    extracted = extract_skill_clauses(skill_path)

    if args.import_nodes and not args.dry_run:
        kg = read_json(ws / "causal-kg.json")
        existing = {n["id"] for n in kg["nodes"]}
        added = 0
        for cand in extracted["candidates"]:
            if cand["id"] not in existing:
                kg["nodes"].append(cand)
                existing.add(cand["id"])
                added += 1
        write_json(ws / "causal-kg.json", kg, dry_run=args.dry_run)
        extracted["imported_count"] = added

    write_json(ws / "kg-extracted-clauses.json", extracted, dry_run=args.dry_run)
    return extracted


def cmd_kg_audit(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    kg = read_json(ws / "causal-kg.json")
    rubric = read_json(ws / "rubric.json")
    report = audit_kg(kg, rubric)
    write_json(ws / "kg-audit.json", report, dry_run=args.dry_run)
    return report


def cmd_kg_export(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    kg = read_json(ws / "causal-kg.json")
    trace = None
    if args.round is not None:
        tpath = ws / f"trace-v{args.round}.json"
        if tpath.exists():
            trace = read_json(tpath)
    mermaid = export_kg_mermaid(kg, trace)
    if not args.dry_run:
        write_text(ws / "causal-kg.mmd", mermaid)
    return {"status": "exported", "format": "mermaid", "markdown": f"```mermaid\n{mermaid}```\n"}


def cmd_add_node(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    kg = read_json(ws / "causal-kg.json")
    nodes = [n for n in kg["nodes"] if n["id"] != args.id]
    node = {
        "id": args.id,
        "type": args.type,
        "label": args.label,
        "source_ref": args.source_ref or "",
        "necessary": not args.optional,
    }
    nodes.append(node)
    kg["nodes"] = nodes
    write_json(ws / "causal-kg.json", kg, dry_run=args.dry_run)
    return {"status": "node_saved", "node": node, "total_nodes": len(nodes)}


def cmd_add_edge(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    kg = read_json(ws / "causal-kg.json")
    node_ids = {n["id"] for n in kg["nodes"]}
    if args.source not in node_ids or args.target not in node_ids:
        raise ValueError(f"Both source ({args.source}) and target ({args.target}) must exist in causal-kg.json")
    edge = {"source": args.source, "target": args.target, "type": args.type}
    if edge not in kg["edges"]:
        kg["edges"].append(edge)
    write_json(ws / "causal-kg.json", kg, dry_run=args.dry_run)
    return {"status": "edge_saved", "edge": edge, "total_edges": len(kg["edges"])}


def cmd_add_check(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    rubric = read_json(ws / "rubric.json")
    checks = [c for c in rubric["checks"] if c["id"] != args.id]
    item = {
        "id": args.id,
        "title": args.title,
        "category": args.category,
        "necessity": args.necessity,
        "tier": args.tier,
        "blocker": bool(args.blocker),
        "weight": float(args.weight),
        "kg_node": args.kg_node,
    }
    checks.append(item)
    rubric["checks"] = checks
    write_json(ws / "rubric.json", rubric, dry_run=args.dry_run)
    md = render_rubric_md(rubric)
    write_text(ws / "rubric-checklist.md", md, dry_run=args.dry_run)
    return {"status": "check_saved", "check": item, "total_checks": len(checks), "markdown": md}


def cmd_set_weights(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    rubric = read_json(ws / "rubric.json")
    if args.equal:
        for chk in rubric["checks"]:
            chk["weight"] = 1.0
        rubric["weight_mode"] = "equal"
    else:
        weights_map: dict[str, float] = {}
        for pair in args.weight or []:
            if "=" not in pair:
                raise ValueError(f"Invalid --weight format '{pair}'. Use CHECK_ID=NUMBER.")
            cid, val = pair.split("=", 1)
            weights_map[cid.strip()] = float(val.strip())
        for chk in rubric["checks"]:
            if chk["id"] in weights_map:
                chk["weight"] = weights_map[chk["id"]]
        rubric["weight_mode"] = "weighted"
    if args.confirm:
        rubric["weights_confirmed"] = True
    write_json(ws / "rubric.json", rubric, dry_run=args.dry_run)
    md = render_rubric_md(rubric)
    write_text(ws / "rubric-checklist.md", md, dry_run=args.dry_run)
    return {
        "status": "weights_updated",
        "weight_mode": rubric["weight_mode"],
        "weights_confirmed": rubric["weights_confirmed"],
        "markdown": md,
    }


def cmd_trace(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    kg = read_json(ws / "causal-kg.json")
    trace_data = read_json(Path(args.file))
    executed = set(trace_data.get("executed_nodes", []))
    failed = set(trace_data.get("failed_nodes", []))
    bt = backtrace_kg(kg, executed, failed)
    record = {
        "round": args.round,
        "timestamp": utc_now(),
        "case_type": trace_data.get("case_type", "anchor"),
        "prompt": trace_data.get("prompt", ""),
        "executed_nodes": sorted(executed),
        "failed_nodes": sorted(failed),
        "check_scores": trace_data.get("check_scores", {}),
        "backtrace": bt,
    }
    write_json(ws / f"trace-v{args.round}.json", record, dry_run=args.dry_run)
    return record


def cmd_score(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    case = read_json(ws / "case.json")
    rubric = read_json(ws / "rubric.json")
    trace_record = read_json(ws / f"trace-v{args.round}.json")

    rounds = case.get("rounds", [])
    prior_round = next((r for r in reversed(rounds) if r["round"] < args.round), None)
    prior_scores = [float(r["recovery_score"]) for r in rounds if r["round"] < args.round]

    result = compute_recovery_score(
        rubric=rubric,
        trace_results=trace_record,
        prior_round=prior_round,
        round_num=args.round,
        max_rounds=int(case.get("max_rounds", DEFAULT_MAX_ROUNDS)),
        prior_scores=prior_scores,
    )

    rounds = [r for r in rounds if r["round"] != args.round]
    rounds.append(result)
    rounds.sort(key=lambda r: r["round"])
    case["rounds"] = rounds
    write_json(ws / "case.json", case, dry_run=args.dry_run)
    return result


def cmd_change_add(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    changes = read_json(ws / "change-checklist.json")
    items = [i for i in changes["items"] if i["id"] != args.id]
    entry = {
        "id": args.id,
        "priority": args.priority,
        "kg_node": args.kg_node,
        "root_cause": args.root_cause,
        "target_file": args.target_file,
        "summary": args.summary,
        "status": args.status,
    }
    items.append(entry)
    changes["items"] = items
    write_json(ws / "change-checklist.json", changes, dry_run=args.dry_run)
    md = render_changes_md(changes)
    write_text(ws / "change-checklist.md", md, dry_run=args.dry_run)
    return {"status": "change_saved", "item": entry, "markdown": md}


def cmd_parole_prep(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    packet = build_parole_board_packet(args.question, args.context or "", args.item_id)
    write_json(ws / "parole-board.jsonld", packet, dry_run=args.dry_run)
    return packet


def cmd_act_route(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    case = read_json(ws / "case.json")
    decision = route_after_action(args.outcome, args.round, args.notes or "")
    case.setdefault("routing_history", []).append(decision)
    write_json(ws / "case.json", case, dry_run=args.dry_run)
    return decision


def cmd_chunk_inputs(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    kg = read_json(ws / "causal-kg.json")
    return compute_chunk_inputs(kg, args.node)


def cmd_snapshot(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    case = read_json(ws / "case.json")
    label = args.label or f"v{len(case.get('snapshots', []))}"
    snap = take_snapshot(Path(case["skill_path"]), ws, label, dry_run=args.dry_run)
    case.setdefault("snapshots", []).append(snap)
    write_json(ws / "case.json", case, dry_run=args.dry_run)
    return {"status": "snapshot_saved", "snapshot": snap, "dry_run": args.dry_run}


def cmd_rollback(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    case = read_json(ws / "case.json")
    snap_dir = ws / "snapshots" / args.to
    if not snap_dir.exists():
        raise FileNotFoundError(f"Snapshot '{args.to}' not found in {ws / 'snapshots'}")
    skill_path = Path(case["skill_path"])
    if not args.dry_run:
        if skill_path.is_dir():
            for child in list(skill_path.iterdir()):
                if child.name in (".git", ".skill-rehab"):
                    continue
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
            for child in snap_dir.iterdir():
                dest = skill_path / child.name
                if child.is_dir():
                    shutil.copytree(child, dest)
                else:
                    shutil.copy2(child, dest)
        else:
            src_file = snap_dir / skill_path.name
            shutil.copy2(src_file, skill_path)
    return {
        "status": "rolled_back",
        "restored_version": args.to,
        "quip": QUIPS["rollback"],
        "dry_run": args.dry_run,
    }


def cmd_export_fixed(args: argparse.Namespace) -> dict[str, Any]:
    """Package the repaired skill as a standalone installable folder when in-place editing is off."""
    ws = Path(args.workspace)
    case = read_json(ws / "case.json")
    src = Path(args.source) if args.source else Path(case["skill_path"])
    skill_name = src.stem if src.is_file() else src.name
    dest = Path(args.dest) if args.dest else (ws / "export" / f"{skill_name}-rehabbed")
    platform = case.get("platform", "unknown")

    install_md = "\n".join(
        [
            f"# Install Guide — {skill_name} (Rehabbed)",
            "",
            f"- **Detected platform**: `{platform}`",
            f"- **Exported at**: `{utc_now()}`",
            "",
            "This folder contains the full repaired skill plus all required scripts, references, and assets.",
            "",
            "## How to install",
            "- **Antigravity (`agy`)**: Copy this folder into `~/.gemini/config/skills/<skill-name>/` (or `~/.gemini/config/plugins/<plugin-name>/` if `plugin.json` is present).",
            "- **Claude (`claude`)**: Copy into your Claude plugins directory or `.claude/skills/<skill-name>/`.",
            "- **ChatGPT (`gpt`)**: Upload or place under `skills/<skill-name>/`.",
            "- **Codex / Manus**: Copy into your workspace skills directory and run any bundled tests.",
            "",
            "See `REHAB_CHANGES.md` and `CLINICAL_REPORT.md` inside this folder for exact changes and Recovery Score history.",
            "",
        ]
    )

    if not args.dry_run:
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(
                src,
                dest,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(".git", "__pycache__", ".skill-rehab"),
            )
        else:
            shutil.copy2(src, dest / src.name)
        write_text(dest / "INSTALL.md", install_md)
        for fname, outname in (
            ("change-checklist.md", "REHAB_CHANGES.md"),
            ("clinical-report.md", "CLINICAL_REPORT.md"),
            ("causal-kg.json", "causal-kg.json"),
        ):
            fpath = ws / fname
            if fpath.exists():
                shutil.copy2(fpath, dest / outname)

    return {
        "status": "exported_fixed_skill",
        "quip": QUIPS["export_fixed"],
        "export_path": str(dest.resolve()),
        "platform": platform,
        "dry_run": args.dry_run,
    }


def cmd_report(args: argparse.Namespace) -> dict[str, Any]:
    ws = Path(args.workspace)
    case = read_json(ws / "case.json")
    rounds = case.get("rounds", [])

    lines = [
        "# Skill Rehab — Clinical Chart",
        "",
        f"- **Skill**: `{case['skill_path']}`",
        f"- **Platform**: `{case['platform']}`",
        f"- **Target Recovery Score**: `{case['target_score']}/100`",
        "",
    ]

    if args.quit_early:
        lines.append(f"> **WARNING**: {QUIPS['quit']}")
        lines.append("")

    lines.extend(
        [
            "## Recovery Score History",
            "",
            "| Round | Recovery Score | Triggering | Process Fidelity | Output Quality | Efficiency | Blockers | Status |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for r in rounds:
        ss = r["sub_scores"]
        fmt_sub = lambda k: f"{ss[k]}" if ss.get(k) is not None else "-"
        lines.append(
            f"| `v{r['round']}` | **{r['recovery_score']}** | {fmt_sub('triggering')} | "
            f"{fmt_sub('process_fidelity')} | {fmt_sub('output_quality')} | {fmt_sub('efficiency')} | "
            f"{len(r['failed_blockers'])} | `{r['stop_reason']}` |"
        )
    if not rounds:
        lines.append("| - | _No scored rounds yet._ | - | - | - | - | - | - |")
    lines.append("")
    md = "\n".join(lines)
    write_text(ws / "clinical-report.md", md, dry_run=args.dry_run)
    return {
        "status": "quit_early" if args.quit_early else "reported",
        "rounds_count": len(rounds),
        "latest_score": rounds[-1]["recovery_score"] if rounds else None,
        "markdown": md,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rehab",
        description="Skill Rehab (rehab) — Test, evaluate, and iteratively improve AI skills.",
    )
    parser.add_argument("--version", action="version", version=f"skill-rehab {VERSION}")
    parser.add_argument("--workspace", default=".skill-rehab", help="Rehab case directory (default: .skill-rehab)")
    parser.add_argument("--config", help="Optional JSON config file for default options")
    parser.add_argument("--output", help="Write command output to this file path")
    parser.add_argument("--format", choices=("text", "json", "markdown"), default="text", help="Output format")
    parser.add_argument("--verbose", action="store_true", help="Include detailed diagnostic output")
    parser.add_argument("--quiet", action="store_true", help="Suppress stdout output")
    parser.add_argument("--dry-run", action="store_true", help="Preview actions without modifying files")

    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Admit a skill into rehab and create v0 snapshot")
    p_init.add_argument("--skill", required=True, help="Path to target skill directory or SKILL.md")
    p_init.add_argument("--platform", choices=VALID_PLATFORMS, default="auto", help="Target host platform")
    p_init.add_argument("--target-score", type=float, default=DEFAULT_TARGET_SCORE, help="Target Recovery Score (0-100)")
    p_init.add_argument("--max-rounds", type=int, default=DEFAULT_MAX_ROUNDS, help="Maximum iteration rounds")
    p_init.add_argument(
        "--execution-mode",
        choices=("ask", "sandbox", "repo"),
        default="ask",
        help="Where to run code blocks or scripts (default: ask)",
    )
    p_init.add_argument(
        "--edit-mode",
        choices=("auto", "in-place", "export-bundle"),
        default="auto",
        help="Edit skill in place if edit skill/permission is active, or export standalone installable folder",
    )
    p_init.set_defaults(func=cmd_init)

    p_ext = sub.add_parser("kg-extract", help="Extract every requirement, step, decision, and artifact from the skill")
    p_ext.add_argument("--skill", help="Override target skill path")
    p_ext.add_argument("--import-nodes", action="store_true", help="Import extracted clauses directly into causal-kg.json")
    p_ext.set_defaults(func=cmd_kg_extract)

    p_aud = sub.add_parser("kg-audit", help="Audit Causal KG and Rubric for loose ends, orphans, dead ends, and cycles")
    p_aud.set_defaults(func=cmd_kg_audit)

    p_exp = sub.add_parser("kg-export", help="Export Causal KG to Mermaid flowchart with optional trace coloring")
    p_exp.add_argument("--round", type=int, help="Optional round number to color nodes from trace-vN.json")
    p_exp.set_defaults(func=cmd_kg_export)

    p_node = sub.add_parser("add-node", help="Add or update a node in the Causal KG")
    p_node.add_argument("--id", required=True, help="Unique node ID")
    p_node.add_argument("--type", choices=VALID_NODE_TYPES, required=True, help="Node type")
    p_node.add_argument("--label", required=True, help="Human-readable description")
    p_node.add_argument("--source-ref", default="", help="File and line reference (e.g. SKILL.md:L42)")
    p_node.add_argument("--optional", action="store_true", help="Mark node as optional")
    p_node.set_defaults(func=cmd_add_node)

    p_edge = sub.add_parser("add-edge", help="Connect two nodes in the Causal KG")
    p_edge.add_argument("--source", required=True, help="Source node ID")
    p_edge.add_argument("--target", required=True, help="Target node ID")
    p_edge.add_argument("--type", choices=VALID_EDGE_TYPES, required=True, help="Causal edge type")
    p_edge.set_defaults(func=cmd_add_edge)

    p_chk = sub.add_parser("add-check", help="Add or update a check in the grading Rubric")
    p_chk.add_argument("--id", required=True, help="Unique check ID")
    p_chk.add_argument("--title", required=True, help="Check description")
    p_chk.add_argument("--category", choices=VALID_CATEGORIES, required=True, help="Sub-score category")
    p_chk.add_argument("--necessity", choices=VALID_NECESSITY, default="required", help="Step necessity")
    p_chk.add_argument("--tier", choices=VALID_TIERS, default="deterministic", help="Evaluation tier")
    p_chk.add_argument("--weight", type=float, default=1.0, help="Numeric weight")
    p_chk.add_argument("--blocker", action="store_true", help="Fail entire discharge if this check fails")
    p_chk.add_argument("--kg-node", default="", help="Linked Causal KG node ID")
    p_chk.set_defaults(func=cmd_add_check)

    p_w = sub.add_parser("set-weights", help="Set equal or custom weights and confirm the Rubric")
    p_w.add_argument("--equal", action="store_true", help="Set all check weights to 1.0")
    p_w.add_argument("--weight", action="append", help="Set weight as CHECK_ID=NUMBER (repeatable)")
    p_w.add_argument("--confirm", action="store_true", help="Mark weights as confirmed by the user")
    p_w.set_defaults(func=cmd_set_weights)

    p_tr = sub.add_parser("trace", help="Ingest a clean-room trace and back-trace Causal KG failures")
    p_tr.add_argument("--round", type=int, required=True, help="Round number (0 for baseline)")
    p_tr.add_argument("--file", required=True, help="Path to trace JSON file")
    p_tr.set_defaults(func=cmd_trace)

    p_sc = sub.add_parser("score", help="Compute Recovery Score, blockers, and stopping decision")
    p_sc.add_argument("--round", type=int, required=True, help="Round number to score")
    p_sc.set_defaults(func=cmd_score)

    p_ch = sub.add_parser("change-add", help="Add a remediation item to Checklist #2")
    p_ch.add_argument("--id", required=True, help="Change item ID")
    p_ch.add_argument("--priority", choices=("P0", "P1", "P2"), default="P1", help="Priority level")
    p_ch.add_argument("--kg-node", required=True, help="Affected Causal KG node ID")
    p_ch.add_argument("--root-cause", choices=VALID_ROOT_CAUSES, required=True, help="Root cause tag")
    p_ch.add_argument("--target-file", required=True, help="Skill file to edit")
    p_ch.add_argument("--summary", required=True, help="Concrete change description")
    p_ch.add_argument("--status", choices=("open", "applied", "verified"), default="open")
    p_ch.set_defaults(func=cmd_change_add)

    p_co = sub.add_parser("parole-prep", help="Build Rehab Parole Board JSON-LD session packet")
    p_co.add_argument("--question", required=True, help="Subjective check or design dilemma")
    p_co.add_argument("--context", help="Relevant trace or skill excerpt")
    p_co.add_argument("--item-id", help="Optional rubric check ID or change ID")
    p_co.set_defaults(func=cmd_parole_prep)

    p_rt = sub.add_parser("act-route", help="Route from Stage 4 (Act) to See, Understand, Plan, or Discharge based on action result")
    p_rt.add_argument("--round", type=int, required=True, help="Current round number")
    p_rt.add_argument("--outcome", choices=VALID_ACT_OUTCOMES, required=True, help="Observed action result")
    p_rt.add_argument("--notes", default="", help="Optional explanation of the observed result")
    p_rt.set_defaults(func=cmd_act_route)

    p_ck = sub.add_parser("chunk-inputs", help="List frozen upstream artifacts for chunked re-runs")
    p_ck.add_argument("--node", required=True, help="Failing Causal KG node ID")
    p_ck.set_defaults(func=cmd_chunk_inputs)

    p_sn = sub.add_parser("snapshot", help="Save a versioned snapshot of the target skill")
    p_sn.add_argument("--label", help="Snapshot label (default: vN)")
    p_sn.set_defaults(func=cmd_snapshot)

    p_rb = sub.add_parser("rollback", help="Restore target skill from a saved snapshot")
    p_rb.add_argument("--to", required=True, help="Snapshot label to restore (e.g. v0)")
    p_rb.set_defaults(func=cmd_rollback)

    p_ef = sub.add_parser("export-fixed", help="Export full repaired skill as a standalone installable folder")
    p_ef.add_argument("--source", help="Path to repaired skill working copy (default: case skill_path)")
    p_ef.add_argument("--dest", help="Output folder path (default: <workspace>/export/<skill>-rehabbed)")
    p_ef.set_defaults(func=cmd_export_fixed)

    p_rp = sub.add_parser("report", help="Render the Clinical Chart and Recovery Score history")
    p_rp.add_argument("--quit-early", action="store_true", help="Record early exit without post-change score")
    p_rp.set_defaults(func=cmd_report)

    return parser


def apply_config(args: argparse.Namespace) -> None:
    if not args.config:
        return
    cfg = read_json(Path(args.config))
    for key in ("workspace", "format", "target_score", "max_rounds", "platform", "execution_mode", "edit_mode"):
        if key in cfg and hasattr(args, key):
            setattr(args, key, cfg[key])


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        apply_config(args)
        result = args.func(args)
        emit_output(result, args.format, args.output, args.dry_run, args.quiet)
        return 0
    except Exception as exc:
        print(f"[rehab error] {exc}", file=sys.stderr)
        if getattr(args, "verbose", False):
            import traceback

            traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
