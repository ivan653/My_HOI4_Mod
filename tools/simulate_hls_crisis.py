#!/usr/bin/env python3
"""
Discrete-time Monte Carlo & deterministic simulator for the Holoskiv (HLS)
Separatism Crisis and Roshen Chocolate Economy (HOI4 1.20 mod).

Reads real starting state/OOB/economy baselines directly from mod/ and simulates
day-by-day PP, CP, Stability, Roshen Chocolates, state-suppression tug-of-war,
and compromise trust outcomes across 5 villages (MLD, UHR, LKH, SKP, SRA).
"""

import glob
import os
import random
import re
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

VILLAGES = {
    "mld": {"name": "Molodyliv", "capital": 100, "states": [100, 388, 490], "force_timeout": 120},
    "uhr": {"name": "Uhornyky", "capital": 19, "states": [19, 17, 469, 203, 373], "force_timeout": 180},
    "lkh": {"name": "Lisnyi Khlibychyn", "capital": 22, "states": [22, 23, 25, 26, 337, 409, 429, 464, 475, 506, 554], "force_timeout": 380},
    "skp": {"name": "Skopivka", "capital": 92, "states": [92, 93, 210, 356, 447, 72], "force_timeout": 210},
    "sra": {"name": "Strupkiv Army", "capital": 579, "states": [579, 422], "force_timeout": 90},
}


def load_mod_baseline():
    hls_states = {}
    for p in glob.glob(os.path.join(ROOT, "mod/history/states/*.txt")):
        t = open(p, encoding="utf-8", errors="ignore").read()
        if re.search(r"owner\s*=\s*HLS\b", t):
            sid = int(re.search(r"id\s*=\s*(\d+)", t).group(1))
            mp = int(re.search(r"manpower\s*=\s*(\d+)", t).group(1))
            civ = sum(int(m.group(1)) for m in re.finditer(r"industrial_complex\s*=\s*(\d+)", t))
            mil = sum(int(m.group(1)) for m in re.finditer(r"arms_factory\s*=\s*(\d+)", t))
            hls_states[sid] = {"manpower": mp, "civ": civ, "mil": mil}

    oob = open(os.path.join(ROOT, "mod/history/units/HLS_1936.txt"), encoding="utf-8").read()
    divs = len(re.findall(r"division\s*=\s*\{", oob))
    battalions = divs * 3  # 3 infantry battalions per Holoskiv Garrison Division
    return hls_states, divs, battalions


def trust_to_status(trust):
    if trust >= 90:
        return "Integrated Puppet"
    if trust >= 70:
        return "Puppet"
    if trust >= 50:
        return "Colony"
    if trust >= 30:
        return "Dominion"
    return "Independence"


