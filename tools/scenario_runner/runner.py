#!/usr/bin/env python3
"""
Automated HOI4 Scenario Runner (Prykarpattia Mod).

Workflow:
  1. Loads scenario JSON from tools/scenario_runner/scenarios/<name>.json.
  2. Generates a temporary companion submod with [PRK_TEL] telemetry & stop date.
  3. Safely backs up `~/.local/share/Paradox Interactive/Hearts of Iron IV/dlc_load.json`
     and registers the temporary `.mod` descriptor.
  4. Launches real HOI4 via `cream.sh` (`-gdpr-compliant -debug -crash_data_log -nosound -start_tag=<TAG>`)
     — NEVER `-hands_off` (false-positive SIGSEGV on Session change).
  5. Tails `logs/game.log` until `[PRK_TEL] DONE`, stall timeout, or max timeout.
  6. Restores `dlc_load.json` & removes temporary `.mod` in `finally` (even on Ctrl+C).
  7. Archives `game.log` + `error.log`, runs `parse_telemetry.py`, and checks assertions.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
SCENARIOS_DIR = SCRIPT_DIR / "scenarios"
REPORTS_DIR = SCRIPT_DIR / "reports"
GENERATED_SUBMOD_DIR = SCRIPT_DIR / ".generated_submod"

DEFAULT_HOI4_DIR = Path(
    "/home/ivan/.local/share/Steam/steamapps/common/Hearts of Iron IV"
)
DEFAULT_HOI4_BIN = DEFAULT_HOI4_DIR / "hoi4"
DEFAULT_CREAM_SH = DEFAULT_HOI4_DIR / "cream.sh"
DEFAULT_HOI4_DATA_DIR = Path(
    "/home/ivan/.local/share/Paradox Interactive/Hearts of Iron IV"
)

sys.path.insert(0, str(SCRIPT_DIR))
from submod_builder import (  # noqa: E402
    BASE_MOD_REL,
    SUBMOD_INTERNAL_NAME,
    SUBMOD_REL,
    build_submod,
    load_scenario,
    render_descriptor,
)
from parse_telemetry import (  # noqa: E402
    analyze_run,
    diff_reports,
    render_markdown_summary,
)
from x11_input import send_unpause_and_speed5  # noqa: E402


def get_git_head() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip()
    except Exception:
        return "unknown"


class DlcLoadContext:
    """Context manager that safely backs up and restores dlc_load.json and temp .mod."""

    def __init__(
        self,
        hoi4_data_dir: Path,
        submod_dir: Path,
        clean_mods: bool = True,
        keep_submod: bool = False,
    ) -> None:
        self.hoi4_data_dir = hoi4_data_dir
        self.submod_dir = submod_dir
        self.clean_mods = clean_mods
        self.keep_submod = keep_submod
        self.dlc_load_path = hoi4_data_dir / "dlc_load.json"
        self.backup_path = hoi4_data_dir / "dlc_load.json.prk_backup"
        self.mod_file_path = hoi4_data_dir / "mod" / f"{SUBMOD_INTERNAL_NAME}.mod"
        self._original_bytes: bytes | None = None

    def __enter__(self) -> "DlcLoadContext":
        if not self.dlc_load_path.exists():
            raise FileNotFoundError(
                f"HOI4 dlc_load.json not found at {self.dlc_load_path}"
            )
        self._original_bytes = self.dlc_load_path.read_bytes()
        self.backup_path.write_bytes(self._original_bytes)

        self.mod_file_path.parent.mkdir(parents=True, exist_ok=True)
        self.mod_file_path.write_text(
            render_descriptor(self.submod_dir), encoding="utf-8"
        )

        data = json.loads(self._original_bytes.decode("utf-8"))
        disabled_dlcs = data.get("disabled_dlcs", [])
        if self.clean_mods:
            enabled = [BASE_MOD_REL, SUBMOD_REL]
        else:
            enabled = list(data.get("enabled_mods", []))
            if BASE_MOD_REL not in enabled:
                enabled.append(BASE_MOD_REL)
            if SUBMOD_REL not in enabled:
                enabled.append(SUBMOD_REL)

        new_payload = json.dumps(
            {"enabled_mods": enabled, "disabled_dlcs": disabled_dlcs},
            indent=2,
        )
        self.dlc_load_path.write_text(new_payload, encoding="utf-8")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._original_bytes is not None:
            self.dlc_load_path.write_bytes(self._original_bytes)
        if self.backup_path.exists():
            self.backup_path.unlink()
        if not self.keep_submod and self.mod_file_path.exists():
            self.mod_file_path.unlink()


def terminate_process(proc: subprocess.Popen[Any], grace_sec: float = 10.0) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        proc.wait(timeout=grace_sec)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait(timeout=5.0)
    except ProcessLookupError:
        pass


def run_single_scenario(
    scenario_path: Path,
    args: argparse.Namespace,
) -> int:
    scenario = load_scenario(scenario_path)
    name = scenario["name"]
    until_date = args.until or scenario.get("until_date", "2028.9.1")
    start_tag = args.start_tag or scenario.get("start_tag", "HLS")

    print(f"=== Scenario: {name} (start_tag={start_tag}, until={until_date}) ===")
    build_submod(GENERATED_SUBMOD_DIR, scenario, until_date)
    print(f"[build] Generated submod at {GENERATED_SUBMOD_DIR}")

    game_cmd = [
        str(args.hoi4_bin),
        "-gdpr-compliant",
        "-debug",
        "-crash_data_log",
        f"-start_tag={start_tag}",
    ]
    if not args.with_sound:
        game_cmd.append("-nosound")
    if args.human_ai:
        game_cmd.append("-human_ai")

    cream_sh = Path(args.cream_sh)
    hoi4_cwd = cream_sh.parent
    cmd = [str(cream_sh), *game_cmd]

    if args.dry_run:
        print("[dry-run] Submod syntax verified OK.")
        print(f"[dry-run] Would run (cwd={hoi4_cwd}): DISPLAY={args.display} " + " ".join(cmd))
        return 0

    hoi4_data_dir = Path(args.hoi4_data_dir)
    game_log_path = hoi4_data_dir / "logs" / "game.log"
    error_log_path = hoi4_data_dir / "logs" / "error.log"

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_dir = REPORTS_DIR / f"{timestamp}_{name}"
    report_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["DISPLAY"] = args.display
    if not args.no_auto_input:
        # Force SDL/HOI4 onto XWayland so X11/XTest can reliably focus, unpause & set speed 5
        env["SDL_VIDEODRIVER"] = "x11"

    start_wall = time.time()
    reached_done = False
    stop_reason = "unknown"
    last_tel_time = start_wall
    last_date_seen = "startup"
    started_at: float | None = None
    unpause_attempts = 0
    seen_offset = 0
    proc: subprocess.Popen[Any] | None = None
    stdout_log = None
    stderr_log = None

    def _handle_sigint(signum, frame):
        nonlocal stop_reason
        stop_reason = f"signal_{signum}"
        if proc is not None:
            terminate_process(proc)
        raise KeyboardInterrupt

    prev_sigint = signal.signal(signal.SIGINT, _handle_sigint)
    prev_sigterm = signal.signal(signal.SIGTERM, _handle_sigint)

    try:
        with DlcLoadContext(
            hoi4_data_dir=hoi4_data_dir,
            submod_dir=GENERATED_SUBMOD_DIR,
            clean_mods=not args.keep_workshop_mods,
            keep_submod=args.keep_submod,
        ):
            # Clear stale game.log & error.log so we only watch fresh output from this run
            if game_log_path.exists():
                game_log_path.write_text("", encoding="utf-8")
            if error_log_path.exists():
                error_log_path.write_text("", encoding="utf-8")

            stdout_log = (report_dir / "hoi4_stdout.log").open("wb")
            stderr_log = (report_dir / "hoi4_stderr.log").open("wb")
            print(f"[launch] Starting HOI4 via {cream_sh} (DISPLAY={args.display}, cwd={hoi4_cwd})...")
            proc = subprocess.Popen(
                cmd,
                cwd=str(hoi4_cwd),
                env=env,
                stdout=stdout_log,
                stderr=stderr_log,
                start_new_session=True,
            )

            while True:
                time.sleep(1.0)
                now = time.time()
                elapsed = now - start_wall

                if game_log_path.exists():
                    size = game_log_path.stat().st_size
                    if size < seen_offset:
                        seen_offset = 0
                    if size > seen_offset:
                        with game_log_path.open("r", encoding="utf-8", errors="replace") as fh:
                            fh.seek(seen_offset)
                            chunk = fh.read()
                            seen_offset = fh.tell()

                        for line in chunk.splitlines():
                            if "PRK_TEL|" not in line:
                                continue
                            last_tel_time = now
                            payload = line.split("PRK_TEL|", 1)[1].strip()
                            if payload.startswith("START "):
                                print(f"  [{elapsed:5.1f}s] {payload}")
                                if started_at is None:
                                    started_at = now
                            elif payload.startswith(("WAR_START ", "CAPITULATE ", "ANNEX ", "PEACE_CONF ", "SCHED ", "PUPPET ", "RELEASE_PUPPET ", "RELEASE_FREE ", "GOV_CHANGE ", "FACTION_CREATE ", "FACTION_JOIN ")):
                                print(f"  [{elapsed:5.1f}s] {payload}")
                            elif payload.startswith("WEEK "):
                                # Print once per new date
                                date_tok = _extract_date(payload)
                                if date_tok and date_tok != last_date_seen:
                                    last_date_seen = date_tok
                                    print(f"  [{elapsed:5.1f}s] Reached {date_tok}")
                            elif payload.startswith("DONE "):
                                print(f"  [{elapsed:5.1f}s] {payload}")
                                reached_done = True
                                stop_reason = "reached_until_date"
                                break

                if reached_done:
                    terminate_process(proc)
                    break

                # Auto-unpause & set speed 5 via X11/XTest shortly after PRK_TEL|START
                if not args.no_auto_input and started_at is not None and last_date_seen == "startup":
                    since_start = now - started_at
                    if unpause_attempts == 0 and since_start >= 3.0:
                        unpause_attempts += 1
                        ok_x, msg_x = send_unpause_and_speed5(args.display, send_space=True)
                        print(f"  [{elapsed:5.1f}s] [input] {msg_x} (ok={ok_x})")
                    elif unpause_attempts == 1 and since_start >= 15.0:
                        unpause_attempts += 1
                        ok_x, msg_x = send_unpause_and_speed5(args.display, send_space=True)
                        print(f"  [{elapsed:5.1f}s] [input retry] {msg_x} (ok={ok_x})")

                if proc.poll() is not None:
                    stop_reason = f"exited_early_rc_{proc.returncode}"
                    print(f"[warn] HOI4 exited early with code {proc.returncode}")
                    break

                if elapsed > args.timeout:
                    stop_reason = "max_timeout"
                    print(f"[warn] Max timeout ({args.timeout}s) reached; terminating HOI4.")
                    terminate_process(proc)
                    break

                if (now - last_tel_time) > args.stall_timeout:
                    stop_reason = "stall_timeout"
                    print(
                        f"[warn] No [PRK_TEL] output for {args.stall_timeout}s "
                        f"(last date: {last_date_seen}). "
                        "If HOI4 started paused, unpause / set speed 5."
                    )
                    terminate_process(proc)
                    break
    finally:
        signal.signal(signal.SIGINT, prev_sigint)
        signal.signal(signal.SIGTERM, prev_sigterm)
        if proc is not None and proc.poll() is None:
            terminate_process(proc)
        if stdout_log is not None:
            stdout_log.close()
        if stderr_log is not None:
            stderr_log.close()

    duration_sec = round(time.time() - start_wall, 2)

    # Archive logs
    archived_game_log = report_dir / "game.log"
    archived_error_log = report_dir / "error.log"
    if game_log_path.exists():
        shutil.copy2(game_log_path, archived_game_log)
    else:
        archived_game_log.write_text("", encoding="utf-8")

    if error_log_path.exists():
        shutil.copy2(error_log_path, archived_error_log)
    else:
        archived_error_log.write_text("", encoding="utf-8")

    meta = {
        "scenario": name,
        "until_date": until_date,
        "start_tag": start_tag,
        "git_head": get_git_head(),
        "duration_sec": duration_sec,
        "reached_done": reached_done,
        "stop_reason": stop_reason,
        "timestamp": timestamp,
    }
    (report_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    analysis = analyze_run(
        game_log=archived_game_log,
        error_log=archived_error_log,
        scenario=scenario,
        meta=meta,
    )
    (report_dir / "timeline.json").write_text(
        json.dumps(analysis, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    summary_md = render_markdown_summary(analysis)
    (report_dir / "summary.md").write_text(summary_md, encoding="utf-8")

    print(f"[report] Saved to {report_dir}")
    print(f"  Stop reason : {stop_reason} ({duration_sec}s)")
    print(f"  Weeks logged: {analysis['summary']['weeks_logged']}")
    print(f"  Events      : {len(analysis['events'])}")
    print(f"  Error lines : {analysis['errors']['total_lines']}")
    passed = analysis["assertions"]["passed"]
    failed = analysis["assertions"]["failed"]
    print(f"  Assertions  : {len(passed)} passed, {len(failed)} failed")
    for f_msg in failed:
        print(f"    FAIL: {f_msg}")

    return 0 if not failed else 1


def _extract_date(payload: str) -> str | None:
    idx = payload.find("date=")
    if idx == -1:
        return None
    rest = payload[idx + 5 :]
    end = rest.find(" tag=")
    return (rest[:end] if end != -1 else rest).strip()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Automated HOI4 Scenario Runner for Prykarpattia Mod"
    )
    parser.add_argument("--scenario", help="Scenario name (without .json) or path")
    parser.add_argument("--all", action="store_true", help="Run all scenarios in scenarios/")
    parser.add_argument("--until", help="Override target stop date (YYYY.M.D)")
    parser.add_argument("--start-tag", help="Override -start_tag=<TAG>")
    parser.add_argument("--timeout", type=int, default=900, help="Max run time in seconds")
    parser.add_argument(
        "--stall-timeout",
        type=int,
        default=180,
        help="Abort if no [PRK_TEL] log arrives for N seconds",
    )
    parser.add_argument(
        "--display",
        default=os.environ.get("DISPLAY", ":0"),
        help="X11 DISPLAY for HOI4 (defaults to $DISPLAY or :0)",
    )
    parser.add_argument("--cream-sh", type=Path, default=DEFAULT_CREAM_SH)
    parser.add_argument("--hoi4-bin", type=Path, default=DEFAULT_HOI4_BIN)
    parser.add_argument("--hoi4-data-dir", type=Path, default=DEFAULT_HOI4_DATA_DIR)
    parser.add_argument("--dry-run", action="store_true", help="Build submod only; do not launch HOI4")
    parser.add_argument(
        "--human-ai",
        action="store_true",
        help="Opt-in: pass -human_ai (WARNING: breaks AI front movement in HOI4 1.20)",
    )
    parser.add_argument("--no-auto-input", action="store_true", help="Do not send X11 unpause/speed-5 keys")
    parser.add_argument("--with-sound", action="store_true", help="Do not pass -nosound")
    parser.add_argument(
        "--keep-workshop-mods",
        action="store_true",
        help="Keep other enabled mods from dlc_load.json instead of isolating the mod",
    )
    parser.add_argument(
        "--keep-submod",
        action="store_true",
        help="Leave prk_scenario_telemetry.mod in HOI4 mod folder after exit",
    )
    parser.add_argument(
        "--diff",
        nargs=2,
        metavar=("REPORT_A", "REPORT_B"),
        help="Compare two archived report directories and exit",
    )
    args = parser.parse_args()

    if args.diff:
        print(diff_reports(Path(args.diff[0]), Path(args.diff[1])))
        return 0

    if args.all:
        paths = sorted(SCENARIOS_DIR.glob("*.json"))
        if not paths:
            print(f"No scenarios found in {SCENARIOS_DIR}")
            return 1
        rc = 0
        for sp in paths:
            rc |= run_single_scenario(sp, args)
        return rc

    if not args.scenario:
        parser.error("Provide --scenario <name>, --all, or --diff <A> <B>")

    candidate = Path(args.scenario)
    if not candidate.exists():
        candidate = SCENARIOS_DIR / f"{args.scenario}.json"
    if not candidate.exists():
        print(f"Scenario not found: {args.scenario}")
        return 1

    return run_single_scenario(candidate, args)


if __name__ == "__main__":
    raise SystemExit(main())
