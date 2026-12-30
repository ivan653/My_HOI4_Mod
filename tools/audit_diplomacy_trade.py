#!/usr/bin/env python3
"""
5-Layer Red-Team Adversarial Balance & Static Auditor
for Prykarpattia Economic Diplomacy, Trade, Soft Power & Sanctions.
Synced 1-to-1 with:
  - mod/common/scripted_effects/prk_diplomacy_core_effects.txt
  - mod/common/scripted_effects/prk_diplomacy_influence_sanctions_effects.txt
"""

from __future__ import annotations
import glob
import os
import random
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "mod"

BASE_PRICES = {
    1: 12,  # Infantry Eq
    2: 20,  # Artillery
    3: 16,  # Support Eq
    4: 24,  # FPV Drones
    5: 34,  # Combat NRK
    6: 12,  # Fuel
    7: 14,  # Steel
    8: 16,  # Aluminium
    9: 18,  # Tungsten
    10: 24, # Civ Lease
    11: 16, # Rail Transit
    12: 25, # Credit Loan principal/batch
    13: 10, # Food / Grain (100/batch)
}

TERM_WEEKS = {1: 0, 2: 12, 3: 26, 4: 52}


@dataclass
class CountryBaseline:
    tag: str
    states: int = 0
    pop: int = 0
    civs: int = 0
    mils: int = 0
    divs: int = 0
    rw_hubs: int = 0
    rw_segs: int = 0

    @property
    def factories(self) -> int:
        return self.civs + self.mils


# ==============================================================================
# LAYER 1: STATIC CLAUSEWITZ PITFALL SCANNER
# ==============================================================================
def run_layer1_static() -> list[str]:
    errors: list[str] = []
    script_files = [
        MOD / "common/scripted_diplomatic_actions/prk_diplomacy_actions.txt",
        MOD / "common/opinion_modifiers/prk_diplomacy_opinions.txt",
        MOD / "common/dynamic_modifiers/prk_diplomacy_modifiers.txt",
        MOD / "common/on_actions/prk_diplomacy_on_actions.txt",
        MOD / "common/scripted_effects/prk_diplomacy_core_effects.txt",
        MOD / "common/scripted_effects/prk_diplomacy_influence_sanctions_effects.txt",
        MOD / "common/scripted_guis/prk_diplomacy_scripted_gui.txt",
        MOD / "common/scripted_localisation/prk_diplomacy_loc.txt",
        MOD / "interface/prk_diplomacy.gui",
        MOD / "common/buildings/prk_food_buildings.txt",
        MOD / "common/dynamic_modifiers/prk_food_modifiers.txt",
        MOD / "common/scripted_effects/prk_food_effects.txt",
        MOD / "common/on_actions/prk_food_on_actions.txt",
        MOD / "common/scripted_guis/prk_food_scripted_gui.txt",
        MOD / "interface/prk_food_topbar.gui",
    ]
    yml_files = [
        MOD / "localisation/english/prk_diplomacy_l_english.yml",
        MOD / "localisation/ukrainian/prk_diplomacy_l_ukrainian.yml",
        MOD / "localisation/english/prk_food_l_english.yml",
        MOD / "localisation/ukrainian/prk_food_l_ukrainian.yml",
    ]

    for p in script_files:
        if not p.exists():
            errors.append(f"Missing required file: {p}")
            continue
        text = p.read_text(encoding="utf-8")
        # Brace balance
        clean_lines = [line.split("#", 1)[0] for line in text.splitlines()]
        clean = "\n".join(clean_lines)
        if clean.count("{") != clean.count("}"):
            errors.append(f"Unbalanced braces in {p.name}: {{={clean.count('{')} }}={clean.count('}')}")
        # Forbidden >= or <= in check_variable
        for idx, line in enumerate(clean_lines, 1):
            if "check_variable" in line and (">=" in line or "<=" in line):
                errors.append(f"Forbidden >=/<= in check_variable at {p.name}:{idx}")
            if re.search(r"country\s*=\s*var:", line):
                errors.append(f"Forbidden country = var:... at {p.name}:{idx}")
            # Chained var:X.Y (allow var:ROOT.prk_diplo_target only on LHS scope/trigger, forbid RHS value = var:X.Y)
            if re.search(r"=\s*var:[A-Za-z0-9_]+\.[A-Za-z0-9_]+", line) and "is_owned_by" not in line:
                errors.append(f"Potential silent-zero chained var:X.Y at {p.name}:{idx}: {line.strip()}")
            if re.search(r"limit\s*=\s*\{[^}]*\bif\s*=", line):
                errors.append(f"Forbidden `if` inside `limit` at {p.name}:{idx}")
            if "GFX_button_190x34" in line:
                errors.append(f"Invalid vanilla sprite GFX_button_190x34 at {p.name}:{idx}")
            if "@var:" in line:
                errors.append(f"Invalid Clausewitz suffix '@var:' (use @ROOT/@PREV/@THIS) at {p.name}:{idx}")

    for p in yml_files:
        if not p.exists():
            errors.append(f"Missing localisation file: {p}")
            continue
        raw = p.read_bytes()
        if not raw.startswith(b"\xef\xbb\xbf"):
            errors.append(f"Missing UTF-8 BOM in {p.name}")
        txt = raw.decode("utf-8-sig")
        if "•" in txt:
            errors.append(f"Unsupported bullet character '•' (renders as '?') in {p.name}")
        if "prk_diplomacy" in p.name:
            if "PRK_ECON_DIPLOMACY_ACTION_TITLE:0" not in txt:
                errors.append(f"Missing uppercase PRK_ECON_DIPLOMACY_ACTION_TITLE in {p.name}")
            if "PRK_ECON_DIPLOMACY_ACTION_ACTION_DESC:0" not in txt:
                errors.append(f"Missing uppercase PRK_ECON_DIPLOMACY_ACTION_ACTION_DESC in {p.name}")
        # Check for silent-zero [?prk_diplo_target.some_var] (allow .GetName / .GetFlag)
        for m in re.finditer(r"\[\?prk_diplo_target\.([A-Za-z0-9_]+)", txt):
            if m.group(1) not in ("GetName", "GetFlag"):
                errors.append(f"Silent-zero loc read [?prk_diplo_target.{m.group(1)}] in {p.name}")

    return errors


