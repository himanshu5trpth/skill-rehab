#!/usr/bin/env python3
"""Unit tests for the Skill Rehab CLI runtime."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "skill-rehab" / "scripts" / "rehab.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class TestSkillRehabCLI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.skill_dir = self.root / "sample-skill"
        self.skill_dir.mkdir()
        (self.skill_dir / "SKILL.md").write_text(
            "---\n"
            "name: sample-skill\n"
            "description: Demo skill for Claude.\n"
            "---\n\n"
            "1. Read `config.json` before running.\n"
            "If `config.json` is missing, ask the user.\n"
            "You must never skip validation.\n\n"
            "```python\nprint('hi')\n```\n",
            encoding="utf-8",
        )
        self.ws = self.root / ".skill-rehab"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_help_and_version(self) -> None:
        res_help = run_cli("--help")
        self.assertEqual(res_help.returncode, 0)
        self.assertIn("Skill Rehab", res_help.stdout)

        res_ver = run_cli("--version")
        self.assertEqual(res_ver.returncode, 0)
        self.assertIn("skill-rehab 0.2.0", res_ver.stdout)

        # Verify --config, --quiet, and --verbose advertised options
        cfg = self.root / "cfg.json"
        cfg.write_text(json.dumps({"workspace": str(self.ws), "format": "json"}), encoding="utf-8")
        res_cfg = run_cli("--config", str(cfg), "--quiet", "init", "--skill", str(self.skill_dir))
        self.assertEqual(res_cfg.returncode, 0, res_cfg.stderr)
        self.assertEqual(res_cfg.stdout.strip(), "")
        self.assertTrue((self.ws / "case.json").exists())

        res_verb = run_cli("--workspace", str(self.ws), "--verbose", "rollback", "--to", "missing_snap")
        self.assertNotEqual(res_verb.returncode, 0)
        self.assertIn("Traceback", res_verb.stderr)

    def test_kg_extract_audit_export_and_export_fixed(self) -> None:
        run_cli("--workspace", str(self.ws), "init", "--skill", str(self.skill_dir))

        # 1. Clause extraction finds trigger, step, decision, requirement, artifact
        r_ext = run_cli("--workspace", str(self.ws), "--format", "json", "kg-extract")
        self.assertEqual(r_ext.returncode, 0, r_ext.stderr)
        ext = json.loads(r_ext.stdout)
        self.assertGreaterEqual(ext["candidate_count"], 4)
        types = {c["type"] for c in ext["candidates"]}
        self.assertIn("trigger", types)
        self.assertIn("step", types)
        self.assertIn("decision", types)
        self.assertIn("requirement", types)

        # 2. Build a graph with loose ends first -> kg-audit MUST fail
        run_cli("--workspace", str(self.ws), "add-node", "--id", "n_need", "--type", "user_need", "--label", "Valid report")
        run_cli("--workspace", str(self.ws), "add-node", "--id", "n_orphan", "--type", "step", "--label", "Orphan step")
        r_aud_fail = run_cli("--workspace", str(self.ws), "--format", "json", "kg-audit")
        self.assertEqual(r_aud_fail.returncode, 0, r_aud_fail.stderr)
        aud_fail = json.loads(r_aud_fail.stdout)
        self.assertFalse(aud_fail["passed"])
        self.assertIn("n_orphan", aud_fail["orphans"])
        self.assertIn("n_need", aud_fail["unwired_requirements"])
        self.assertIn("n_need", aud_fail["unchecked_requirements"])

        # 3. Wire everything cleanly -> kg-audit MUST pass with 0 loose ends
        run_cli("--workspace", str(self.ws), "add-node", "--id", "n_out", "--type", "output", "--label", "Final report")
        run_cli("--workspace", str(self.ws), "add-edge", "--source", "n_orphan", "--target", "n_out", "--type", "produces")
        run_cli("--workspace", str(self.ws), "add-edge", "--source", "n_out", "--target", "n_need", "--type", "satisfies")
        run_cli(
            "--workspace", str(self.ws), "add-check",
            "--id", "c_need", "--title", "Satisfies user need",
            "--category", "output_quality", "--kg-node", "n_need",
        )
        r_aud_ok = run_cli("--workspace", str(self.ws), "--format", "json", "kg-audit")
        self.assertEqual(r_aud_ok.returncode, 0, r_aud_ok.stderr)
        aud_ok = json.loads(r_aud_ok.stdout)
        self.assertTrue(aud_ok["passed"], aud_ok)
        self.assertEqual(aud_ok["loose_end_count"], 0)

        # 4. Mermaid export
        r_mmd = run_cli("--workspace", str(self.ws), "--format", "markdown", "kg-export")
        self.assertEqual(r_mmd.returncode, 0, r_mmd.stderr)
        self.assertIn("flowchart TD", r_mmd.stdout)
        self.assertTrue((self.ws / "causal-kg.mmd").exists())

        # 5. Standalone export-fixed bundle for hosts without in-place editing
        export_dir = self.root / "exported-skill"
        r_ef = run_cli("--workspace", str(self.ws), "--format", "json", "export-fixed", "--dest", str(export_dir))
        self.assertEqual(r_ef.returncode, 0, r_ef.stderr)
        self.assertTrue((export_dir / "SKILL.md").exists())
        self.assertTrue((export_dir / "INSTALL.md").exists())
        self.assertTrue((export_dir / "causal-kg.json").exists())

    def test_full_rehab_lifecycle(self) -> None:
        res = run_cli("--workspace", str(self.ws), "--format", "json", "init", "--skill", str(self.skill_dir))
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["has_executable_code"])
        self.assertTrue(data["needs_execution_mode_prompt"])
        self.assertEqual(data["platform"], "claude")
        self.assertTrue((self.ws / "snapshots" / "v0" / "SKILL.md").exists())

        for nid, ntype, label in (
            ("n_in", "input", "User prompt"),
            ("n_pre", "prerequisite", "Read config"),
            ("n_step", "step", "Generate report"),
            ("n_out", "output", "Final answer"),
        ):
            r = run_cli("--workspace", str(self.ws), "add-node", "--id", nid, "--type", ntype, "--label", label)
            self.assertEqual(r.returncode, 0, r.stderr)

        for src, dst, etype in (
            ("n_in", "n_pre", "requires"),
            ("n_pre", "n_step", "requires"),
            ("n_step", "n_out", "produces"),
        ):
            r = run_cli("--workspace", str(self.ws), "add-edge", "--source", src, "--target", dst, "--type", etype)
            self.assertEqual(r.returncode, 0, r.stderr)

        checks = [
            ("c_trig", "Skill triggers on prompt", "triggering", "deterministic", "1", True, "n_in"),
            ("c_proc", "Reads config before report", "process_fidelity", "deterministic", "2", True, "n_pre"),
            ("c_out", "Report answers user question", "output_quality", "parole_board", "2", False, "n_out"),
            ("c_eff", "No unnecessary extra steps", "efficiency", "single_judge", "1", False, "n_step"),
        ]
        for cid, title, cat, tier, weight, blocker, kg_node in checks:
            cmd = [
                "--workspace", str(self.ws), "add-check",
                "--id", cid, "--title", title, "--category", cat,
                "--tier", tier, "--weight", weight, "--kg-node", kg_node,
            ]
            if blocker:
                cmd.append("--blocker")
            r = run_cli(*cmd)
            self.assertEqual(r.returncode, 0, r.stderr)

        r_w = run_cli("--workspace", str(self.ws), "--format", "json", "set-weights", "--weight", "c_proc=3", "--confirm")
        self.assertEqual(r_w.returncode, 0, r_w.stderr)
        self.assertTrue(json.loads(r_w.stdout)["weights_confirmed"])

        t0 = self.root / "t0.json"
        t0.write_text(
            json.dumps(
                {
                    "case_type": "anchor",
                    "prompt": "Run the demo",
                    "executed_nodes": ["n_in"],
                    "failed_nodes": [],
                    "check_scores": {"c_trig": 1.0, "c_proc": 0.0, "c_out": 0.4, "c_eff": 1.0},
                }
            ),
            encoding="utf-8",
        )
        r_t0 = run_cli("--workspace", str(self.ws), "--format", "json", "trace", "--round", "0", "--file", str(t0))
        self.assertEqual(r_t0.returncode, 0, r_t0.stderr)
        bt = json.loads(r_t0.stdout)["backtrace"]
        diag_map = {d["node_id"]: d for d in bt["diagnostics"]}
        self.assertEqual(diag_map["n_step"]["root_cause"], "MISSING_PREREQUISITE")
        self.assertIn("n_pre", diag_map["n_step"]["missing_upstream"])

        r_s0 = run_cli("--workspace", str(self.ws), "--format", "json", "score", "--round", "0")
        s0 = json.loads(r_s0.stdout)
        self.assertFalse(s0["passed"])
        self.assertIn("c_proc", s0["failed_blockers"])

        r_ck = run_cli("--workspace", str(self.ws), "--format", "json", "chunk-inputs", "--node", "n_step")
        self.assertEqual(json.loads(r_ck.stdout)["freeze_these_direct_inputs"][0]["id"], "n_pre")

        r_co = run_cli(
            "--workspace", str(self.ws), "--format", "json",
            "parole-prep", "--question", "Does output satisfy user intent?", "--item-id", "c_out",
        )
        pb = json.loads(r_co.stdout)
        self.assertEqual(pb["estimated_subagents"], 11)
        self.assertEqual(pb["@type"], "RehabParoleBoardSession")
        self.assertTrue((self.ws / "parole-board.jsonld").exists())

        # Dynamic Act routing -> SEE, UNDERSTAND, PLAN, DISCHARGE
        for outcome, expected_stage in (
            ("retest", "SEE"),
            ("regression", "UNDERSTAND"),
            ("platform_mismatch", "PLAN"),
            ("target_met", "DISCHARGE"),
        ):
            r_rt = run_cli("--workspace", str(self.ws), "--format", "json", "act-route", "--round", "0", "--outcome", outcome)
            self.assertEqual(r_rt.returncode, 0, r_rt.stderr)
            self.assertEqual(json.loads(r_rt.stdout)["next_stage"], expected_stage)

        run_cli(
            "--workspace", str(self.ws), "change-add",
            "--id", "chg_1", "--priority", "P0", "--kg-node", "n_pre",
            "--root-cause", "AMBIGUOUS_INSTRUCTION", "--target-file", "SKILL.md",
            "--summary", "Make config read explicit before generating report",
        )

        (self.skill_dir / "SKILL.md").write_text("EDITED VERSION\n", encoding="utf-8")
        run_cli("--workspace", str(self.ws), "snapshot", "--label", "v1")
        run_cli("--workspace", str(self.ws), "rollback", "--to", "v0")
        self.assertIn("sample-skill", (self.skill_dir / "SKILL.md").read_text(encoding="utf-8"))

        t1 = self.root / "t1.json"
        t1.write_text(
            json.dumps(
                {
                    "case_type": "anchor",
                    "prompt": "Run the demo",
                    "executed_nodes": ["n_in", "n_pre", "n_step", "n_out"],
                    "failed_nodes": [],
                    "check_scores": {"c_trig": 1.0, "c_proc": 1.0, "c_out": 0.9, "c_eff": 1.0},
                }
            ),
            encoding="utf-8",
        )
        run_cli("--workspace", str(self.ws), "trace", "--round", "1", "--file", str(t1))
        s1 = json.loads(run_cli("--workspace", str(self.ws), "--format", "json", "score", "--round", "1").stdout)
        self.assertTrue(s1["passed"])
        self.assertEqual(s1["stop_reason"], "TARGET_MET")

        out_md = self.root / "out.md"
        run_cli("--workspace", str(self.ws), "--format", "markdown", "--output", str(out_md), "report", "--quit-early")
        self.assertIn("post-change Recovery Score cannot be computed", out_md.read_text(encoding="utf-8"))

    def test_regression_lock_and_dry_run(self) -> None:
        r_dry = run_cli("--workspace", str(self.ws), "--dry-run", "init", "--skill", str(self.skill_dir))
        self.assertEqual(r_dry.returncode, 0, r_dry.stderr)
        self.assertFalse(self.ws.exists())

        run_cli("--workspace", str(self.ws), "init", "--skill", str(self.skill_dir))
        run_cli("--workspace", str(self.ws), "add-check", "--id", "c1", "--title", "Check 1", "--category", "output_quality")
        run_cli("--workspace", str(self.ws), "add-check", "--id", "c2", "--title", "Check 2", "--category", "triggering")

        t0 = self.root / "r0.json"
        t0.write_text(json.dumps({"executed_nodes": [], "check_scores": {"c1": 1.0, "c2": 0.0}}), encoding="utf-8")
        run_cli("--workspace", str(self.ws), "trace", "--round", "0", "--file", str(t0))
        run_cli("--workspace", str(self.ws), "score", "--round", "0")

        t1 = self.root / "r1.json"
        t1.write_text(json.dumps({"executed_nodes": [], "check_scores": {"c1": 0.2, "c2": 1.0}}), encoding="utf-8")
        run_cli("--workspace", str(self.ws), "trace", "--round", "1", "--file", str(t1))
        s1 = json.loads(run_cli("--workspace", str(self.ws), "--format", "json", "score", "--round", "1").stdout)
        self.assertEqual(s1["stop_reason"], "REGRESSION_LOCK")
        self.assertIn("c1", s1["regressions"])


if __name__ == "__main__":
    unittest.main()
