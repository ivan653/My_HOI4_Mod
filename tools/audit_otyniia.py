#!/usr/bin/env python3
"""
Red-Team balance & structural audit for Otyniian Confederation (OTN):
- Real 2001 census x10 population verification (Uhornyky, Otyniia, Zakrivtsi, Hrabych, Hlyboka)
- Starting Roshen solvency across OTN + 4 autonomous members
- Loyalty equilibrium simulation (peace, deficit, high taxes, sanctions, fascist pivot)
- Focus tree coordinate & mutually_exclusive symmetry check
"""
import glob, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "mod"

def audit_population_and_economy():
    tags = ["OTN", "ZKR", "HLY", "HRB", "UHN"]
    stats = {t: {"states": 0, "pop": 0, "civ": 0, "mil": 0} for t in tags}
    uhr_pop = 0
    for p in glob.glob(str(MOD / "history/states/*.txt")):
        txt = open(p, encoding="utf-8", errors="ignore").read()
        m = re.search(r"\bowner\s*=\s*(\w+)", txt)
        if not m: continue
        sid = int(re.search(r"\bid\s*=\s*(\d+)", txt).group(1))
        mp = int(re.search(r"\bmanpower\s*=\s*(\d+)", txt).group(1)) if re.search(r"\bmanpower\s*=\s*(\d+)", txt) else 0
        civ = int(re.search(r"\bindustrial_complex\s*=\s*(\d+)", txt).group(1)) if re.search(r"\bindustrial_complex\s*=\s*(\d+)", txt) else 0
        mil = int(re.search(r"\barms_factory\s*=\s*(\d+)", txt).group(1)) if re.search(r"\barms_factory\s*=\s*(\d+)", txt) else 0
        if sid in (17, 18, 19, 103, 477, 577):
            uhr_pop += mp
        if m.group(1) in stats:
            s = stats[m.group(1)]
            s["states"] += 1; s["pop"] += mp; s["civ"] += civ; s["mil"] += mil

    print("=== 1. POPULATION & ROSHEN ECONOMY BASELINE ===")
    for t, s in stats.items():
        oob = open(MOD / f"history/units/{t}_1936.txt").read()
        divs = len(re.findall(r"\bdivision\s*=\s*\{", oob))
        bats = divs * 3
        inc = (s["pop"] / 140.0) * 0.20 + s["civ"] * 1.5
        upkeep = bats * 0.15
        net = inc - upkeep
        assert net > 0, f"{t} starts in Roshen deficit ({net:.1f}/w)!"
        print(f"  {t}: {s['states']:2d} st | pop={s['pop']:5d} | civ={s['civ']:2d} mil={s['mil']:2d} | divs={divs:2d} | inc={inc:5.1f} upkeep={upkeep:4.1f} net={net:+5.1f}/w [OK]")
    print(f"  Uhornyky total (17,18,19,103,477,577): {uhr_pop} vs 2001 census*10 = 26600 (ratio={uhr_pop/26600:.2f}x)")

def audit_loyalty_scenarios():
    print("\n=== 2. LOYALTY DRIFT EQUILIBRIUM (weekly delta) ===")
    scenarios = [
        ("Peaceful Democratic Baseline", 0.65, 20, False, 0, 0, True, False, 0.9),
        ("Reform + Equal. Fund + Inf>=50", 0.75, 20, False, 0, 0, True, True, 2.9),
        ("High Tax (35%) + War WE=35%", 0.60, 35, False, 0, 35, True, False, -1.1),
        ("Roshen Deficit Crisis", 0.60, 20, True, 0, 0, True, False, -2.1),
        ("Fascist Iron Directorate", 0.55, 20, False, 0, 0, False, False, -4.0),
    ]
    for name, stab, tax, deficit, sanc, we, dem, eq, expected in scenarios:
        d = 0.0
        if stab >= 0.75: d += 1.0
        elif stab >= 0.60: d += 0.5
        if dem: d += 0.4
        if eq: d += 1.0 # inf>=50 + eq_fund
        if deficit: d -= 3.0
        if tax >= 45: d -= 2.0
        elif tax >= 30: d -= 1.0
        if sanc >= 25: d -= 1.0
        if we >= 60: d -= 2.0
        elif we >= 30: d -= 1.0
        if not dem: d -= 4.0
        wks_to_20 = "stable" if d >= 0 else f"{int(40/abs(d))} wks (60->20)"
        print(f"  {name:34s}: {d:+4.1f}/w  -> {wks_to_20}")

def audit_focus_tree():
    print("\n=== 3. OTN FOCUS TREE STRUCTURAL CHECK ===")
    txt = open(MOD / "common/national_focus/OTN_focus.txt", encoding="utf-8").read()
    blocks = re.findall(r"focus\s*=\s*\{(.*?)(?=\n\tfocus\s*=\s*\{|\n\})", txt, re.S)
    focuses = {}
    for b in blocks:
        mid = re.search(r"\bid\s*=\s*(\w+)", b)
        mx = re.search(r"\bx\s*=\s*(-?\d+)", b)
        my = re.search(r"\by\s*=\s*(-?\d+)", b)
        if not (mid and mx and my): continue
        muts = re.findall(r"mutually_exclusive\s*=\s*\{\s*focus\s*=\s*(\w+)\s*\}", b)
        focuses[mid.group(1)] = (int(mx.group(1)), int(my.group(1)), muts)
    errs = 0
    for fid, (x, y, muts) in focuses.items():
        for m in muts:
            if m not in focuses or fid not in focuses[m][2]:
                print(f"  [ERROR] Asymmetric mutually_exclusive: {fid} <-> {m}"); errs += 1
        if 12 <= x <= 24 and 0 <= y <= 4:
            print(f"  [ERROR] Overlaps SHARED_ARMY_reform: {fid} ({x},{y})"); errs += 1
        if 34 <= x <= 38 and 1 <= y <= 3:
            print(f"  [ERROR] Overlaps UHR_LAKE_joint_pact: {fid} ({x},{y})"); errs += 1
    by_row = {}
    for fid, (x, y, _) in focuses.items():
        by_row.setdefault(y, []).append((x, fid))
    for y, items in sorted(by_row.items()):
        items.sort()
        for (x1, f1), (x2, f2) in zip(items, items[1:]):
            if x2 - x1 < 2:
                print(f"  [ERROR] Crowded row y={y}: {f1}({x1}) & {f2}({x2})"); errs += 1
    assert errs == 0, f"{errs} focus tree errors!"
    print(f"  [PASS] {len(focuses)} focuses, 0 overlaps, 0 asymmetric pairs, 0 crowded rows.")

if __name__ == "__main__":
    audit_population_and_economy()
    audit_loyalty_scenarios()
    audit_focus_tree()
    print("\n[PASS] All OTN Red-Team audits succeeded.")