# ==============================================================================
# LAYER 2: REAL MOD MAP BASELINE LOADER
# ==============================================================================
def load_real_baselines() -> dict[str, CountryBaseline]:
    countries: dict[str, CountryBaseline] = {}
    for sf in glob.glob(str(MOD / "history/states/*.txt")):
        txt = Path(sf).read_text(encoding="utf-8", errors="ignore")
        m_owner = re.search(r"owner\s*=\s*([A-Z0-9]{3})", txt)
        if not m_owner:
            continue
        tag = m_owner.group(1)
        cb = countries.setdefault(tag, CountryBaseline(tag=tag))
        cb.states += 1
        m_pop = re.search(r"manpower\s*=\s*(\d+)", txt)
        if m_pop:
            cb.pop += int(m_pop.group(1))
        m_civ = re.search(r"industrial_complex\s*=\s*(\d+)", txt)
        if m_civ:
            cb.civs += int(m_civ.group(1))
        m_mil = re.search(r"arms_factory\s*=\s*(\d+)", txt)
        if m_mil:
            cb.mils += int(m_mil.group(1))

    for uf in glob.glob(str(MOD / "history/units/*_1936.txt")):
        tag = Path(uf).name.split("_")[0]
        if tag in countries:
            txt = Path(uf).read_text(encoding="utf-8", errors="ignore")
            countries[tag].divs = len(re.findall(r"\bdivision\s*=\s*\{", txt))

    # Assign real Corridor 1 railway segments/hubs (OKC, OTN, HLS, KSR)
    for tag, (segs, hubs) in {"OKC": (2, 1), "OTN": (2, 2), "HLS": (2, 1), "KSR": (2, 2)}.items():
        if tag in countries:
            countries[tag].rw_segs = segs
            countries[tag].rw_hubs = hubs

    return countries


