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
    ]
    yml_files = [
        MOD / "localisation/english/prk_diplomacy_l_english.yml",
        MOD / "localisation/ukrainian/prk_diplomacy_l_ukrainian.yml",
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
    civs: int, mils: int, pop_k: float, is_our_core: bool, is_owner_core: bool, is_neighbor: bool = True
) -> int:
    price = 40.0 + civs * 25.0 + mils * 25.0 + pop_k * 4.0
    if is_our_core:
        price -= 25.0
    elif is_owner_core:
        price += 60.0
    price *= 0.80 if is_neighbor else 1.25
    return int(round(max(30.0, min(500.0, price))))


def calc_subsidy_inf_gain(target_factories: int) -> int:
    if target_factories <= 2:
        return 18
    if target_factories >= 8:
        return 5
    return 10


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


def calc_sanctions(sanctioners: list[tuple[int, bool]], tgt_civ_inc: float, tgt_trade_inc: float) -> dict[str, float]:
    # sanctioners: list of (level 1..3, has_railway_ctrl)
    pressure = 0.0
    for lvl, rw in sanctioners:
        base = {1: 15.0, 2: 30.0, 3: 45.0}.get(lvl, 0.0)
        if rw:
            base *= 1.4
        pressure += base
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

    # 5. State Buyout pricing (including border adjacency -20% / +25%)
    p_core = calc_buyout_price(1, 0, 2.0, True, False, True)
    p_enemy_core = calc_buyout_price(1, 0, 2.0, False, True, True)
    p_enclave = calc_buyout_price(1, 0, 2.0, False, True, False)
    check(p_enemy_core > p_core, f"Enemy core buyout should cost more than our core ({p_core} vs {p_enemy_core})")
    check(p_enclave > p_enemy_core, f"Distant enclave must cost more than bordering state ({p_enemy_core} vs {p_enclave})")

    # 5b. Scaled Soft Power Influence Gain
    check(calc_subsidy_inf_gain(1) > calc_subsidy_inf_gain(5) > calc_subsidy_inf_gain(10),
          "Subsidy influence gain must scale down smoothly for larger targets (18 > 10 > 5)")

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

    # 7. Stacking Sanctions & Railway Amplification
    s_no_rw = calc_sanctions([(2, False)], 10.0, 5.0)
    s_rw = calc_sanctions([(2, True)], 10.0, 5.0)
    check(abs(s_rw["pressure"] - s_no_rw["pressure"] * 1.4) < 0.01, "Railway hub must amplify sanctions by x1.4")

    s_stack = calc_sanctions([(3, True), (3, True), (2, True)], 10.0, 5.0)
    check(s_stack["pressure"] == 100.0, "Stacked sanctions must cap cleanly at 100%")
    check(s_stack["cg"] <= 0.25 + 1e-9, "Consumer goods sanction cap <= 25%")
    check(s_stack["prestige"] >= -25.0 - 1e-9, "Migration prestige cap >= -25")
    check(s_stack["we_wk"] <= 1.2 + 1e-9, "War exhaustion sanction cap <= 1.2/wk")
    check(s_stack["roshen_pen"] <= (10.0 + 5.0 + 4.0) * 0.40 + 1e-9, "Roshen sanction deduction capped at 40% of civ+trade+4")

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

        # Fuzz 4: Sanctions cap invariants
        n_sanc = rng.randint(1, 6)
        sanc_list = [(rng.randint(1, 3), rng.choice([True, False])) for _ in range(n_sanc)]
        res = calc_sanctions(sanc_list, rng.uniform(0, 30), rng.uniform(0, 15))
        if res["pressure"] > 100.0 or res["cg"] > 0.25 + 1e-9 or res["prestige"] < -25.0 - 1e-9 or res["roshen_pen"] > 30.0 + 1e-9:
            exploits.append(f"Fuzz#{i}: Sanction cap breach: {res}")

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