def simulate_run(baseline_states, battalions, strategy="ai_default", seed=42, max_days=500):
    rng = random.Random(seed)
    owned = set(baseline_states.keys())

    # Starting HLS parameters (from HLS - Holoskiv.txt + roshen_init_economy)
    pp = 0.0
    cp = 0.0
    stability = 0.35
    roshen = 50.0
    tax_rate = 20.0
    army_fund = 100.0
    social_fund = 100.0
    police_fund = 100.0
    oligarchic_pp_mod = -0.25  # HLS_oligarchic_grip
    deficit_active = False

    # Focus timeline (cost 5 = 35d, cost 7 = 49d)
    # Day 35: HLS_crisis_of_the_republic (+75 PP, +5% stab)
    # Day 70: HLS_defend_holoskiv (+40 CP, proclaims all 5 communes)
    # Day 119: HLS_curb_the_oligarchs (reduces oligarchic_pp_mod to -0.10) or HLS_empower_the_magnates (+120 PP)
    focus_path = "reform" if strategy in ("player_compromise", "player_mixed") else (
        rng.choice(["reform", "magnates", "junta"]) if strategy == "ai_default" else "junta"
    )

    communes_proclaimed = False
    ai_prefer_comp = {}

    # Village tracking
    v_state = {}
    for vid, vinfo in VILLAGES.items():
        v_state[vid] = {
            "started": False,
            "mode": None,  # "force" | "compromise"
            "resolved": False,
            "outcome": None,
            "timer": None,
            "trust": 40,
            "sep_states": set(s for s in vinfo["states"] if s != vinfo["capital"]),
            "gov_states": set(),
            "suppress_left": 0,
            "suppress_target": None,
            "roshen_cd": 0,
            "auto_cd": 0,
            "demand_timer": None,
            # AI village state
            "v_pp": 0.0,
            "v_cp": 0.0,
            "v_autonomy_cd": 0,
            "v_coop_cd": 0,
            "v_seize_left": 0,
            "v_seize_target": None,
        }

    counter_raid_timer = None
    min_pp = 0.0
    min_roshen = 50.0
    deficit_weeks = 0
    wars = 0
    suppress_presses = 0
    suppress_by_v = Counter()

    for day in range(1, max_days + 1):
        # --- Focus milestones ---
        if day == 35:
            pp += 75.0
            stability = min(1.0, stability + 0.05)
        elif day == 70:
            cp = min(200.0, cp + 40.0)
            communes_proclaimed = True
            # Transfer 5 capitals to communes
            for vid, vinfo in VILLAGES.items():
                owned.discard(vinfo["capital"])
                ai_prefer_comp[vid] = rng.random() < 0.5
        elif day == 119:
            if focus_path == "reform":
                oligarchic_pp_mod = -0.10
            elif focus_path == "magnates":
                pp += 120.0
        elif day == 168:
            if focus_path == "reform":
                stability = min(1.0, stability + 0.10)
        elif day == 238:
            if focus_path == "reform":
                oligarchic_pp_mod = 0.15  # HLS_reformed_administration

        # --- Daily PP & CP gain for HLS ---
        stab_pp_mod = max(-0.5, (stability - 0.5) * 0.4) if stability < 0.5 else (stability - 0.5) * 0.2
        police_pp_mod = (police_fund - 100.0) * 0.0015
        pp_factor = 1.0 + oligarchic_pp_mod + stab_pp_mod + police_pp_mod
        focus_drain = 1.0 if day <= 350 else 0.0
        pp += max(0.0, 2.0 * pp_factor) - focus_drain
        cp = min(200.0, cp + 0.4)
        min_pp = min(min_pp, pp)

        # --- Weekly Roshen Chocolate Economy tick ---
        if day % 7 == 0:
            total_pop = sum(baseline_states[s]["manpower"] for s in owned if s in baseline_states)
            total_civ = sum(baseline_states[s]["civ"] for s in owned if s in baseline_states)
            pop_earnings = total_pop / 140.0
            tax_income = pop_earnings * (tax_rate / 100.0)
            weekly_income = 2.0 + total_civ * 1.5 + tax_income

            army_cost = battalions * 0.30 * (army_fund / 100.0)
            social_cost = total_pop * 0.0005 * (social_fund / 100.0)
            police_cost = total_pop * 0.00035 * (police_fund / 100.0)
            weekly_net = weekly_income - (army_cost + social_cost + police_cost)
            roshen += weekly_net
            min_roshen = min(min_roshen, roshen)
            deficit_active = roshen < 0
            if deficit_active:
                deficit_weeks += 1

        if not communes_proclaimed:
            continue

        # --- Tick active suppression, village seizing, cooldowns, missions ---
        for vid, vs in v_state.items():
            if vs["resolved"]:
                continue

            if vs["roshen_cd"] > 0:
                vs["roshen_cd"] -= 1
            if vs["auto_cd"] > 0:
                vs["auto_cd"] -= 1
            if vs["v_autonomy_cd"] > 0:
                vs["v_autonomy_cd"] -= 1
            if vs["v_coop_cd"] > 0:
                vs["v_coop_cd"] -= 1

            # Village daily PP & CP
            vs["v_pp"] += 1.05 if day > 105 else 0.85
            vs["v_cp"] = min(200.0, vs["v_cp"] + 0.4)

            # Ongoing HLS state suppression (35 days)
            if vs["suppress_left"] > 0:
                vs["suppress_left"] -= 1
                if vs["suppress_left"] == 0 and vs["suppress_target"] is not None:
                    st = vs["suppress_target"]
                    vs["sep_states"].discard(st)
                    vs["gov_states"].add(st)
                    vs["suppress_target"] = None

            # Ongoing AI village seize_state (35 days)
            if vs["v_seize_left"] > 0:
                vs["v_seize_left"] -= 1
                if vs["v_seize_left"] == 0 and vs["v_seize_target"] is not None:
                    st = vs["v_seize_target"]
                    vs["gov_states"].discard(st)
                    vs["sep_states"].add(st)
                    vs["v_seize_target"] = None

            # Force mode timer
            if vs["mode"] == "force":
                if len(vs["sep_states"]) == 0:
                    vs["resolved"] = True
                    vs["outcome"] = "Crushed (No War)"
                    stability = min(1.0, stability + 0.05)
                    continue
                vs["timer"] -= 1
                if vs["timer"] <= 0:
                    vs["resolved"] = True
                    vs["outcome"] = f"War ({len(vs['sep_states'])}/{len(VILLAGES[vid]['states'])-1} sep states)"
                    wars += 1
                    for st in vs["sep_states"]:
                        owned.discard(st)
                    continue

            # Compromise mode timer & periodic demands (every 42d)
            if vs["mode"] == "compromise":
                vs["demand_timer"] -= 1
                if vs["demand_timer"] <= 0:
                    vs["demand_timer"] = 42
                    accept = (strategy != "ai_default" and pp >= 10) or (strategy == "ai_default" and rng.random() < 0.60)
                    if accept:
                        pp -= 10.0
                        vs["trust"] = min(100, vs["trust"] + 15)
                    else:
                        vs["trust"] = max(0, vs["trust"] - 15)

                vs["timer"] -= 1
                if vs["timer"] <= 0:
                    vs["resolved"] = True
                    accept_settlement = True if strategy != "ai_default" else (rng.random() < 0.75)
                    if accept_settlement:
                        status = trust_to_status(vs["trust"])
                        vs["outcome"] = f"Compromise: {status} ({vs['trust']}%)"
                        for st in VILLAGES[vid]["states"]:
                            owned.discard(st)
                    else:
                        vs["outcome"] = "Refused Compromise -> War"
                        wars += 1
                        for st in vs["sep_states"]:
                            owned.discard(st)
                    continue

        # --- Underground counter-raid every 35 days (hls_crisis.1) ---
        if counter_raid_timer is not None:
            counter_raid_timer -= 1
            if counter_raid_timer <= 0:
                counter_raid_timer = 35
                pacified_pool = [
                    (vid, st)
                    for vid, vs in v_state.items()
                    if vs["mode"] == "force" and not vs["resolved"]
                    for st in vs["gov_states"]
                ]
                if pacified_pool:
                    r_vid, r_st = rng.choice(pacified_pool)
                    v_state[r_vid]["gov_states"].discard(r_st)
                    v_state[r_vid]["sep_states"].add(r_st)

        # --- HLS chooses strategy for unstarted villages ---
        for vid in ["sra", "mld", "uhr", "skp", "lkh"]:
            vs = v_state[vid]
            if vs["started"] or vs["resolved"]:
                continue
            if strategy == "ai_default":
                want_comp = ai_prefer_comp[vid]
            elif strategy == "player_force":
                want_comp = False
            elif strategy == "player_compromise":
                want_comp = True
            elif strategy == "player_mixed":
                # Force SRA, MLD, UHR; compromise SKP, LKH
                want_comp = vid in ("skp", "lkh")
            else:
                want_comp = False

            vs["started"] = True
            if want_comp:
                vs["mode"] = "compromise"
                vs["timer"] = 140
                vs["demand_timer"] = 40
            else:
                vs["mode"] = "force"
                cp = min(200.0, cp + 10.0)
                vs["timer"] = VILLAGES[vid]["force_timeout"]

        # --- HLS presses suppression & concession decisions ---
        for vid in ["sra", "mld", "uhr", "skp", "lkh"]:
            vs = v_state[vid]
            if vs["resolved"] or not vs["started"]:
                continue
            if vs["mode"] == "force":
                if vs["suppress_left"] == 0 and vs["sep_states"] and cp >= 10.0 and pp >= 10.0:
                    cp -= 10.0
                    pp -= 10.0
                    suppress_presses += 1
                    suppress_by_v[vid] += 1
                    vs["suppress_target"] = next(iter(vs["sep_states"]))
                    vs["suppress_left"] = 35
            elif vs["mode"] == "compromise":
                if vs["roshen_cd"] == 0 and roshen >= 40.0 and pp >= 5.0 and vs["trust"] < 85:
                    roshen -= 40.0
                    pp -= 5.0
                    vs["trust"] = min(100, vs["trust"] + 12)
                    vs["roshen_cd"] = 35
                elif vs["auto_cd"] == 0 and pp >= 20.0 and vs["trust"] < 85:
                    pp -= 20.0
                    vs["trust"] = min(100, vs["trust"] + 10)
                    vs["auto_cd"] = 35

        # --- AI Villages press universal decisions ---
        for vid, vs in v_state.items():
            if vs["resolved"]:
                continue
            if vs["mode"] == "force":
                # AI village seizes back gov_states (20 CP + 20 PP)
                if vs["v_seize_left"] == 0 and vs["gov_states"] and vs["v_cp"] >= 20.0 and vs["v_pp"] >= 20.0:
                    vs["v_cp"] -= 20.0
                    vs["v_pp"] -= 20.0
                    vs["v_seize_target"] = next(iter(vs["gov_states"]))
                    vs["v_seize_left"] = 35
            else:
                # AI village pushes autonomy (factor 6) vs cooperative concessions (factor 4)
                if vs["v_autonomy_cd"] == 0 and vs["v_pp"] >= 25.0 and rng.random() < 0.60:
                    vs["v_pp"] -= 25.0
                    vs["trust"] = max(0, vs["trust"] - 15)
                    vs["v_autonomy_cd"] = 25
                elif vs["v_coop_cd"] == 0 and vs["v_pp"] >= 20.0:
                    vs["v_pp"] -= 20.0
                    vs["trust"] = min(100, vs["trust"] + 15)
                    vs["v_coop_cd"] = 25

        # Fallback uprising at day 300 if any village was never started
        if day == 300:
            for vid, vs in v_state.items():
                if not vs["started"] and not vs["resolved"]:
                    vs["resolved"] = True
                    vs["outcome"] = "Ignored -> Fallback War"
                    wars += 1

    return {
        "outcomes": {vid: vs["outcome"] for vid, vs in v_state.items()},
        "wars": wars,
        "end_pp": round(pp, 1),
        "min_pp": round(min_pp, 1),
        "end_cp": round(cp, 1),
        "end_roshen": round(roshen, 1),
        "min_roshen": round(min_roshen, 1),
        "deficit_weeks": deficit_weeks,
        "end_states": len(owned),
        "suppress_presses": suppress_presses,
        "suppress_by_v": suppress_by_v,
    }