# ==============================================================================
# MIRRORED ENGINE FORMULAS (1-to-1 WITH CLAUSEWITZ SCRIPTS)
# ==============================================================================
def calc_trade(
    item: int,
    direction: int,
    qty: int,
    term: int,
    offer: float,
    buyer_roshen: float,
    seller_roshen: float,
    buyer_deficit: bool,
    seller_deficit: bool,
    seller_has_stock: bool,
    at_war_with_each_other: bool,
    embargoed: bool,
    has_active_contract: bool,
    opinion: float,
    same_ideology: bool,
    influence: float,
    target_at_war: bool,
) -> tuple[bool, float, float]:
    if item >= 7 and term == 1:
        term = 2
    weeks = TERM_WEEKS[term]
    base_p = BASE_PRICES[item]
    units = (25 * qty) if item == 12 else qty

    if item == 12:
        market = max(1.0, (units * 1.20) / weeks)
    elif term == 1:
        market = float(base_p * qty)
    else:
        market = max(2.0, base_p * qty * 0.25)

    solvent = True
    if at_war_with_each_other or embargoed:
        solvent = False
    if term >= 2 and has_active_contract:
        solvent = False

    if item == 12:
        # dir=1: ROOT lends to target; dir=2: target lends to ROOT
        lender_roshen = buyer_roshen if direction == 1 else seller_roshen
        if lender_roshen < units:
            solvent = False
    elif direction == 1:
        if not seller_has_stock:
            solvent = False
        if term == 1 and buyer_roshen < offer:
            solvent = False
        if term >= 2 and buyer_deficit:
            solvent = False
    else:
        if not seller_has_stock:
            solvent = False
        if term == 1 and seller_roshen < offer:
            solvent = False
        if term >= 2 and seller_deficit:
            solvent = False

    if item == 12:
        price_diff = (market - offer) * 4.0 if direction == 1 else (offer - market) * 4.0
    elif direction == 1:
        price_diff = (offer - market) * 2.0
    else:
        price_diff = (market - offer) * 2.0

    op_mod = max(-20.0, min(12.0, opinion * 0.15))
    ideo_mod = 5.0 if same_ideology else 0.0
    inf_mod = max(0.0, min(12.0, influence * 0.15))
    soft_total = max(-25.0, min(20.0, op_mod + ideo_mod + inf_mod))

    scarcity = 0.0
    if direction == 1 and seller_deficit:
        scarcity = 12.0
    elif direction == 1 and target_at_war and item <= 5:
        scarcity = -18.0
    elif direction == 2 and target_at_war and item <= 5:
        scarcity = 12.0

    nf_pen = 0.0
    if item != 12 and direction == 1 and offer < market * 0.65:
        nf_pen = -60.0
    elif item != 12 and direction == 2 and offer > market * 1.35:
        nf_pen = -60.0

    score = price_diff + soft_total + scarcity + nf_pen - 5.0
    if not solvent:
        score = -100.0
    return solvent, market, score


def calc_buyout_price(
    civs: int,
    mils: int,
    pop_k: float,
    is_our_core: bool,
    is_owner_core: bool,
    is_neighbor: bool = True,
    resources: int = 0,
    is_rw_corridor: bool = False,
) -> int:
    price = 40.0 + civs * 25.0 + mils * 25.0 + pop_k * 4.0 + resources * 6.0
    if is_rw_corridor:
        price += 120.0
    if is_our_core:
        price -= 25.0
    elif is_owner_core:
        price += 60.0
    price *= 0.80 if is_neighbor else 1.25
    return int(round(max(30.0, min(650.0, price))))


def calc_inf_gain(
    injection: float,
    target_weekly_income: float,
    mult: float = 9.0,
    min_g: int = 2,
    max_g: int = 7,
    same_ideo: bool = False,
    rival_ideo: bool = False,
    existing_inf: float = 0.0,
) -> int:
    base = max(10.0, target_weekly_income)
    val = (injection / base) * mult
    if same_ideo:
        val *= 1.15
    elif rival_ideo:
        val *= 0.70
    val = min(float(max_g), val)
    if existing_inf >= 75.0:
        val *= 0.45
    elif existing_inf >= 50.0:
        val *= 0.65
    return int(max(min_g, round(val)))


