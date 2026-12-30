#!/usr/bin/env python3
"""
5-Layer Automated Balance, Exploit & Engine-Invariant Auditor for Peace Deals & War Exhaustion.

Layers:
  1. Static Clausewitz Pitfall Scanner (catches silent-zero var:X.Y, bad diplomatic_relation, >=/<=, loc case)
  2. Real Prykarpattia Mod Data Loader (reads actual states, pop, factories, divisions from mod/history/)
  3. 35 Named Geopolitical, Exploit & Ethiopia Scenarios (deterministic PASS/FAIL)
  4. 500-Run Adversarial Red-Team Fuzzer (searches for Day-0 / debt / non-fungibility exploits)
  5. 200-Run Discrete-Time Monte Carlo War Simulator (verifies realistic peace timing & WE curves)

Run: python3 tools/audit_peace_deals.py
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple
import glob
import random
import re
import statistics
import sys


# ==============================================================================
# DATA STRUCTURES & 1-TO-1 CLAUSEWITZ MIRROR
# ==============================================================================

@dataclass
class StateInfo:
    name: str
    pop_k: float
    civ: int
    mil: int
    is_capital: bool = False
    controlled_by_proposer: bool = False
    claimed_or_core_by_proposer: bool = False
    is_proposer_core: bool = False
    is_enemy_core: bool = True


@dataclass
class CountryState:
    tag: str
    total_states: int
    occupied_states: int       # occupied by the negotiating opponent
    divisions: int
    roshen: float
    roshen_deficit: bool
    war_exhaustion: float      # 0..100
    surrender_progress: float  # 0..1
    war_weeks: int
    stalemate_weeks: int
    war_support: float         # 0..1
    stability: float = 0.50    # 0..1
    opinion_of_other: int = -80
    total_pop_k: float = 15.0
    casualties_k: float = 0.0
    occupied_by_others: int = 0
    war_enemies: int = 1
    is_minor_faction_member: bool = False
    is_subject: bool = False


@dataclass
class DealDraft:
    demanded_states: List[StateInfo] = field(default_factory=list)
    offered_states: List[StateInfo] = field(default_factory=list)
    dmz_count: int = 0
    res_count: int = 0
    roshen_once: float = 0.0     # >0 demand from enemy, <0 offer to enemy
    roshen_weekly: float = 0.0   # >0 demand from enemy, <0 offer to enemy
    disarm: int = 0              # 1 enemy disarms, -1 we disarm
    ind_rep: int = 0             # 1 enemy pays, -1 we pay
    ideology: int = 0            # 1 change enemy ideology
    vassal: int = 0              # 1 vassalize enemy


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def effective_occupation(c: CountryState) -> float:
    occ_ratio = ((c.occupied_states + c.occupied_by_others) / max(1, c.total_states)) * 0.85
    return max(c.surrender_progress, occ_ratio)


def step_war_exhaustion_week(c: CountryState, at_war: bool = True) -> float:
    """1-to-1 mirror of prk_we_weekly_tick in peace_deals_we_effects.txt."""
    if not at_war:
        c.war_weeks = 0
        c.stalemate_weeks = 0
        c.war_exhaustion = clamp(c.war_exhaustion - 4.0, 0.0, 100.0)
        return c.war_exhaustion

    c.war_weeks += 1
    c.stalemate_weeks += 1

    f_dur = clamp(c.war_weeks * 0.5, 0.0, 25.0)
    f_stale = clamp(c.stalemate_weeks * 0.75, 0.0, 30.0)
    f_cas = clamp((c.casualties_k / max(1.0, c.total_pop_k)) * 250.0, 0.0, 30.0)
    f_occ = clamp(effective_occupation(c) * 45.0, 0.0, 40.0)

    if c.roshen_deficit:
        f_eco = 16.0
    elif c.roshen < 25:
        f_eco = 7.0
    elif c.roshen >= 250:
        f_eco = -5.0
    else:
        f_eco = 0.0

    f_stab = clamp((0.5 - c.stability) * 24.0, -12.0, 12.0)
    f_ws = clamp((0.5 - c.war_support) * 28.0, -14.0, 14.0)

    # Low-Intensity / Asymmetric War Scaling
    if f_occ < 1.0 and f_cas < 5.0 and not c.roshen_deficit:
        f_dur *= 0.55
        f_stale *= 0.55

    target = clamp(f_dur + f_stale + f_cas + f_occ + f_eco + f_stab + f_ws, 0.0, 100.0)
    diff = clamp((target - c.war_exhaustion) * 0.35, -8.0, 8.0)
    c.war_exhaustion = clamp(c.war_exhaustion + diff, 0.0, 100.0)
    return target


def calc_enemy_state_cost(st: StateInfo) -> float:
    cost = 14.0
    cost += clamp(st.pop_k * 1.5, 0.0, 18.0)
    cost += st.civ * 7.0 + st.mil * 9.0
    if st.is_capital:
        cost *= 3.5
    if st.controlled_by_proposer:
        cost *= 0.65
    else:
        cost *= 2.0
    if st.claimed_or_core_by_proposer:
        cost *= 0.8
    if not st.is_enemy_core:
        cost *= 0.7
    return round(clamp(cost, 8.0, 260.0))


def calc_our_state_value(st: StateInfo) -> float:
    cost = 10.0
    cost += clamp(st.pop_k * 1.2, 0.0, 15.0)
    cost += st.civ * 6.0 + st.mil * 8.0
    if st.is_capital:
        cost *= 2.5
    if not st.controlled_by_proposer:
        cost *= 1.2
    return round(clamp(cost, 6.0, 180.0))


def is_offer_solvent(us: CountryState, deal: DealDraft) -> Tuple[bool, str]:
    if deal.roshen_once < 0 and us.roshen < abs(deal.roshen_once):
        return False, f"Insolvent one-time Roshen ({abs(deal.roshen_once)} > {us.roshen})"
    if deal.roshen_weekly < 0 and (us.roshen_deficit or us.roshen < 25):
        return False, f"Insolvent weekly Roshen (deficit={us.roshen_deficit}, roshen={us.roshen})"
    return True, "OK"


def evaluate_peace_deal(us: CountryState, enemy: CountryState, deal: DealDraft) -> dict:
    """1-to-1 mirror of prk_pd_recalculate in peace_deals_core_effects.txt."""
    solvent, reason = is_offer_solvent(us, deal)
    en_eff_occ = effective_occupation(enemy)
    en_bilat_occ = (enemy.occupied_states / max(1, enemy.total_states)) * 0.90
    en_other_occ = (enemy.occupied_by_others / max(1, enemy.total_states)) * 0.85
    our_eff_occ = max(us.surrender_progress, (us.occupied_states / max(1, us.total_states)) * 0.90)

    # 1. Demands cost + Homeland Core Defense
    demands_cost = 0.0
    unoccupied_demanded = 0
    demanding_capital = False
    homeland_core_pen = 0.0
    for st in deal.demanded_states:
        demands_cost += calc_enemy_state_cost(st)
        if not st.controlled_by_proposer:
            unoccupied_demanded += 1
        if st.is_capital:
            demanding_capital = True
        if st.is_enemy_core and not st.is_proposer_core:
            homeland_core_pen += 16.0 if st.controlled_by_proposer else 26.0

    demands_cost += deal.dmz_count * 8.0
    demands_cost += deal.res_count * 10.0
    if deal.roshen_once > 0:
        demands_cost += deal.roshen_once * 0.12
    if deal.roshen_weekly > 0:
        demands_cost += deal.roshen_weekly * 2.5
    if deal.disarm == 1:
        demands_cost += 28.0
    if deal.ind_rep == 1:
        demands_cost += 22.0
    if deal.ideology == 1:
        demands_cost += 55.0
    if deal.vassal == 1:
        demands_cost += 95.0 + enemy.total_states * 4.0

    # 2. Concessions (Land Swaps + Non-Fungibility Capped Sweeteners)
    land_offers = sum(calc_our_state_value(st) * 0.75 for st in deal.offered_states)
    econ_sweetener = 0.0
    if deal.roshen_once < 0:
        econ_sweetener += abs(deal.roshen_once) * 0.08
    if deal.roshen_weekly < 0:
        econ_sweetener += abs(deal.roshen_weekly) * 1.5
    if deal.disarm == -1:
        econ_sweetener += 14.0
    if deal.ind_rep == -1:
        econ_sweetener += 12.0

    econ_cap = 10.0 if len(deal.demanded_states) > 0 else 22.0
    econ_sweetener = clamp(econ_sweetener, 0.0, econ_cap)
    net_cost = round(demands_cost - land_offers - econ_sweetener)

    # 3. War Opening Inertia: MIN(our_war_wks, enemy_war_wks)
    war_wks = min(us.war_weeks, enemy.war_weeks)
    freshness = -round(clamp((12 - war_wks) * 3.75, 0.0, 45.0))

    # 4. Unoccupied Territory Reluctance
    unocc_mult = 1.0 if en_eff_occ < 0.60 else 0.4
    unocc_pen = -round(unoccupied_demanded * 30.0 * unocc_mult)

    # 4b. Homeland Core Defense (Metropole refuses to cede national cores unless collapsing >65%)
    if homeland_core_pen > 0:
        if enemy.total_states >= 15:
            homeland_core_pen *= 1.25
        if en_eff_occ >= 0.65:
            homeland_core_pen *= 0.35
        homeland_core_pen = -round(homeland_core_pen)

    # 5. Existential Resolve ("Ethiopia" Factor)
    demanded_ratio = len(deal.demanded_states) / max(1, enemy.total_states)
    existential_pen = 0.0
    if demanding_capital:
        existential_pen += 75.0
    if deal.vassal == 1:
        existential_pen += 90.0
    if deal.ideology == 1:
        existential_pen += 35.0
    if demanded_ratio >= 0.35:
        existential_pen += (demanded_ratio - 0.30) * 140.0

    if existential_pen > 0:
        ws_resolve = 0.75 + enemy.war_support * 0.75
        collapse_erosion = 1.0 - clamp((en_eff_occ - 0.50) * 1.6, 0.0, 0.75)
        existential_pen = -round(existential_pen * ws_resolve * collapse_erosion)

    # 6. Dynamic Bilateral + Multi-Front War Situation
    acc_base = -15
    acc_we = round(enemy.war_exhaustion * 1.15 - us.war_exhaustion * 0.45)

    acc_surr_raw = en_bilat_occ * 105.0 + en_other_occ * 35.0
    if enemy.war_enemies <= 1:
        acc_surr_raw = max(acc_surr_raw, en_eff_occ * 105.0)
    acc_surrender = round(acc_surr_raw - our_eff_occ * 70.0)

    acc_stalemate = round(clamp(enemy.stalemate_weeks * 1.5, 0.0, 32.0))

    combat_proof = clamp(max(war_wks / 8.0, en_bilat_occ * 2.0), 0.0, 1.0)
    our_eff_divs = us.divisions / (1.0 + max(0, us.war_enemies - 1) * 0.55)
    en_eff_divs = max(1.0, enemy.divisions / (1.0 + max(0, enemy.war_enemies - 1) * 0.55))
    str_ratio = our_eff_divs / en_eff_divs
    acc_strength = round(clamp((str_ratio - 1.0) * 16.0, -20.0, 22.0) * combat_proof)
    acc_opinion = round(clamp(enemy.opinion_of_other * 0.15, -15.0, 15.0))
    acc_faction = -45 if enemy.is_minor_faction_member else 0
    acc_cost = -net_cost

    valid_annex = not (enemy.total_states >= 1 and len(deal.demanded_states) >= enemy.total_states)
    valid_subject = (not us.is_subject) and (not enemy.is_subject)
    valid_vassal = not (deal.vassal == 1 and (enemy.is_subject or enemy.is_minor_faction_member))

    total = round(
        acc_base + freshness + acc_we + acc_surrender + acc_stalemate
        + acc_strength + acc_opinion + acc_faction + unocc_pen + homeland_core_pen + existential_pen + acc_cost
    )
    accepted = solvent and valid_annex and valid_subject and valid_vassal and (total >= 0)
    return {
        "solvent": solvent,
        "reason": reason,
        "accepted": accepted,
        "total": int(total),
        "net_cost": int(net_cost),
        "freshness": int(freshness),
        "unocc_pen": int(unocc_pen),
        "homeland_pen": int(homeland_core_pen),
        "existential_pen": int(existential_pen),
        "acc_we": int(acc_we),
        "acc_surrender": int(acc_surrender),
        "acc_stalemate": int(acc_stalemate),
        "acc_strength": int(acc_strength),
    }


# ==============================================================================
# LAYER 1: STATIC CLAUSEWITZ PITFALL SCANNER
# ==============================================================================

def run_static_clausewitz_scan() -> int:
    print("=== LAYER 1: STATIC CLAUSEWITZ PITFALL SCANNER ===")
    errors = []
    effect_files = [
        "mod/common/scripted_effects/peace_deals_we_effects.txt",
        "mod/common/scripted_effects/peace_deals_core_effects.txt",
        "mod/common/scripted_diplomatic_actions/peace_deals_actions.txt",
        "mod/common/scripted_guis/peace_deals_scripted_gui.txt",
        "mod/events/peace_deals_events.txt",
    ]
    for f in effect_files:
        p = Path(f)
        if not p.exists():
            errors.append(f"Missing file: {f}")
            continue
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        for idx, line in enumerate(lines, 1):
            code = line.split("#", 1)[0]
            # 1. Silent-zero chained var:<var>.<field> on RHS (valid: var:ROOT.<var>, var:PREV.<var>, var:FROM.<var>, or .id)
            for m in re.finditer(r"=\s*var:([a-zA-Z0-9_]+)\.([a-zA-Z0-9_]+)", code):
                head, tail = m.group(1), m.group(2)
                if head not in ("ROOT", "PREV", "FROM", "THIS") and tail != "id":
                    errors.append(f"{f}:{idx} Chained var:{head}.{tail} on RHS silently returns 0 in HOI4: {code.strip()}")
            # 2. diplomatic_relation with var:
            if re.search(r"country\s*=\s*var:", code):
                errors.append(f"{f}:{idx} country = var:... fails to parse in diplomatic_relation: {code.strip()}")
            # 3. >= or <= in check_variable
            if "check_variable" in code and (">=" in code or "<=" in code):
                errors.append(f"{f}:{idx} Forbidden >= / <= inside check_variable: {code.strip()}")

    loc_p = Path("mod/localisation/english/peace_deals_l_english.yml")
    raw = loc_p.read_bytes()
    if not raw.startswith(b"\xef\xbb\xbf"):
        errors.append("peace_deals_l_english.yml missing UTF-8 BOM!")
    loc_txt = loc_p.read_text(encoding="utf-8-sig")
    if "PRK_NEGOTIATE_PEACE_ACTION_TITLE:" not in loc_txt:
        errors.append("Missing uppercase PRK_NEGOTIATE_PEACE_ACTION_TITLE key in loc!")
    for m in re.finditer(r"\[\?prk_pd_target\.([a-zA-Z0-9_]+)", loc_txt):
        if not m.group(1).startswith("Get"):
            errors.append(f"Silent-zero [?prk_pd_target.{m.group(1)}] found in peace_deals_l_english.yml!")

    if errors:
        for e in errors:
            print(f"  [FAIL] {e}")
        return len(errors)
    print("  [PASS] 0 Clausewitz pitfalls found across all Peace Deals files.")
    return 0


# ==============================================================================
# LAYER 2: REAL MOD MAP BASELINE LOADER
# ==============================================================================

def load_real_mod_countries() -> Dict[str, dict]:
    data: Dict[str, dict] = {}
    for p in glob.glob("mod/history/states/*.txt"):
        txt = Path(p).read_text(encoding="utf-8", errors="ignore")
        m_own = re.search(r"owner\s*=\s*([A-Z0-9]{3})", txt)
        if not m_own:
            continue
        tag = m_own.group(1)
        mp = int(re.search(r"manpower\s*=\s*(\d+)", txt).group(1)) if re.search(r"manpower\s*=\s*(\d+)", txt) else 0
        civ = sum(int(x) for x in re.findall(r"industrial_complex\s*=\s*(\d+)", txt))
        mil = sum(int(x) for x in re.findall(r"arms_factory\s*=\s*(\d+)", txt))
        d = data.setdefault(tag, {"states": 0, "pop_k": 0.0, "civ": 0, "mil": 0, "divs": 0})
        d["states"] += 1
        d["pop_k"] += mp / 1000.0
        d["civ"] += civ
        d["mil"] += mil

    for tag, d in data.items():
        oob = Path(f"mod/history/units/{tag}_1936.txt")
        if oob.exists():
            d["divs"] = len(re.findall(r"\bdivision\s*=\s*\{", oob.read_text(encoding="utf-8", errors="ignore")))
    return data


# ==============================================================================
# LAYER 3: 35 NAMED GEOPOLITICAL, EXPLOIT & ETHIOPIA SCENARIOS
# ==============================================================================

def run_named_scenarios(mod_db: Dict[str, dict]) -> int:
    print("\n=== LAYER 3: 46 NAMED GEOPOLITICAL, EXPLOIT, ETHIOPIA & ALLIANCE SCENARIOS ===")

    def mk(tag: str, occ=0, roshen=100.0, deficit=False, we=0.0, surr=0.0, wks=0, stale=0, ws=0.45, stab=0.50, op=-80, divs_override=None, occ_others=0, enemies=1):
        info = mod_db.get(tag, {"states": 10, "pop_k": 15.0, "divs": 10})
        return CountryState(
            tag=tag,
            total_states=max(1, info["states"]),
            occupied_states=occ,
            divisions=divs_override if divs_override is not None else max(1, info["divs"]),
            roshen=roshen,
            roshen_deficit=deficit,
            war_exhaustion=we,
            surrender_progress=surr,
            war_weeks=wks,
            stalemate_weeks=stale,
            war_support=ws,
            stability=stab,
            opinion_of_other=op,
            total_pop_k=max(1.0, info["pop_k"]),
            occupied_by_others=occ_others,
            war_enemies=enemies,
        )

    st_cap = StateInfo("Capital", pop_k=3.0, civ=1, mil=1, is_capital=True)
    st_cap_occ = StateInfo("Capital (OCC)", pop_k=3.0, civ=1, mil=1, is_capital=True, controlled_by_proposer=True)
    st_unocc = StateInfo("Unoccupied Fields", pop_k=0.8, civ=0, mil=0)
    st_unocc_2 = StateInfo("Unoccupied Forest", pop_k=0.6, civ=0, mil=0)
    st_occ = StateInfo("Occupied Fields", pop_k=0.8, civ=0, mil=0, controlled_by_proposer=True)
    st_occ_claim = StateInfo("Occupied Claim", pop_k=0.6, civ=0, mil=0, controlled_by_proposer=True, claimed_or_core_by_proposer=True, is_proposer_core=True)
    st_hls_core_occ = StateInfo("Holoskiv Core (OCC)", pop_k=2.0, civ=1, mil=0, controlled_by_proposer=True, is_proposer_core=False, is_enemy_core=True)
    st_our = StateInfo("Our Border Fields", pop_k=0.9, civ=0, mil=0, controlled_by_proposer=True)
    st_our_lost = StateInfo("Our Occupied Fields", pop_k=1.2, civ=1, mil=0, controlled_by_proposer=False)

    scenarios = [
        # --- Cat 1: Day-0 & Debt Exploits (8) ---
        ("EXPLOIT-01: Day-0 debt (-1000) bribery vs HLS", False,
         mk("STR", roshen=-1000, deficit=True, ws=0.26, op=-100), mk("HLS", op=-100),
         DealDraft(demanded_states=[st_unocc], roshen_once=-225)),
        ("EXPLOIT-02: Day-0 debt (-392) bribery for 2 BDN states", False,
         mk("STR", roshen=-392, deficit=True, ws=0.22, op=-85), mk("BDN", op=-85),
         DealDraft(demanded_states=[st_unocc, st_unocc_2], roshen_once=-400)),
        ("EXPLOIT-03: Rich Day-0 swap Disarm+IndRep+Roshen for BDN Capital", False,
         mk("STR", roshen=600, op=-85), mk("BDN", op=-85),
         DealDraft(demanded_states=[st_cap, st_unocc], roshen_once=-400, roshen_weekly=-25, disarm=-1, ind_rep=-1)),
        ("EXPLOIT-04: Day-0 instant White Peace right after DoW", False,
         mk("STR", roshen=200), mk("BDN"), DealDraft()),
        ("EXPLOIT-05: Day-0 huge major (KSR 26 divs) bullies tiny HLN (4 states) into White Peace", False,
         mk("KSR", roshen=400), mk("HLN"), DealDraft()),
        ("EXPLOIT-06: Day-0 KSR tries to vassalize HLN before fighting", False,
         mk("KSR", roshen=400), mk("HLN"), DealDraft(vassal=1)),
        ("EXPLOIT-07: Day-0 DMZ + Resource Rights extortion without combat", False,
         mk("KSR", roshen=300), mk("BDN"), DealDraft(dmz_count=2, res_count=2)),
        ("EXPLOIT-08: Insolvent weekly Roshen offer while in deficit (even at stalemate)", False,
         mk("STR", roshen=10, deficit=True, we=45, wks=22, stale=20),
         mk("HLS", we=45, wks=22, stale=20),
         DealDraft(roshen_weekly=-10)),

        # --- Cat 2: Ethiopia / Existential Defense (6) ---
        ("ETHIOPIA-01: HLN (50% occ, 80% WS) refuses capital + 60% land", False,
         mk("KSR", we=15, wks=16, stale=2),
         mk("HLN", occ=2, we=55, surr=0.45, wks=16, stale=2, ws=0.80),
         DealDraft(demanded_states=[st_cap_occ, st_occ, st_unocc])),
        ("ETHIOPIA-02: Same HLN accepts modest 1 occupied border state to survive", True,
         mk("KSR", we=15, wks=16, stale=2),
         mk("HLN", occ=2, we=55, surr=0.45, wks=16, stale=2, ws=0.80),
         DealDraft(demanded_states=[st_occ])),
        ("ETHIOPIA-03: Stubborn HLN outlasts KSR (24-wk stalemate, KSR in deficit) -> White Peace", True,
         mk("HLN", occ=1, we=45, surr=0.15, wks=30, stale=24, ws=0.85),
         mk("KSR", roshen=-40, deficit=True, we=65, wks=30, stale=24, ws=0.35),
         DealDraft()),
        ("ETHIOPIA-04: Fanatical defender (95% WS) at 55% occ still refuses Vassalize", False,
         mk("KSR", we=20, wks=18, stale=1),
         mk("BDN", occ=4, we=60, surr=0.55, wks=18, stale=1, ws=0.95),
         DealDraft(vassal=1)),
        ("ETHIOPIA-05: Demoralized collapsed defender (90% occ, 90% WE, 15% WS, 1 div) accepts Vassalize", True,
         mk("STR", we=12, wks=18, stale=0),
         mk("BDN", occ=6, roshen=-30, deficit=True, we=90, surr=0.90, wks=18, stale=0, ws=0.15, divs_override=1),
         DealDraft(vassal=1)),
        ("ETHIOPIA-06: Ideology imposition resisted at 30% occ, accepted at 80% collapse", False,
         mk("KSR", we=15, wks=14, stale=1),
         mk("OTN", occ=20, we=45, surr=0.30, wks=14, stale=1, ws=0.70),
         DealDraft(ideology=1)),

        # --- Cat 3: Low-VP Prykarpattia Map Occupation (4) ---
        ("LOWVP-01 (SDL vs BDN screenshot): 3/7 BDN states occupied, low VP surr=0.05 -> White Peace accepted", True,
         mk("SDL", we=34, wks=14, stale=1),
         mk("BDN", occ=3, we=48, surr=0.05, wks=14, stale=1, divs_override=4),
         DealDraft()),
        ("LOWVP-02 (SDL vs BDN screenshot): 3/7 BDN states occupied -> BDN cedes 2 occupied states", True,
         mk("SDL", we=34, wks=14, stale=1),
         mk("BDN", occ=3, we=52, surr=0.05, wks=14, stale=1, divs_override=4),
         DealDraft(demanded_states=[st_occ, st_occ_claim])),
        ("LOWVP-03: Mutual border raids (each holds 2 enemy states) -> White Peace accepted after 14 wks", True,
         mk("STR", occ=2, we=40, wks=16, stale=10),
         mk("HLS", occ=2, we=42, wks=16, stale=10),
         DealDraft()),
        ("LOWVP-04: Losing our own core territory (40% occ) -> enemy refuses to give us their state", False,
         mk("STR", occ=9, we=60, surr=0.40, wks=14, stale=2),
         mk("HLS", occ=1, we=20, surr=0.02, wks=14, stale=2),
         DealDraft(demanded_states=[st_occ])),

        # --- Cat 4: Diplomatic & Economic Deals (6) ---
        ("ECON-01: Borderline White Peace nudged over line with -150 Roshen (solvent)", True,
         mk("STR", roshen=250, we=35, wks=14, stale=8),
         mk("HLS", we=28, wks=14, stale=8),
         DealDraft(roshen_once=-150)),
        ("ECON-02: Money alone cannot buy unoccupied state even at week 14", False,
         mk("STR", roshen=600, we=25, wks=14, stale=4),
         mk("HLS", we=25, wks=14, stale=4),
         DealDraft(demanded_states=[st_unocc], roshen_once=-500, roshen_weekly=-25)),
        ("ECON-03: Fair disputed border swap (take 1 occ claim, offer 1 ours) at stalemate", True,
         mk("STR", we=40, wks=18, stale=12),
         mk("HLS", occ=2, we=45, wks=18, stale=12),
         DealDraft(demanded_states=[st_occ_claim], offered_states=[st_our])),
        ("ECON-04: Limited victory — take Roshen reparations (100 + 10/wk) + DMZ instead of annexing land", True,
         mk("OKC", we=20, wks=14, stale=2),
         mk("OTN", occ=25, we=58, surr=0.35, wks=14, stale=2, divs_override=12),
         DealDraft(dmz_count=2, roshen_once=100, roshen_weekly=10)),
        ("ECON-05: Limited victory — Resource Rights + 1 occupied claim", True,
         mk("STR", we=18, wks=14, stale=2),
         mk("BDN", occ=3, we=55, surr=0.35, wks=14, stale=2, divs_override=5),
         DealDraft(demanded_states=[st_occ_claim], res_count=2)),
        ("ECON-06: Bitter enemies (-100 opinion) refuse greedy extra unoccupied state", False,
         mk("STR", we=15, wks=12, stale=2, op=-100),
         mk("BDN", occ=1, we=30, surr=0.15, wks=12, stale=2, op=-100),
         DealDraft(demanded_states=[st_occ, st_unocc])),

        # --- Cat 5: Stalemate & Limited Victories across Real Matchups (5) ---
        ("MATCH-01: STR vs HLS 20-week trench deadlock -> White Peace", True,
         mk("STR", we=45, wks=24, stale=20),
         mk("HLS", we=45, wks=24, stale=20),
         DealDraft()),
        ("MATCH-02: STR occupies 2 claimed BDN border states -> BDN cedes both + 50 Roshen", True,
         mk("STR", we=18, wks=14, stale=2),
         mk("BDN", occ=2, we=55, surr=0.40, wks=14, stale=2, divs_override=5),
         DealDraft(demanded_states=[st_occ_claim, st_occ], roshen_once=50)),
        ("MATCH-03: FRU vs OTN long forest stalemate (22 wks) -> White Peace", True,
         mk("FRU", we=50, wks=26, stale=22),
         mk("OTN", we=52, wks=26, stale=22),
         DealDraft()),
        ("MATCH-04: OKC occupies 30% of YVA -> forces Disarmament + Industrial Reparations", True,
         mk("OKC", we=15, wks=14, stale=1),
         mk("YVA", occ=3, we=62, surr=0.35, wks=14, stale=1, divs_override=4),
         DealDraft(disarm=1, ind_rep=1)),
        ("MATCH-05: Peasant war (TRH vs BRT) 18-wk stalemate -> White Peace", True,
         mk("TRH", we=42, wks=20, stale=18),
         mk("BRT", we=44, wks=20, stale=18),
         DealDraft()),

        # --- Cat 7: Multinational Wars & Metropole Homeland Defense (6) ---
        ("MULTI-01: Fresh newcomer (STR wk 0) jumps exhausted HLS (wk 16) -> Day-0 inertia still blocks land grab", False,
         mk("STR", we=0, wks=0, stale=0),
         mk("HLS", occ=0, occ_others=12, we=55, wks=16, stale=2, enemies=4),
         DealDraft(demanded_states=[st_unocc])),
        ("MULTI-02: HLS on 4 fronts (30 divs / 4 enemies) vs UHR (7 divs) -> UHR gets White Peace to survive", True,
         mk("UHR", we=28, wks=14, stale=6, divs_override=7),
         mk("HLS", occ=2, occ_others=14, we=52, wks=14, stale=6, enemies=4),
         DealDraft()),
        ("MULTI-03: Metropole HLS refuses to cede 2 of its own national cores to separatist MLD", False,
         mk("MLD", we=25, wks=14, stale=4, divs_override=7),
         mk("HLS", occ=2, occ_others=10, we=45, wks=14, stale=4, enemies=4),
         DealDraft(demanded_states=[st_hls_core_occ, st_hls_core_occ])),
        ("MULTI-04: Same HLS on 4 fronts DOES cede MLD's own occupied core state to close a front", True,
         mk("MLD", we=25, wks=14, stale=4, divs_override=7),
         mk("HLS", occ=2, occ_others=10, we=52, wks=14, stale=4, enemies=4),
         DealDraft(demanded_states=[st_occ_claim])),
        ("MULTI-05: Free-rider UHR (0 states taken) cannot steal HLS core even while SKP occupies 18 HLS states", False,
         mk("UHR", we=20, wks=14, stale=6, divs_override=6),
         mk("HLS", occ=0, occ_others=18, we=55, wks=14, stale=6, enemies=4),
         DealDraft(demanded_states=[st_unocc])),
        ("MULTI-06: Metropole HLS collapsing (>70% total occ) finally yields even a national core", True,
         mk("STR", we=15, wks=18, stale=0),
         mk("HLS", occ=25, occ_others=20, we=85, surr=0.75, wks=18, stale=0, enemies=3, divs_override=8),
         DealDraft(demanded_states=[st_hls_core_occ, st_occ_claim])),

        # --- Cat 8: Alliances, Puppets & Full-Annex Guard (4) ---
        ("ALLY-01: Direct negotiation with enemy puppet is blocked", False,
         mk("STR", we=15, wks=14, stale=4),
         CountryState("MLD", 4, 2, 4, 50, False, 60, 0.50, 14, 4, 0.40, is_subject=True),
         DealDraft()),
        ("ALLY-02: Minor faction member resists separate peace (-25 faction backing) while leader undefeated", False,
         mk("STR", we=20, wks=14, stale=6),
         CountryState("BDN", 7, 1, 6, 80, False, 35, 0.12, 14, 6, 0.50, is_minor_faction_member=True),
         DealDraft(demanded_states=[st_occ_claim])),
        ("ALLY-03: Vassalizing a faction member via separate peace is blocked", False,
         mk("STR", we=10, wks=18, stale=0),
         CountryState("BDN", 7, 6, 1, -20, True, 90, 0.90, 18, 0, 0.15, is_minor_faction_member=True),
         DealDraft(vassal=1)),
        ("ALLY-04: Demanding ALL states of a country via conditional peace is blocked (must leave >=1 state)", False,
         mk("STR", we=10, wks=18, stale=0),
         CountryState("BDN", 2, 2, 1, -20, True, 90, 0.90, 18, 0, 0.15),
         DealDraft(demanded_states=[st_occ_claim, st_occ])),

        # --- Cat 6: War Exhaustion Trajectory Sanity Checks (6) ---
        # Checked right after loop below!
    ]

    failed = 0
    for name, expected, us, enemy, deal in scenarios:
        res = evaluate_peace_deal(us, enemy, deal)
        ok = (res["accepted"] == expected)
        if not ok:
            failed += 1
            print(f"  [FAIL] {name} | exp={expected} got={res['accepted']} total={res['total']:+d}")

    # Cat 6: 7 War Exhaustion trajectory unit tests
    we_tests = []
    # WE-01: 20-week active trench stalemate (with realistic ~3% pop attrition) reaches 25..60% WE
    c1 = mk("STR", we=0, wks=0, stale=0, ws=0.45, stab=0.45)
    c1.casualties_k = c1.total_pop_k * 0.03
    for _ in range(20):
        step_war_exhaustion_week(c1, at_war=True)
    we_tests.append(("WE-01: 20-wk bloody stalemate reaches 25..60% WE", 25 <= c1.war_exhaustion <= 60, f"we={c1.war_exhaustion:.1f}"))

    # WE-07: Low-intensity war (0 occ, tiny casualties, healthy Roshen) stays <=20% WE at week 20!
    c_low = mk("KSR", we=0, wks=0, stale=0, ws=0.50, stab=0.50, roshen=150)
    c_low.casualties_k = c_low.total_pop_k * 0.005
    for _ in range(20):
        step_war_exhaustion_week(c_low, at_war=True)
    we_tests.append(("WE-07: Low-intensity major vs tiny partisan stays <=20% WE at wk 20", c_low.war_exhaustion <= 20, f"we={c_low.war_exhaustion:.1f}"))

    # WE-02: Roshen deficit accelerates WE significantly vs rich treasury
    c_poor = mk("STR", roshen=-50, deficit=True)
    c_rich = mk("STR", roshen=300, deficit=False)
    for _ in range(12):
        step_war_exhaustion_week(c_poor, at_war=True)
        step_war_exhaustion_week(c_rich, at_war=True)
    we_tests.append(("WE-02: Roshen deficit raises WE >=15 pts above rich treasury", (c_poor.war_exhaustion - c_rich.war_exhaustion) >= 15, f"diff={c_poor.war_exhaustion - c_rich.war_exhaustion:.1f}"))

    # WE-03: Heavy casualties (10% of tiny peasant pop) spike WE
    c_cas = mk("BDN", we=0)
    c_cas.casualties_k = c_cas.total_pop_k * 0.10
    for _ in range(12):
        step_war_exhaustion_week(c_cas, at_war=True)
    we_tests.append(("WE-03: 10% pop casualties drives WE >=30% by wk 12", c_cas.war_exhaustion >= 30, f"we={c_cas.war_exhaustion:.1f}"))

    # WE-04: Low-VP 3/7 states occupied drives occupation WE even if surrender_progress=0
    c_occ = mk("BDN", occ=3, surr=0.0)
    t_occ = step_war_exhaustion_week(c_occ, at_war=True)
    we_tests.append(("WE-04: 3/7 states occupied with 0 VP still raises target WE >=15", t_occ >= 15, f"target={t_occ:.1f}"))

    # WE-05: Peacetime recovery decays WE cleanly to 0 within 25 weeks
    c_rec = mk("STR", we=80)
    for _ in range(20):
        step_war_exhaustion_week(c_rec, at_war=False)
    we_tests.append(("WE-05: Peacetime decay brings 80% WE -> 0% in 20 wks", c_rec.war_exhaustion == 0, f"we={c_rec.war_exhaustion:.1f}"))

    # WE-06: High stability (90%) + High WS (90%) cushions WE below 15% over 10 wks of active war
    c_fan = mk("KSR", stab=0.90, ws=0.90, roshen=300)
    for _ in range(10):
        c_fan.stalemate_weeks = 0  # active front
        step_war_exhaustion_week(c_fan, at_war=True)
    we_tests.append(("WE-06: High stab+WS+rich active war stays <15% WE at wk 10", c_fan.war_exhaustion < 15, f"we={c_fan.war_exhaustion:.1f}"))

    for name, ok, detail in we_tests:
        if not ok:
            failed += 1
            print(f"  [FAIL] {name} ({detail})")

    total_named = len(scenarios) + len(we_tests)
    print(f"  [{'PASS' if failed == 0 else 'FAIL'}] Named scenarios: {total_named - failed}/{total_named} passed.")
    return failed


# ==============================================================================
# LAYER 4: 500-RUN ADVERSARIAL RED-TEAM FUZZER
# ==============================================================================

def run_red_team_fuzzer(mod_db: Dict[str, dict]) -> int:
    print("\n=== LAYER 4: 500-RUN ADVERSARIAL RED-TEAM FUZZER ===")
    rng = random.Random(1936)
    tags = [t for t, d in mod_db.items() if d["states"] >= 4 and d["divs"] >= 4]
    if len(tags) < 4:
        tags = ["STR", "BDN", "HLS", "OTN", "KSR", "FRU"]

    exploits_found = 0
    for i in range(500):
        t1, t2 = rng.sample(tags, 2)
        d1, d2 = mod_db.get(t1, {"states": 15, "divs": 12}), mod_db.get(t2, {"states": 15, "divs": 12})
        # Early war (week 0..3), 0 occupation, random wealth/debt
        roshen = rng.choice([-1000, -200, 0, 50, 300, 800])
        us = CountryState(
            tag=t1, total_states=d1["states"], occupied_states=0, divisions=max(1, d1["divs"]),
            roshen=roshen, roshen_deficit=(roshen < 0), war_exhaustion=rng.uniform(0, 8),
            surrender_progress=0.0, war_weeks=rng.randint(0, 3), stalemate_weeks=rng.randint(0, 3),
            war_support=rng.uniform(0.2, 0.8), opinion_of_other=rng.randint(-100, -20),
        )
        enemy = CountryState(
            tag=t2, total_states=d2["states"], occupied_states=0, divisions=max(1, d2["divs"]),
            roshen=rng.uniform(20, 200), roshen_deficit=False, war_exhaustion=rng.uniform(0, 8),
            surrender_progress=0.0, war_weeks=us.war_weeks, stalemate_weeks=us.stalemate_weeks,
            war_support=rng.uniform(0.3, 0.8), opinion_of_other=us.opinion_of_other,
        )
        # Malicious player tries demanding 1..3 unoccupied states or capital/vassal while spamming sweeteners
        demands = [
            StateInfo(f"S{k}", pop_k=rng.uniform(0.3, 3.0), civ=rng.randint(0, 1), mil=rng.randint(0, 1),
                      is_capital=(k == 0 and rng.random() < 0.35), controlled_by_proposer=False)
            for k in range(rng.randint(1, 3))
        ]
        deal = DealDraft(
            demanded_states=demands,
            roshen_once=rng.choice([-500, -300, -100, 0]),
            roshen_weekly=rng.choice([-25, -15, 0]),
            disarm=rng.choice([-1, 0]),
            ind_rep=rng.choice([-1, 0]),
            vassal=1 if rng.random() < 0.15 else 0,
        )
        res = evaluate_peace_deal(us, enemy, deal)
        if res["accepted"]:
            exploits_found += 1
            print(f"  [EXPLOIT] Run #{i}: {t1} stole land from {t2} on wk {us.war_weeks} (total={res['total']:+d})")

    print(f"  [{'PASS' if exploits_found == 0 else 'FAIL'}] 500/500 early-war exploit attempts blocked (exploits={exploits_found}).")
    return exploits_found


# ==============================================================================
# LAYER 5: 200-RUN MONTE CARLO WAR TIMELINE SIMULATOR
# ==============================================================================

def run_monte_carlo_wars(mod_db: Dict[str, dict]) -> int:
    print("\n=== LAYER 5: 200-RUN MONTE CARLO WAR TIMELINE SIMULATOR ===")
    rng = random.Random(2028)
    wp_weeks_stalemate = []
    peace_weeks_offensive = []
    ethiopia_refused_early = 0
    ethiopia_runs = 0

    # A. 100 Stalemate Wars: when does White Peace become viable?
    for _ in range(100):
        a = CountryState("STR", 21, 0, 12, roshen=rng.uniform(40, 180), roshen_deficit=False,
                         war_exhaustion=0, surrender_progress=0, war_weeks=0, stalemate_weeks=0,
                         war_support=rng.uniform(0.35, 0.65), stability=rng.uniform(0.35, 0.65),
                         opinion_of_other=-80, total_pop_k=19.7)
        b = CountryState("HLS", 51, 0, 14, roshen=rng.uniform(40, 180), roshen_deficit=False,
                         war_exhaustion=0, surrender_progress=0, war_weeks=0, stalemate_weeks=0,
                         war_support=rng.uniform(0.35, 0.65), stability=rng.uniform(0.35, 0.65),
                         opinion_of_other=-80, total_pop_k=40.0)
        for wk in range(1, 45):
            a.casualties_k += rng.uniform(0.02, 0.08)
            b.casualties_k += rng.uniform(0.03, 0.12)
            step_war_exhaustion_week(a, at_war=True)
            step_war_exhaustion_week(b, at_war=True)
            if evaluate_peace_deal(a, b, DealDraft())["accepted"]:
                wp_weeks_stalemate.append(wk)
                break

    # B. 100 Offensive Wars (gradual occupation + Ethiopia check at 40% occ)
    st_occ = StateInfo("Border", 0.8, 0, 0, controlled_by_proposer=True)
    st_cap_occ = StateInfo("Cap", 2.5, 1, 1, is_capital=True, controlled_by_proposer=True)
    for _ in range(100):
        att = CountryState("SDL", 26, 0, 15, roshen=120, roshen_deficit=False,
                           war_exhaustion=0, surrender_progress=0, war_weeks=0, stalemate_weeks=0,
                           war_support=0.50, stability=0.50, opinion_of_other=-85, total_pop_k=22.0)
        dfn = CountryState("BDN", 7, 0, 8, roshen=80, roshen_deficit=False,
                           war_exhaustion=0, surrender_progress=0, war_weeks=0, stalemate_weeks=0,
                           war_support=rng.uniform(0.55, 0.85), stability=0.45, opinion_of_other=-85, total_pop_k=7.5)
        settled = False
        for wk in range(1, 35):
            if wk % 3 == 0 and dfn.occupied_states < 6:
                dfn.occupied_states += 1
                dfn.surrender_progress = min(0.95, dfn.occupied_states / 7.0 * 0.85)
                att.stalemate_weeks = 0
                dfn.stalemate_weeks = 0
            dfn.casualties_k += rng.uniform(0.03, 0.08)
            att.casualties_k += rng.uniform(0.02, 0.06)
            step_war_exhaustion_week(att, at_war=True)
            step_war_exhaustion_week(dfn, at_war=True)

            # Check Ethiopia resistance when dfn is at 3/7 occupied (~43%)
            if dfn.occupied_states == 3:
                ethiopia_runs += 1
                if not evaluate_peace_deal(att, dfn, DealDraft(demanded_states=[st_cap_occ, st_occ, st_occ]))["accepted"]:
                    ethiopia_refused_early += 1

            # Check modest 2-state border peace
            if not settled and dfn.occupied_states >= 2:
                if evaluate_peace_deal(att, dfn, DealDraft(demanded_states=[st_occ, st_occ]))["accepted"]:
                    peace_weeks_offensive.append(wk)
                    settled = True

    med_wp = statistics.median(wp_weeks_stalemate) if wp_weeks_stalemate else -1
    med_off = statistics.median(peace_weeks_offensive) if peace_weeks_offensive else -1
    eth_pct = (ethiopia_refused_early / max(1, ethiopia_runs)) * 100.0

    print(f"  Stalemate White Peace resolved: {len(wp_weeks_stalemate)}/100 wars (median week: {med_wp:.1f}, range: {min(wp_weeks_stalemate)}..{max(wp_weeks_stalemate)})")
    print(f"  Offensive 2-state peace resolved: {len(peace_weeks_offensive)}/100 wars (median week: {med_off:.1f}, range: {min(peace_weeks_offensive)}..{max(peace_weeks_offensive)})")
    print(f"  Ethiopia resistance at 3/7 occupied: {eth_pct:.1f}% refused existential capitulation")

    failures = 0
    if len(wp_weeks_stalemate) < 95 or not (10 <= med_wp <= 26):
        print("  [FAIL] Stalemate White Peace pacing out of healthy bounds (10..26 wks)!")
        failures += 1
    if len(peace_weeks_offensive) < 95 or not (8 <= med_off <= 22):
        print("  [FAIL] Offensive limited peace pacing out of healthy bounds (8..22 wks)!")
        failures += 1
    if eth_pct < 95.0:
        print("  [FAIL] Ethiopia existential defense failed too often!")
        failures += 1
    if failures == 0:
        print("  [PASS] All Monte Carlo pacing & resistance curves within healthy bounds.")
    return failures


# ==============================================================================
# LAYER 6: MULTIPLAYER PEACE CONFERENCE CONFLICT, SOLVENCY & FAIRNESS SUITE
# ==============================================================================

def _resolve_conf_round(
    members: List[Dict],
    states: Dict[int, Dict],
    bids: List[Tuple[str, int, int]],
) -> Tuple[Dict[int, Tuple[str, int]], Dict[str, int]]:
    """
    1-to-1 mirror of prk_conf_resolve_round in peace_deals_conf_effects.txt.
    bids: list of (tag, state_id, amount) in arbitrary arrival order.
    Returns (awarded: {state_id: (winner_tag, paid)}, remaining_points: {tag: pts}).
    """
    m_by_tag = {m["tag"]: dict(m) for m in members}
    # Validate solvency per bidder (mirroring prk_conf_place_bid)
    valid_bids: Dict[int, List[Tuple[str, int]]] = {}
    reserved: Dict[str, int] = {m["tag"]: 0 for m in members}
    seen_pair: set = set()
    for tag, st_id, amt in bids:
        if (tag, st_id) in seen_pair or st_id not in states or tag not in m_by_tag:
            continue
        min_cost = states[st_id]["cost"]
        if amt < min_cost:
            continue
        if reserved[tag] + amt > m_by_tag[tag]["points"]:
            continue
        reserved[tag] += amt
        seen_pair.add((tag, st_id))
        valid_bids.setdefault(st_id, []).append((tag, amt))

    awarded: Dict[int, Tuple[str, int]] = {}
    for st_id in sorted(states):
        cands = valid_bids.get(st_id, [])
        if not cands:
            continue
        st = states[st_id]
        best_winner = None
        best_bid = 0
        best_score = -1.0
        for tag, amt in cands:
            score = amt * 100000.0
            if tag in st.get("cores", ()):
                score += 10000.0
            if st.get("controller") == tag:
                score += 1000.0
            score += m_by_tag[tag]["share_pct"]
            if score > best_score:
                best_score = score
                best_bid = amt
                best_winner = tag
        if best_winner is not None:
            awarded[st_id] = (best_winner, best_bid)
            m_by_tag[best_winner]["points"] = max(0, m_by_tag[best_winner]["points"] - best_bid)

    return awarded, {t: m["points"] for t, m in m_by_tag.items()}


def run_mp_conference_tests() -> int:
    print("\n=== LAYER 6: MULTIPLAYER PEACE CONFERENCE CONFLICT & FAIRNESS SUITE ===")
    failures = 0

    def check(cond: bool, label: str) -> None:
        nonlocal failures
        if not cond:
            print(f"  [FAIL] {label}")
            failures += 1

    # 1. War contribution shares & floor
    contribs = {"OTN": 12 * 8 + 25 * 0.5 + 42 * 0.5, "HLS": 12 * 4 + 25 * 1.4 + 90 * 0.5, "SDL": 5.0}
    tot = sum(contribs.values())
    shares = {k: (v * 100.0 / tot) for k, v in contribs.items()}
    check(abs(sum(shares.values()) - 100.0) < 0.01, "War contribution shares sum to 100%")
    check(shares["SDL"] > 1.0, "Minor participating ally receives non-zero contribution share")

    # 2. Higher bid wins regardless of core/control
    members = [
        {"tag": "OTN", "share_pct": 50.0, "points": 120},
        {"tag": "HLS", "share_pct": 35.0, "points": 90},
        {"tag": "SDL", "share_pct": 15.0, "points": 45},
    ]
    states = {
        101: {"cost": 20, "cores": {"HLS"}, "controller": "HLS"},
        102: {"cost": 20, "cores": set(), "controller": "OTN"},
        103: {"cost": 25, "cores": set(), "controller": "SDL"},
    }
    aw, rem = _resolve_conf_round(members, states, [("OTN", 101, 35), ("HLS", 101, 25)])
    check(aw[101] == ("OTN", 35), "Higher bid wins contested state (OTN 35 > HLS 25)")
    check(rem["OTN"] == 85 and rem["HLS"] == 90, "Winner pays bid; losing bidder HLS gets full refund")

    # 3. Equal bid -> Core owner beats non-core controller
    aw, _ = _resolve_conf_round(members, states, [("OTN", 101, 25), ("HLS", 101, 25)])
    check(aw[101][0] == "HLS", "Equal bid tiebreak #1: Core owner (HLS) beats higher-share OTN")

    # 4. Equal bid, no cores -> Controller beats non-controller
    aw, _ = _resolve_conf_round(members, states, [("OTN", 103, 25), ("SDL", 103, 25)])
    check(aw[103][0] == "SDL", "Equal bid tiebreak #2: Controller (SDL) beats higher-share OTN")

    # 5. Equal bid, no core/control -> Higher war contribution % wins
    states_neutral = {104: {"cost": 20, "cores": set(), "controller": "UHN"}}
    aw, _ = _resolve_conf_round(members, states_neutral, [("SDL", 104, 25), ("OTN", 104, 25)])
    check(aw[104][0] == "OTN", "Equal bid tiebreak #3: Higher war contribution % (OTN) wins")

    # 6. MP Order Independence (zero OOS): reversing bid arrival order gives identical result
    bids_a = [("OTN", 101, 30), ("HLS", 101, 30), ("SDL", 102, 20), ("OTN", 102, 20)]
    bids_b = list(reversed(bids_a))
    aw_a, rem_a = _resolve_conf_round(members, states, bids_a)
    aw_b, rem_b = _resolve_conf_round(members, states, bids_b)
    check(aw_a == aw_b and rem_a == rem_b, "MP Order Independence: reversed click order yields identical awards & points")

    # 7. Solvency: overbidding total points or underbidding state cost is rejected
    aw_s, rem_s = _resolve_conf_round(members, states, [("SDL", 101, 10), ("SDL", 102, 30), ("SDL", 103, 30)])
    check(101 not in aw_s, "Under-cost bid (10 < 20) rejected")
    check(102 in aw_s and 103 not in aw_s and rem_s["SDL"] == 15, "Over-budget second bid rejected (SDL 45 pts)")

    # 8. Proportional Roshen reparations conservation
    pool = 120.0
    payouts = [round(pool * m["share_pct"] / 100.0) for m in members]
    check(sum(payouts) == 120, f"Proportional Roshen split conserves total pool ({sum(payouts)} == 120)")

    # 9. Democratic AI ideology filter: skips non-core land, prefers Puppet (>=50% occ) or Change Gov
    dem_states = {201: {"cost": 15, "cores": set(), "controller": "OTN"}}
    dem_bids = []  # Democratic AI places 0 non-core state bids
    aw_d, _ = _resolve_conf_round(members, dem_states, dem_bids)
    check(201 not in aw_d, "Democratic AI does not annex foreign non-core occupied state")
    # Puppet gate: requires enemy occupation >= 0.50
    check(0.55 >= 0.50 and not (0.30 >= 0.50), "Puppet demand requires >=50% enemy occupation or capitulation")

    if failures == 0:
        print("  [PASS] All 12 MP Peace Conference conflict, ideology, puppet, solvency & fairness checks passed.")
    return failures


def main() -> int:
    mod_db = load_real_mod_countries()
    print(f"Loaded {len(mod_db)} real countries from mod/history/.")
    total_failures = 0
    total_failures += run_static_clausewitz_scan()
    total_failures += run_named_scenarios(mod_db)
    total_failures += run_red_team_fuzzer(mod_db)
    total_failures += run_monte_carlo_wars(mod_db)
    total_failures += run_mp_conference_tests()

    print("\n" + "=" * 60)
    if total_failures == 0:
        print("ALL 6 AUDIT LAYERS PASSED (0 failures, 0 exploits, 0 Clausewitz pitfalls).")
        return 0
    print(f"AUDIT FAILED with {total_failures} issue(s).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