def run_batch(baseline_states, battalions, strategy, n=200):
    per_village = {vid: Counter() for vid in VILLAGES}
    total_wars = 0
    avg_end_roshen = 0.0
    avg_min_pp = 0.0
    avg_end_states = 0.0
    deficit_runs = 0
    avg_presses = 0.0
    presses_by_v = Counter()

    for i in range(n):
        res = simulate_run(baseline_states, battalions, strategy=strategy, seed=1000 + i)
        total_wars += res["wars"]
        avg_end_roshen += res["end_roshen"]
        avg_min_pp += res["min_pp"]
        avg_end_states += res["end_states"]
        avg_presses += res["suppress_presses"]
        presses_by_v.update(res["suppress_by_v"])
        if res["deficit_weeks"] > 0:
            deficit_runs += 1
        for vid, out in res["outcomes"].items():
            # Bucket war outcomes cleanly
            key = "War (Failed Suppression)" if out and out.startswith("War (") else out
            per_village[vid][key] += 1

    print(f"\n=== STRATEGY: {strategy} (N={n} runs) ===")
    print(
        f"Avg Wars: {total_wars/n:.2f}/5 | Avg Remaining HLS States: {avg_end_states/n:.1f}/48 | "
        f"Avg Raid Presses: {avg_presses/n:.1f} | Avg Min PP: {avg_min_pp/n:.1f} | "
        f"Avg End Roshen: {avg_end_roshen/n:.1f} | Runs w/ Roshen Deficit: {deficit_runs}/{n}"
    )
    for vid in ["sra", "mld", "uhr", "skp", "lkh"]:
        top = ", ".join(f"{k}: {v*100/n:.0f}%" for k, v in per_village[vid].most_common(4))
        print(f"  {vid.upper():3s} ({len(VILLAGES[vid]['states']):2d} st, avg raids {presses_by_v[vid]/n:.2f}): {top}")


if __name__ == "__main__":
    states, divs, bns = load_mod_baseline()
    print(f"Loaded HLS baseline from mod/: {len(states)} states, {divs} divs ({bns} battalions), "
          f"{sum(s['manpower'] for s in states.values())} pop, "
          f"{sum(s['civ'] for s in states.values())} civ, {sum(s['mil'] for s in states.values())} mil.")
    for strat in ["ai_default", "player_force", "player_compromise", "player_mixed"]:
        run_batch(states, bns, strat, n=200)