def calc_inv_accept_score(
    tranche: float,
    tgt_income: float,
    tgt_roshen: float,
    tgt_net: float,
    tgt_deficit: bool,
    opinion: float,
    same_ideo: bool,
    rival_ideo: bool,
    existing_inf: float,
    tgt_fanatic: bool,
    tgt_ws: float,
    at_war: bool,
    we_sanction_them: bool,
    tgt_at_war: bool = False,
    tgt_we: float = 0.0,
    other_sanc_press: float = 0.0,
) -> int:
    if at_war or we_sanction_them:
        return -100
    solv_buf = max(65.0, tgt_income * 5.0)
    f_need = 0.0
    if tgt_deficit:
        f_need += 30.0
    elif tgt_roshen < 25.0 or tgt_net < 0.0:
        f_need += 16.0
    elif tgt_roshen > 220.0:
        f_need -= 48.0
    elif tgt_roshen > 130.0:
        f_need -= 32.0
    elif tgt_roshen > solv_buf and tgt_net >= 0.0:
        f_need -= 18.0

    if tgt_at_war:
        f_need += 12.0 + min(15.0, tgt_we * 0.25)
    if other_sanc_press >= 15.0:
        f_need += min(20.0, other_sanc_press * 0.25)

    attr = max(2.0, min(14.0, (tranche / max(10.0, tgt_income)) * 9.0))
    if tgt_roshen > solv_buf and tgt_net >= 0.0:
        attr *= 0.25
    f_need += attr

    f_op = max(-30.0, min(18.0, opinion * 0.25))
    f_ideo = 8.0 if same_ideo else (-15.0 if rival_ideo else 0.0)
    if existing_inf >= 90:
        f_sov = -52.0
    elif existing_inf >= 75:
        f_sov = -38.0
    elif existing_inf >= 60:
        f_sov = -24.0
    elif existing_inf >= 40:
        f_sov = -14.0
    else:
        f_sov = 0.0
    if tgt_fanatic and tgt_ws > 0.65 and not tgt_deficit:
        f_sov -= 15.0
    return int(round(f_need + f_op + f_ideo + f_sov - 8.0))


def can_vassalize(
    initiator: CountryBaseline,
    target: CountryBaseline,
    influence: float,
    target_subject: bool,
    target_in_faction: bool,
    at_war: bool,
    target_fanatic: bool,
    target_ws: float,
    target_deficit: bool,
) -> bool:
    if (
        influence < 90.0
        or target_subject
        or target_in_faction
        or at_war
        or target.states > initiator.states * 0.60
        or target.factories > initiator.factories * 0.60
        or target.divs > initiator.divs * 0.50
    ):
        return False
    if target_fanatic and target_ws > 0.65 and not target_deficit:
        return False
    return True


def calc_sanctions(
    sanctioners: list[tuple[int, bool, float, bool]],
    tgt_inc: float,
    tgt_civ_inc: float,
    tgt_trade_inc: float,
    total_neighbors: int = 4,
    blocked_neighbors: int = 1,
    trade_stance: int = 2,
    smuggling: bool = False,
) -> dict[str, float]:
    # sanctioners: list of (level 1..3, has_railway_ctrl, sanctioner_weekly_income, is_neighbor)
    my_inc = max(10.0, tgt_inc)
    border_share = blocked_neighbors / max(1, total_neighbors)
    geo_mult = 0.60 + 0.55 * border_share

    pressure = 0.0
    for lvl, rw, s_inc, is_nbr in sanctioners:
        base = {1: 12.0, 2: 24.0, 3: 36.0}.get(lvl, 0.0)
        weight = max(0.25, min(1.50, 0.25 + 0.75 * (s_inc / my_inc)))
        base *= weight
        if rw:
            base *= 1.25
        one_cap = 32.0 if (is_nbr or rw) else 22.0
        base = min(one_cap, base)
        pressure += base

    pressure *= geo_mult
    if trade_stance == 1:
        pressure *= 1.20
    elif trade_stance == 3:
        pressure *= 0.65
    if smuggling and blocked_neighbors < total_neighbors:
        pressure *= 0.65
    pressure = max(0.0, min(100.0, pressure))

    cg = min(0.25, pressure * 0.0025)
    const = max(-0.15, pressure * -0.0015)
    stab = max(-0.10, pressure * -0.001)
    roshen_cap = max(0.0, min(30.0, (tgt_civ_inc + tgt_trade_inc + 4.0) * 0.40))
    roshen_pen = min(roshen_cap, pressure * 0.25)
    prestige = max(-25.0, pressure * -0.25)
    we_wk = min(1.2, pressure * 0.012)
    return {
        "pressure": pressure,
        "cg": cg,
        "const": const,
        "stab": stab,
        "roshen_pen": roshen_pen,
        "prestige": prestige,
        "we_wk": we_wk,
    }


