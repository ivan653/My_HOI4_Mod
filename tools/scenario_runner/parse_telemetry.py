#!/usr/bin/env python3
"""
Parses HOI4 `game.log` ([PRK_TEL] lines) and `error.log` into structured
timeline JSON, anomaly diagnostics, assertion results, Markdown summaries,
and side-by-side run diffs.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

KV_RE = re.compile(r"([a-zA-Z_]+)=([^\s]+)")

ERROR_PATTERNS: dict[str, re.Pattern[str]] = {
    "MAP_ERROR": re.compile(r"MAP_ERROR", re.IGNORECASE),
    "INVALID_SCOPE": re.compile(r"Invalid Scope", re.IGNORECASE),
    "MALFORMED_TOKEN": re.compile(r"Malformed token", re.IGNORECASE),
    "MISSING_LOC": re.compile(r"Missing localisation|Failed to find loc", re.IGNORECASE),
    "MISSING_SPRITE": re.compile(r"Could not find sprite type", re.IGNORECASE),
    "EFFECT_ERROR": re.compile(r"Unknown effect|Invalid effect", re.IGNORECASE),
}


def _to_float(val: str | None, default: float = 0.0) -> float:
    if val is None:
        return default
    try:
        return float(val)
    except ValueError:
        return default


def parse_game_log(game_log: Path) -> dict[str, Any]:
    """Extract all [PRK_TEL] records from HOI4 game.log."""
    start_record: dict[str, str] | None = None
    done_record: dict[str, str] | None = None
    events: list[dict[str, Any]] = []
    countries: dict[str, list[dict[str, Any]]] = {}
    dates_seen: list[str] = []
    dates_set: set[str] = set()

    if not game_log.exists():
        return {
            "start": None,
            "done": None,
            "dates": [],
            "events": [],
            "countries": {},
        }

    for raw_line in game_log.read_text(encoding="utf-8", errors="replace").splitlines():
        idx = raw_line.find("PRK_TEL|")
        if idx == -1:
            continue
        payload = raw_line[idx + len("PRK_TEL|") :].strip()
        if not payload:
            continue
        parts = payload.split(None, 1)
        kind = parts[0]
        rest = parts[1] if len(parts) > 1 else ""
        # Handle dates with spaces if HOI4 formats GetDateText like "12:00, 1 Jan, 1936"
        # Extract key=value where value runs up to next ` key=`
        kv = _parse_kv_preserving_spaces(rest)

        if kind == "START":
            start_record = kv
        elif kind == "DONE":
            done_record = kv
        elif kind in ("INIT", "WEEK"):
            tag = kv.get("tag", "UNK")
            date = kv.get("date", "")
            if kind == "WEEK" and date and date not in dates_set:
                dates_set.add(date)
                dates_seen.append(date)
            snap = {
                "kind": kind,
                "date": date,
                "pp": _to_float(kv.get("pp")),
                "cp": _to_float(kv.get("cp")),
                "stab": _to_float(kv.get("stab")),
                "ws": _to_float(kv.get("ws")),
                "roshen": _to_float(kv.get("roshen")),
                "r_net": _to_float(kv.get("r_net")),
                "r_tax": int(_to_float(kv.get("r_tax"))),
                "r_arm": int(_to_float(kv.get("r_arm"))),
                "r_soc": int(_to_float(kv.get("r_soc"))),
                "r_pol": int(_to_float(kv.get("r_pol"))),
                "civ": int(_to_float(kv.get("civ"))),
                "mil": int(_to_float(kv.get("mil"))),
                "divs": int(_to_float(kv.get("divs"))),
                "bats": int(_to_float(kv.get("bats"))),
                "mp_k": _to_float(kv.get("mp_k")),
                "states": int(_to_float(kv.get("states"))),
                "ctrl": int(_to_float(kv.get("ctrl"))),
                "surr": _to_float(kv.get("surr")),
                "we": _to_float(kv.get("we")),
                "stlm": int(_to_float(kv.get("stlm"))),
                "cas": _to_float(kv.get("cas")),
                "xp": _to_float(kv.get("xp")),
                "axp": _to_float(kv.get("axp")),
                "food": _to_float(kv.get("food")),
                "f_net": _to_float(kv.get("f_net")),
                "kh": int(_to_float(kv.get("kh"))),
                "eco": _to_float(kv.get("eco")),
                "rw_seg": int(_to_float(kv.get("rw_seg"))),
                "rw_inc": _to_float(kv.get("rw_inc")),
                "tr_inc": _to_float(kv.get("tr_inc")),
                "tr_q": int(_to_float(kv.get("tr_q"))),
                "b_man": int(_to_float(kv.get("b_man"))),
                "ideo": int(_to_float(kv.get("ideo"), 3)),
                "fac": int(_to_float(kv.get("fac"))),
                "sub": int(_to_float(kv.get("sub"))),
                "war": int(_to_float(kv.get("war"))),
            }
            countries.setdefault(tag, []).append(snap)
        elif kind in (
            "WAR_START", "PEACE_CONF", "CAPITULATE", "ANNEX", "STATE_CTRL",
            "PUPPET", "RELEASE_PUPPET", "RELEASE_FREE",
            "GOV_CHANGE", "FACTION_CREATE", "FACTION_JOIN",
        ):
            events.append({"type": kind, **kv})

    return {
        "start": start_record,
        "done": done_record,
        "dates": dates_seen,
        "events": events,
        "countries": countries,
    }


def _parse_kv_preserving_spaces(text: str) -> dict[str, str]:
    """Parse `key=value with spaces key2=val2` safely."""
    matches = list(re.finditer(r"(?:^|\s)([a-zA-Z_]+)=", text))
    out: dict[str, str] = {}
    for i, m in enumerate(matches):
        key = m.group(1)
        val_start = m.end()
        val_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out[key] = text[val_start:val_end].strip()
    return out


def parse_error_log(error_log: Path) -> dict[str, Any]:
    if not error_log.exists():
        return {"total_lines": 0, "categories": {}, "samples": []}
    lines = [
        ln.strip()
        for ln in error_log.read_text(encoding="utf-8", errors="replace").splitlines()
        if ln.strip()
    ]
    cats: Counter[str] = Counter()
    samples: list[str] = []
    for ln in lines:
        matched = False
        for cname, pat in ERROR_PATTERNS.items():
            if pat.search(ln):
                cats[cname] += 1
                matched = True
        if matched and len(samples) < 25:
            samples.append(ln)
    return {
        "total_lines": len(lines),
        "categories": dict(cats),
        "samples": samples,
    }


def summarize_countries(
    countries: dict[str, list[dict[str, Any]]],
) -> dict[str, dict[str, Any]]:
    stats: dict[str, dict[str, Any]] = {}
    for tag, series in sorted(countries.items()):
        weekly = [s for s in series if s["kind"] == "WEEK"]
        base = weekly if weekly else series
        first = series[0]
        last = series[-1]
        deficit_weeks = sum(1 for s in base if s["roshen"] < 0)
        war_weeks = sum(1 for s in base if s["war"] > 0)
        IDEO_NAMES = {0: "dem", 1: "com", 2: "fas", 3: "neu"}
        stats[tag] = {
            "weeks": len(weekly),
            "start_states": first["states"],
            "final_states": last["states"],
            "final_ctrl": last.get("ctrl", last["states"]),
            "start_divs": first["divs"],
            "final_divs": last["divs"],
            "final_bats": last.get("bats", 0),
            "final_civ": last["civ"],
            "final_mil": last["mil"],
            "final_mp_k": round(last.get("mp_k", 0.0), 1),
            "min_roshen": round(min(s["roshen"] for s in base), 2),
            "max_roshen": round(max(s["roshen"] for s in base), 2),
            "final_roshen": round(last["roshen"], 2),
            "final_r_net": round(last.get("r_net", 0.0), 2),
            "final_tax": last.get("r_tax", 20),
            "deficit_weeks": deficit_weeks,
            "war_weeks": war_weeks,
            "max_we": round(max(s["we"] for s in base), 2),
            "max_surr": round(max(s.get("surr", 0.0) for s in base), 3),
            "final_cas": round(last.get("cas", 0.0), 3),
            "final_xp": round(last.get("xp", 0.0), 1),
            "max_b_man": max(s.get("b_man", 0) for s in base),
            "min_food": round(min(s.get("food", 0.0) for s in base), 1),
            "final_food": round(last.get("food", 0.0), 1),
            "final_kh": last.get("kh", 0),
            "max_eco": round(max(s.get("eco", 0.0) for s in base), 1),
            "final_rw_seg": last.get("rw_seg", 0),
            "final_tr_inc": round(last.get("tr_inc", 0.0), 2),
            "start_ideo": IDEO_NAMES.get(first.get("ideo", 3), "neu"),
            "final_ideo": IDEO_NAMES.get(last.get("ideo", 3), "neu"),
            "in_faction": bool(last.get("fac", 0)),
            "is_subject": bool(last.get("sub", 0)),
            "final_pp": round(last["pp"], 1),
            "final_stab": round(last["stab"], 3),
        }
    return stats


def evaluate_assertions(
    scenario: dict[str, Any],
    meta: dict[str, Any],
    parsed: dict[str, Any],
    country_stats: dict[str, dict[str, Any]],
    errors: dict[str, Any],
) -> dict[str, list[str]]:
    assertions = scenario.get("assertions", {})
    passed: list[str] = []
    failed: list[str] = []

    def check(cond: bool, msg: str) -> None:
        (passed if cond else failed).append(msg)

    if assertions.get("must_reach_done", True):
        check(bool(meta.get("reached_done")), "Scenario reached target stop date (PRK_TEL|DONE)")

    min_weeks = assertions.get("min_weeks")
    if min_weeks is not None:
        actual = len(parsed["dates"])
        check(actual >= min_weeks, f"Logged weeks ({actual}) >= {min_weeks}")

    for forbidden_cat in assertions.get("forbid_error_categories", ["MAP_ERROR", "INVALID_SCOPE", "MALFORMED_TOKEN"]):
        cnt = errors["categories"].get(forbidden_cat, 0)
        check(cnt == 0, f"Zero {forbidden_cat} errors in error.log (found {cnt})")

    for tag in assertions.get("must_exist_tags", []):
        st = country_stats.get(tag)
        exists_ok = st is not None and st["final_states"] > 0
        check(exists_ok, f"Tag {tag} still exists at end of run")

    max_def = assertions.get("max_deficit_weeks_any")
    if max_def is not None:
        worst = max(
            ((t, s["deficit_weeks"]) for t, s in country_stats.items()),
            key=lambda x: x[1],
            default=("NONE", 0),
        )
        check(
            worst[1] <= max_def,
            f"Max Roshen deficit weeks ({worst[0]}: {worst[1]}) <= {max_def}",
        )

    min_wars = assertions.get("min_war_events")
    if min_wars is not None:
        wars = sum(1 for e in parsed["events"] if e["type"] == "WAR_START")
        check(wars >= min_wars, f"WAR_START events ({wars}) >= {min_wars}")

    return {"passed": passed, "failed": failed}


def analyze_run(
    game_log: Path,
    error_log: Path,
    scenario: dict[str, Any],
    meta: dict[str, Any],
) -> dict[str, Any]:
    parsed = parse_game_log(game_log)
    errors = parse_error_log(error_log)
    country_stats = summarize_countries(parsed["countries"])
    assertions = evaluate_assertions(scenario, meta, parsed, country_stats, errors)

    return {
        "meta": meta,
        "summary": {
            "weeks_logged": len(parsed["dates"]),
            "countries_tracked": len(country_stats),
            "wars_declared": sum(1 for e in parsed["events"] if e["type"] == "WAR_START"),
            "capitulations": sum(1 for e in parsed["events"] if e["type"] == "CAPITULATE"),
            "peace_conferences": sum(1 for e in parsed["events"] if e["type"] == "PEACE_CONF"),
            "annexations": sum(1 for e in parsed["events"] if e["type"] == "ANNEX"),
            "state_flips": sum(1 for e in parsed["events"] if e["type"] == "STATE_CTRL"),
        },
        "assertions": assertions,
        "errors": errors,
        "events": parsed["events"],
        "country_stats": country_stats,
        "weekly_series": parsed["countries"],
    }


def render_markdown_summary(analysis: dict[str, Any]) -> str:
    meta = analysis["meta"]
    sm = analysis["summary"]
    errs = analysis["errors"]
    asrt = analysis["assertions"]

    lines = [
        f"# HOI4 Scenario Report — `{meta.get('scenario')}`",
        "",
        f"- **Git HEAD:** `{meta.get('git_head')}`",
        f"- **Start tag:** `{meta.get('start_tag')}` | **Target date:** `{meta.get('until_date')}`",
        f"- **Stop reason:** `{meta.get('stop_reason')}` ({meta.get('duration_sec')}s)",
        f"- **Weeks logged:** `{sm['weeks_logged']}` | **Countries:** `{sm['countries_tracked']}`",
        f"- **Geopolitics:** {sm['wars_declared']} wars, {sm['capitulations']} capitulations, {sm['peace_conferences']} peace conferences, {sm['annexations']} annexations, {sm['state_flips']} wartime state flips",
        "",
        "## Assertions",
        "",
    ]
    for msg in asrt["passed"]:
        lines.append(f"- [PASS] {msg}")
    for msg in asrt["failed"]:
        lines.append(f"- [FAIL] {msg}")

    lines += [
        "",
        "## Error Log Summary",
        "",
        f"- **Total lines:** `{errs['total_lines']}`",
    ]
    if errs["categories"]:
        for k, v in sorted(errs["categories"].items()):
            lines.append(f"- `{k}`: `{v}`")
    if errs["samples"]:
        lines.append("")
        lines.append("```text")
        lines.extend(errs["samples"][:15])
        lines.append("```")

    lines += ["", "## Key Events Timeline", ""]
    major_events = [e for e in analysis["events"] if e["type"] != "STATE_CTRL"]
    if not major_events:
        lines.append("_No major diplomatic/war events recorded._")
    else:
        for ev in major_events[:100]:
            detail = " ".join(f"{k}={v}" for k, v in ev.items() if k != "type")
            lines.append(f"- **{ev['type']}**: {detail}")

    lines += [
        "",
        "## Country Snapshot (End of Run)",
        "",
        "| Tag | Ideo | States | Divs (Civ/Mil) | Roshen (Min/Fin, Net) | DefWks | WarWks | MaxWE | Cas(k) | Food | Eco | RW | Stab |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for tag, st in sorted(analysis["country_stats"].items()):
        ideo_str = st.get("final_ideo", "neu")
        if st.get("start_ideo") and st.get("start_ideo") != ideo_str:
            ideo_str = f"{st['start_ideo']}→{ideo_str}"
        lines.append(
            f"| `{tag}` | {ideo_str} | {st['start_states']}→{st['final_states']} | "
            f"{st['start_divs']}→{st['final_divs']} ({st.get('final_civ', 0)}/{st.get('final_mil', 0)}) | "
            f"{st['min_roshen']}/{st['final_roshen']} ({st.get('final_r_net', 0):+.1f}) | "
            f"{st['deficit_weeks']} | {st['war_weeks']} | {st['max_we']} | "
            f"{st.get('final_cas', 0.0)} | {st.get('final_food', 0.0)} | {st.get('max_eco', 0.0)} | "
            f"{st.get('final_rw_seg', 0)} | {st['final_stab']} |"
        )

    return "\n".join(lines) + "\n"


def diff_reports(dir_a: Path, dir_b: Path) -> str:
    a = json.loads((dir_a / "timeline.json").read_text(encoding="utf-8"))
    b = json.loads((dir_b / "timeline.json").read_text(encoding="utf-8"))

    lines = [
        f"=== Diff: {dir_a.name}  vs  {dir_b.name} ===",
        f"Weeks : {a['summary']['weeks_logged']} -> {b['summary']['weeks_logged']}",
        f"Wars  : {a['summary']['wars_declared']} -> {b['summary']['wars_declared']}",
        f"Errors: {a['errors']['total_lines']} -> {b['errors']['total_lines']}",
        "",
        "Country deltas (final states / final divs / final roshen / deficit_weeks):",
    ]
    tags = sorted(set(a["country_stats"]) | set(b["country_stats"]))
    for tag in tags:
        sa = a["country_stats"].get(tag)
        sb = b["country_stats"].get(tag)
        if not sa or not sb:
            lines.append(f"  {tag}: {'MISSING in A' if not sa else 'MISSING in B'}")
            continue
        ds = sb["final_states"] - sa["final_states"]
        dd = sb["final_divs"] - sa["final_divs"]
        dr = round(sb["final_roshen"] - sa["final_roshen"], 1)
        dw = sb["deficit_weeks"] - sa["deficit_weeks"]
        if any((ds, dd, abs(dr) >= 1.0, dw)):
            lines.append(
                f"  {tag}: states {ds:+d} | divs {dd:+d} | roshen {dr:+.1f} | deficit_wks {dw:+d}"
            )
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Parse HOI4 scenario logs or diff two reports")
    p.add_argument("--diff", nargs=2, metavar=("DIR_A", "DIR_B"))
    p.add_argument("--game-log", type=Path)
    p.add_argument("--error-log", type=Path)
    args = p.parse_args()
    if args.diff:
        print(diff_reports(Path(args.diff[0]), Path(args.diff[1])))
    elif args.game_log:
        res = analyze_run(
            args.game_log,
            args.error_log or args.game_log.with_name("error.log"),
            scenario={"name": "manual", "assertions": {"must_reach_done": False}},
            meta={"scenario": "manual", "reached_done": False, "stop_reason": "manual"},
        )
        print(render_markdown_summary(res))
