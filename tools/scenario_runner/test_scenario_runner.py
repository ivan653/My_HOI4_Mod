#!/usr/bin/env python3
"""Unit tests for tools/scenario_runner (runs completely offline/sandboxed)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from submod_builder import build_submod, check_balanced_braces, load_scenario
from runner import DlcLoadContext
from parse_telemetry import analyze_run, diff_reports, render_markdown_summary


class ScenarioRunnerTests(unittest.TestCase):
    def test_all_scenarios_build_balanced_clausewitz(self) -> None:
        scenarios = sorted((SCRIPT_DIR / "scenarios").glob("*.json"))
        self.assertGreaterEqual(len(scenarios), 3)
        with tempfile.TemporaryDirectory() as td:
            for sp in scenarios:
                sc = load_scenario(sp)
                out_dir = Path(td) / sc["name"]
                build_submod(out_dir, sc, sc["until_date"])
                oa = (out_dir / "common" / "on_actions" / "zzz_prk_telemetry_on_actions.txt").read_text(encoding="utf-8")
                ok, msg = check_balanced_braces(oa)
                self.assertTrue(ok, f"{sp.name}: {msg}")
                self.assertIn("PRK_TEL|DONE", oa)
                self.assertIn(sc["until_date"], oa)

    def test_dlc_load_context_restores_exact_bytes_on_exception(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td)
            dlc = data_dir / "dlc_load.json"
            original = '{\n  "enabled_mods": ["mod/ugc_123.mod", "mod/my_hoi4_mod.mod"],\n  "disabled_dlcs": []\n}'
            dlc.write_text(original, encoding="utf-8")
            submod_dir = data_dir / "submod"
            submod_dir.mkdir()

            with self.assertRaises(RuntimeError):
                with DlcLoadContext(data_dir, submod_dir, clean_mods=True):
                    active = json.loads(dlc.read_text(encoding="utf-8"))
                    self.assertEqual(
                        active["enabled_mods"],
                        ["mod/my_hoi4_mod.mod", "mod/prk_scenario_telemetry.mod"],
                    )
                    self.assertTrue((data_dir / "mod" / "prk_scenario_telemetry.mod").exists())
                    raise RuntimeError("simulated crash")

            self.assertEqual(dlc.read_text(encoding="utf-8"), original)
            self.assertFalse((data_dir / "dlc_load.json.prk_backup").exists())
            self.assertFalse((data_dir / "mod" / "prk_scenario_telemetry.mod").exists())

    def test_telemetry_parser_assertions_and_diff(self) -> None:
        sample_log = "\n".join([
            "[12:00:00][effect.cpp:1]: PRK_TEL|START scenario=baseline until=2028.9.1 date=12:00, 1 June, 2028",
            "[12:00:01][effect.cpp:1]: PRK_TEL|INIT date=12:00, 1 June, 2028 tag=HLS pp=50 cp=10 stab=0.65 ws=0.25 roshen=100 civ=2 mil=1 divs=3 states=4 we=0 war=0",
            "[12:00:02][effect.cpp:1]: PRK_TEL|WEEK date=12:00, 8 June, 2028 tag=HLS pp=60 cp=12 stab=0.66 ws=0.25 roshen=112.5 civ=2 mil=1 divs=3 states=4 we=0 war=0",
            "[12:00:03][effect.cpp:1]: PRK_TEL|WAR_START date=12:00, 15 June, 2028 attacker=KSR defender=OTN",
            "[12:00:04][effect.cpp:1]: PRK_TEL|WEEK date=12:00, 15 June, 2028 tag=HLS pp=70 cp=14 stab=0.66 ws=0.26 roshen=125.0 civ=2 mil=1 divs=4 states=4 we=0 war=0",
            "[12:00:05][effect.cpp:1]: PRK_TEL|DONE date=12:00, 2 Sept, 2028 scenario=baseline",
        ])
        with tempfile.TemporaryDirectory() as td:
            d1 = Path(td) / "run_a"
            d2 = Path(td) / "run_b"
            d1.mkdir()
            d2.mkdir()
            glog = d1 / "game.log"
            elog = d1 / "error.log"
            glog.write_text(sample_log, encoding="utf-8")
            elog.write_text("", encoding="utf-8")

            sc = {
                "name": "baseline",
                "assertions": {
                    "must_reach_done": True,
                    "min_weeks": 2,
                    "must_exist_tags": ["HLS"],
                    "min_war_events": 1,
                },
            }
            meta = {"scenario": "baseline", "reached_done": True, "stop_reason": "reached_until_date", "duration_sec": 12.3}
            res = analyze_run(glog, elog, sc, meta)
            self.assertEqual(res["assertions"]["failed"], [])
            self.assertEqual(res["summary"]["weeks_logged"], 2)
            self.assertEqual(res["summary"]["wars_declared"], 1)
            self.assertEqual(res["country_stats"]["HLS"]["final_divs"], 4)

            md = render_markdown_summary(res)
            self.assertIn("# HOI4 Scenario Report", md)
            (d1 / "timeline.json").write_text(json.dumps(res), encoding="utf-8")

            res2 = json.loads(json.dumps(res))
            res2["country_stats"]["HLS"]["final_divs"] = 6
            (d2 / "timeline.json").write_text(json.dumps(res2), encoding="utf-8")
            diff_text = diff_reports(d1, d2)
            self.assertIn("divs +2", diff_text)


if __name__ == "__main__":
    unittest.main()