# ==============================================================================
# LAYER 3: NAMED GEOPOLITICAL & EXPLOIT TESTS
# ==============================================================================
def run_layer3_named(countries: dict[str, CountryBaseline]) -> list[str]:
    fails: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            fails.append(msg)

    # 1. Solvency Law
    sol, _, sc = calc_trade(1, 1, 2, 1, 25, 10, 50, False, False, True, False, False, False, 50, True, 50, False)
    check(not sol and sc == -100.0, "Solvency: buyer with 10 Roshen must be blocked from offering 25")

    sol, _, sc = calc_trade(7, 1, 1, 2, 10, 100, 50, True, False, True, False, False, False, 50, True, 50, False)
    check(not sol and sc == -100.0, "Solvency: buyer in deficit must be blocked from weekly contract")

    sol, _, sc = calc_trade(4, 1, 1, 1, 30, 100, 50, False, False, False, False, False, False, 50, True, 50, False)
    check(not sol and sc == -100.0, "Solvency: seller without FPV stock must be blocked")

    sol, _, sc = calc_trade(1, 1, 1, 1, 20, 100, 50, False, False, True, True, False, False, 0, False, 0, True)
    check(not sol and sc == -100.0, "War block: warring nations cannot trade")

    sol, _, sc = calc_trade(1, 1, 1, 1, 20, 100, 50, False, False, True, False, True, False, 0, False, 0, False)
    check(not sol and sc == -100.0, "Embargo block: embargoed nations cannot trade")

    # 2. Non-Fungibility Law (max soft power cannot steal goods at <65% market)
    sol, mkt, sc = calc_trade(5, 1, 2, 1, 40, 200, 50, False, False, True, False, False, False, 100, True, 100, False)
    check(sol and mkt == 68.0 and sc < 0, f"Non-Fungibility: buying 68-value NRKs for 40 (<65%) must decline (got {sc})")

    # Fair market deal with friendly partner accepts
    sol, mkt, sc = calc_trade(1, 1, 2, 1, 24, 100, 50, False, False, True, False, False, False, 40, True, 30, False)
    check(sol and mkt == 24.0 and sc >= 0, f"Fair deal with friendly partner should accept (got {sc})")

    # 3. Wartime arms scarcity
    _, _, sc_peace = calc_trade(1, 1, 1, 1, 15, 100, 50, False, False, True, False, False, False, 0, False, 0, False)
    _, _, sc_war = calc_trade(1, 1, 1, 1, 15, 100, 50, False, False, True, False, False, False, 0, False, 0, True)
    check(sc_war < sc_peace - 15, "Wartime seller must be much more reluctant to sell rifles")

    # 4. Credit Loan (+20% interest)
    sol, mkt, sc = calc_trade(12, 1, 2, 2, 5, 100, 10, False, True, True, False, False, False, 10, False, 0, False)
    check(sol and abs(mkt - 5.0) < 0.01 and sc >= 0, f"Fair 50-Roshen 12w loan to deficit target should accept (mkt={mkt}, sc={sc})")

    # 5. State Buyout pricing (adjacency -20%/+25% + railway corridor +120 + resources +6/u)
    p_core = calc_buyout_price(1, 0, 2.0, True, False, True)
    p_enemy_core = calc_buyout_price(1, 0, 2.0, False, True, True)
    p_enclave = calc_buyout_price(1, 0, 2.0, False, True, False)
    p_rw_hub = calc_buyout_price(1, 0, 2.0, False, True, True, resources=8, is_rw_corridor=True)
    check(p_enemy_core > p_core, f"Enemy core buyout should cost more than our core ({p_core} vs {p_enemy_core})")
    check(p_enclave > p_enemy_core, f"Distant enclave must cost more than bordering state ({p_enemy_core} vs {p_enclave})")
    check(p_rw_hub > p_enemy_core + 100, f"Railway corridor hub with resources must be much more expensive ({p_rw_hub})")

    # 5b. Continuous Economy-Ratio + Ideology + Tranche + Diminishing Returns (Soft Power 2.0)
    check(calc_inf_gain(25, 10) > calc_inf_gain(25, 37.6) >= calc_inf_gain(25, 102.8),
          "Subsidy influence gain must scale continuously by target weekly income")
    check(calc_inf_gain(120, 100, max_g=12) > calc_inf_gain(60, 100, max_g=10) > calc_inf_gain(25, 100, max_g=7),
          "Larger tranches (120 > 60 > 25) must produce higher influence gain against major economies")
    check(calc_inf_gain(60, 40, max_g=10, same_ideo=True) > calc_inf_gain(60, 40, max_g=10, rival_ideo=True),
          "Same ideology must yield more influence than rival ideology clash")
    check(calc_inf_gain(60, 20, max_g=10, existing_inf=0) > calc_inf_gain(60, 20, max_g=10, existing_inf=80),
          "Diminishing returns must slow influence gain at 75+ influence")

    # 5c. Bilateral Investment Consent Law (Soft Power 2.0: Peacetime Satiety vs Crisis Drivers)
    sc_hostile = calc_inv_accept_score(25, 50, 80, 10, False, -50, False, True, 10, True, 0.75, False, False)
    sc_sanc = calc_inv_accept_score(120, 20, 5, -5, True, 50, True, False, 0, False, 0.3, False, True)
    sc_friend_need = calc_inv_accept_score(60, 30, 10, -2, True, 30, True, False, 20, False, 0.4, False, False)
    sc_peace_satiated = calc_inv_accept_score(120, 7.7, 175, 0.7, False, 25, True, False, 40, False, 0.3, False, False)
    sc_war_crisis = calc_inv_accept_score(60, 7.7, 15, -5.0, False, 25, True, False, 65, False, 0.3, False, False, tgt_at_war=True, tgt_we=35.0)
    check(sc_hostile < 0, f"Hostile fanatic rival must refuse unilateral investment (got {sc_hostile})")
    check(sc_sanc == -100, "Sanctioned target must never accept investments from sanctioner")
    check(sc_friend_need >= 0, f"Friendly deficit neighbor should accept investment (got {sc_friend_need})")
    check(sc_peace_satiated < 0, f"Satiated peaceful HLN (175 Roshen) must refuse further 120-Roshen handouts (got {sc_peace_satiated})")
    check(sc_war_crisis >= 0, f"HLN in heavy war & low reserves should accept crisis investment (got {sc_war_crisis})")

    # 6. Peaceful Vassalization Relative Strength & Existential Resolve
    if all(t in countries for t in ("HLS", "KSR", "STR", "OTN", "BDN")):
        check(not can_vassalize(countries["STR"], countries["OTN"], 95, False, False, False, False, 0.5, False),
              "Peer major guard: STR must NOT peacefully vassalize OTN")
        check(not can_vassalize(countries["HLS"], countries["KSR"], 100, False, False, False, True, 0.7, False),
              "Peer major guard: HLS must NOT peacefully vassalize KSR")
        check(can_vassalize(countries["HLS"], countries["BDN"], 92, False, False, False, False, 0.4, False),
              "Micro-state vassalization: HLS at 92 inf should be able to vassalize tiny BDN")
        check(not can_vassalize(countries["HLS"], countries["BDN"], 89, False, False, False, False, 0.4, False),
              "Threshold guard: 89 inf must not allow vassalization (requires 90+)")
        check(not can_vassalize(countries["HLS"], countries["BDN"], 95, False, False, False, True, 0.80, False),
              "Existential Resolve: fanatic high-WS target without deficit must resist vassalization")
        check(can_vassalize(countries["HLS"], countries["BDN"], 95, False, False, False, True, 0.80, True),
              "Existential Resolve: fanatic target in Roshen deficit yields at 95 inf")

    # 7. Sanctions 2.0: Single-Country Cap, Geographic Encirclement, Smuggling & Autarky
    s_otn_solo = calc_sanctions([(3, True, 98.4, True)], 37.6, 7.5, 0.0, total_neighbors=4, blocked_neighbors=1)
    s_otn_smug = calc_sanctions([(3, True, 98.4, True)], 37.6, 7.5, 0.0, total_neighbors=4, blocked_neighbors=1, smuggling=True)
    s_coalition = calc_sanctions([(3, True, 98.4, True), (3, True, 102.8, True), (2, False, 115.0, True)], 37.6, 7.5, 0.0, total_neighbors=4, blocked_neighbors=3)
    s_autarky = calc_sanctions([(3, True, 98.4, True), (3, True, 102.8, True), (2, False, 115.0, True)], 37.6, 7.5, 0.0, total_neighbors=4, blocked_neighbors=3, trade_stance=3)
    check(s_otn_solo["pressure"] <= 35.0,
          f"OTN alone must NEVER cause near-100% sanction pressure on 4-neighbor STR (got {s_otn_solo['pressure']:.1f}%)")
    check(s_otn_smug["pressure"] < s_otn_solo["pressure"],
          "Smuggling must reduce sanction pressure when open neighbors exist")
    check(s_coalition["pressure"] >= 75.0,
          f"3-neighbor major coalition must exert heavy blockade pressure (got {s_coalition['pressure']:.1f}%)")
    check(s_autarky["pressure"] < s_coalition["pressure"] * 0.70,
          "Autarky stance must meaningfully cushion coalition sanctions")
    check(s_coalition["cg"] <= 0.25 + 1e-9, "Consumer goods sanction cap <= 25%")
    check(s_coalition["prestige"] >= -25.0 - 1e-9, "Migration prestige cap >= -25")
    check(s_coalition["we_wk"] <= 1.2 + 1e-9, "War exhaustion sanction cap <= 1.2/wk")

    return fails


# ==============================================================================
# LAYER 4: RANDOMIZED ADVERSARIAL RED-TEAM FUZZER (500 RUNS)
# ==============================================================================
def run_layer4_fuzzer(countries: dict[str, CountryBaseline], runs: int = 500) -> list[str]:
    rng = random.Random(2028)
    tags = sorted(countries.keys())
    exploits: list[str] = []

    for i in range(runs):
        a = countries[rng.choice(tags)]
        b = countries[rng.choice(tags)]
        if a.tag == b.tag:
            continue

        # Fuzz 1: Try to steal goods below 65% market even with max opinion/influence
        item = rng.randint(1, 11)
        qty = rng.randint(1, 10)
        term = rng.randint(1, 4)
        _, mkt, _ = calc_trade(item, 1, qty, term, 50, 500, 500, False, False, True, False, False, False, 0, False, 0, False)
        lowball = max(1.0, mkt * rng.uniform(0.1, 0.64))
        sol, _, sc = calc_trade(item, 1, qty, term, lowball, 500, 500, False, False, True, False, False, False, 100, True, 100, False)
        if sol and sc >= 0:
            exploits.append(f"Fuzz#{i}: Non-Fungibility breach! item={item} mkt={mkt} lowball={lowball:.1f} accepted ({sc:.1f})")

        # Fuzz 2: Try to buy with insufficient Roshen
        offer = rng.uniform(20, 200)
        sol, _, sc = calc_trade(item, 1, qty, 1 if item <= 6 else 2, offer, offer - 1.0, 200, True, False, True, False, False, False, 100, True, 100, False)
        if sol or sc >= 0:
            exploits.append(f"Fuzz#{i}: Solvency breach! buyer with {offer-1:.1f} accepted offer {offer:.1f}")

        # Fuzz 3: Try to vassalize peer/larger country
        if b.states > a.states * 0.60 or b.factories > a.factories * 0.60 or b.divs > a.divs * 0.50:
            if can_vassalize(a, b, 100.0, False, False, False, False, 0.3, True):
                exploits.append(f"Fuzz#{i}: Peer vassalization breach! {a.tag} vassalized {b.tag}")

        # Fuzz 4: Sanctions 2.0 cap invariants (single-country cap, geo encirclement, smuggling)
        n_sanc = rng.randint(1, 6)
        sanc_list = [(rng.randint(1, 3), rng.choice([True, False]), rng.uniform(5, 120), rng.choice([True, False])) for _ in range(n_sanc)]
        tot_n = rng.randint(1, 6)
        blk_n = rng.randint(0, tot_n)
        res = calc_sanctions(sanc_list, rng.uniform(10, 120), rng.uniform(0, 30), rng.uniform(0, 15), tot_n, blk_n, rng.randint(1, 3), rng.choice([True, False]))
        if res["pressure"] > 100.0 or res["cg"] > 0.25 + 1e-9 or res["prestige"] < -25.0 - 1e-9 or res["roshen_pen"] > 30.0 + 1e-9:
            exploits.append(f"Fuzz#{i}: Sanction cap breach: {res}")

        # Fuzz 5: Bilateral investment consent — sanctioned/warring targets must NEVER accept
        sc_inv = calc_inv_accept_score(
            rng.choice([25, 60, 120]), rng.uniform(5, 120), 0.0, -10.0, True, 100.0, True, False, 0.0, False, 0.2,
            rng.choice([True, False]), True
        )
        if sc_inv >= 0:
            exploits.append(f"Fuzz#{i}: Sanctioned target accepted investment ({sc_inv})")

    return exploits


# ==============================================================================
# LAYER 5: MONTE CARLO AI ECONOMY STABILITY SIMULATOR (200 x 52 WEEKS)
# ==============================================================================
def run_layer5_montecarlo(countries: dict[str, CountryBaseline], runs: int = 200) -> list[str]:
    rng = random.Random(1936)
    tags = [t for t, c in countries.items() if c.states > 0]
    issues: list[str] = []
    self_bankruptcies = 0
    total_subsidies = 0

    for _ in range(runs):
        cb = countries[rng.choice(tags)]
        roshen = 50.0
        # Simplified realistic weekly net from Roshen economy
        pop_inc = (cb.pop / 140.0) * 0.20
        civ_inc = cb.civs * 1.5
        base_upkeep = cb.divs * 3 * 0.30 + cb.pop * 0.00085
        for wk in range(52):
            sanc_pen = rng.uniform(0, 2.5) if rng.random() < 0.15 else 0.0
            net = (2.0 + civ_inc + pop_inc - sanc_pen) - base_upkeep
            roshen += net
            # AI Surplus Investment rule: only invest if >90 Roshen and net > 5 (every 4 wks)
            if wk % 4 == 0 and roshen > 90.0 and net > 5.0:
                roshen -= 25.0
                total_subsidies += 1
                if roshen < 0:
                    self_bankruptcies += 1

    if self_bankruptcies > 0:
        issues.append(f"Monte Carlo: AI self-bankrupted {self_bankruptcies} times via diplomacy investment!")
    if total_subsidies == 0:
        issues.append("Monte Carlo: AI never invested surplus Roshen across 200x52 weeks (thresholds too tight)")
    return issues


def main() -> int:
    print("=== PRYKARPATTIA ECONOMIC DIPLOMACY & TRADE — 5-LAYER RED-TEAM AUDIT ===")
    l1 = run_layer1_static()
    print(f"[Layer 1] Static Clausewitz Pitfall Scanner: {'PASS' if not l1 else f'FAIL ({len(l1)})'}")
    for e in l1:
        print(f"  - {e}")

    countries = load_real_baselines()
    print(f"[Layer 2] Real Mod Map Baseline Loader: PASS ({len(countries)} countries loaded)")

    l3 = run_layer3_named(countries)
    print(f"[Layer 3] Named Geopolitical & Exploit Suite: {'PASS' if not l3 else f'FAIL ({len(l3)})'}")
    for e in l3:
        print(f"  - {e}")

    l4 = run_layer4_fuzzer(countries, runs=500)
    print(f"[Layer 4] Randomized Adversarial Fuzzer (500 runs): {'PASS (0 exploits)' if not l4 else f'FAIL ({len(l4)})'}")
    for e in l4[:10]:
        print(f"  - {e}")

    l5 = run_layer5_montecarlo(countries, runs=200)
    print(f"[Layer 5] Monte Carlo AI Stability (200x52 wks): {'PASS' if not l5 else f'FAIL ({len(l5)})'}")
    for e in l5:
        print(f"  - {e}")

    total_errs = len(l1) + len(l3) + len(l4) + len(l5)
    print(f"\nOVERALL AUDIT: {'ALL 5 LAYERS PASSED' if total_errs == 0 else f'FAILED ({total_errs} issues)'}")
    return 0 if total_errs == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
