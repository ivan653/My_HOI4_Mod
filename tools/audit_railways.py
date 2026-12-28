#!/usr/bin/env python3
"""
5-Layer Red-Team Balance & Invariant Auditor for Prykarpattia Railway Corridors.
Mirrors mod/common/scripted_effects/prk_railway_config_effects.txt & prk_railway_core_effects.txt.
"""
import glob
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD = os.path.join(ROOT, "mod")

CORRIDOR_1_STATES = [33, 421, 2, 8, 426, 22, 65, 31]
CORRIDOR_1_HUBS = [1, 0, 1, 1, 0, 1, 1, 1]

RW_FILES = [
    "mod/common/scripted_effects/prk_railway_config_effects.txt",
    "mod/common/scripted_effects/prk_railway_core_effects.txt",
    "mod/common/dynamic_modifiers/prk_railway_modifiers.txt",
    "mod/common/on_actions/prk_railway_on_actions.txt",
    "mod/common/opinion_modifiers/prk_railway_opinions.txt",
    "mod/common/decisions/categories/prk_railway_categories.txt",
    "mod/common/decisions/prk_railway_decisions.txt",
    "mod/common/scripted_diplomatic_actions/prk_railway_actions.txt",
    "mod/common/scripted_guis/prk_railway_scripted_gui.txt",
    "mod/common/scripted_localisation/prk_railway_loc.txt",
    "mod/interface/prk_railway_gui.gfx",
    "mod/interface/prk_railway_gui.gui",
]

LOC_FILES = [
    "mod/localisation/english/prk_railway_l_english.yml",
    "mod/localisation/ukrainian/prk_railway_l_ukrainian.yml",
]


def calc_country(tag, owners, subjects_of=None, blockaded=False):
    subjects_of = subjects_of or {}
    controlled = 0
    max_chain = 0
    cur_chain = 0
    hubs = 0
    for sid, is_hub in zip(CORRIDOR_1_STATES, CORRIDOR_1_HUBS):
        ctrl = owners.get(sid)
        is_mine = (ctrl == tag) or (subjects_of.get(ctrl) == tag)
        if is_mine:
            controlled += 1
            cur_chain += 1
            if cur_chain > max_chain:
                max_chain = cur_chain
            if is_hub:
                hubs += 1
        else:
            cur_chain = 0

    if blockaded:
        roshen_inc = 0.0
    elif controlled > 0:
        roshen_inc = controlled * 1.5 + max(0, max_chain - 1) * 1.0 + hubs * 2.5
    else:
        roshen_inc = 0.0

    sup = min(0.30, max_chain * 0.03 + hubs * 0.02)
    if blockaded:
        sup -= 0.10
    con = min(0.25, max_chain * 0.02 + hubs * 0.02)
    ic = min(0.20, max_chain * 0.015 + hubs * 0.015)

    return dict(
        segs=controlled,
        chain=max_chain,
        hubs=hubs,
        roshen=round(roshen_inc, 3),
        supply=round(sup, 4),
        const=round(con, 4),
        ic=round(ic, 4),
    )


def layer1_static_scanner():
    errors = []
    # Check UTF-8 BOM + uppercase diplomatic keys
    for lf in LOC_FILES:
        path = os.path.join(ROOT, lf)
        if not os.path.exists(path):
            errors.append(f"Missing loc file: {lf}")
            continue
        raw = open(path, "rb").read()
        if not raw.startswith(b"\xef\xbb\xbf"):
            errors.append(f"Missing UTF-8 BOM: {lf}")
        txt = raw.decode("utf-8-sig")
        if "PRK_RW_BLOCKADE_ACTION_TITLE:" not in txt:
            errors.append(f"Missing uppercase PRK_RW_BLOCKADE_ACTION_TITLE in {lf}")
        if "PRK_RW_BLOCKADE_ACTION_ACTION_DESC:" not in txt:
            errors.append(f"Missing uppercase PRK_RW_BLOCKADE_ACTION_ACTION_DESC in {lf}")

    # Scan Clausewitz files for forbidden patterns
    for rf in RW_FILES:
        path = os.path.join(ROOT, rf)
        if not os.path.exists(path):
            errors.append(f"Missing file: {rf}")
            continue
        txt = open(path, encoding="utf-8").read()
        code = "\n".join(line.split("#", 1)[0] for line in txt.splitlines())
        # Brace balance
        if code.count("{") != code.count("}"):
            errors.append(f"Brace mismatch in {rf}: {{={code.count('{')} }}={code.count('}')}")
        # Forbidden >= or <= in check_variable
        for m in re.finditer(r"check_variable\s*=\s*\{[^}]*\}", code):
            blk = m.group(0)
            if ">=" in blk or "<=" in blk:
                errors.append(f"Forbidden >=/<= in check_variable in {rf}: {blk}")
        # Silent-zero var:X.Y chain
        for m in re.finditer(r"var:[A-Za-z0-9_]+\.[A-Za-z0-9_]+", code):
            errors.append(f"Silent-zero var:X.Y chain in {rf}: {m.group(0)}")
        # `if =` inside `limit = { ... }` (simple heuristic)
        for m in re.finditer(r"limit\s*=\s*\{\s*if\s*=", code):
            errors.append(f"`if` directly inside `limit` in {rf}")
    # Ensure roshen_railway_income is wired separately in roshen_economy_effects.txt
    re_txt = open(os.path.join(MOD, "common/scripted_effects/roshen_economy_effects.txt"), encoding="utf-8").read()
    if "roshen_railway_income" not in re_txt:
        errors.append("roshen_railway_income not wired in roshen_economy_effects.txt")
    # Ensure TGA sprites exist
    for sp in ("prk_rw_node_icons.tga", "prk_rw_track_seg.tga", "prk_rw_hub_star.tga"):
        if not os.path.exists(os.path.join(MOD, "gfx/interface", sp)):
            errors.append(f"Missing sprite: {sp}")
    return errors


def layer2_map_baseline():
    owners = {}
    info = {}
    for p in glob.glob(os.path.join(MOD, "history/states/*.txt")):
        txt = open(p, encoding="utf-8", errors="ignore").read()
        m_id = re.search(r"\bid\s*=\s*(\d+)", txt)
        m_own = re.search(r"owner\s*=\s*([A-Z0-9]{3})", txt)
        if not m_id:
            continue
        sid = int(m_id.group(1))
        if sid in CORRIDOR_1_STATES:
            owners[sid] = m_own.group(1) if m_own else "NONE"
            info[sid] = os.path.basename(p)
    assert len(owners) == 8, f"Expected 8 corridor states, found {len(owners)}"
    return owners


def layer3_named_tests(owners):
    checks = []

    def expect(name, cond, msg=""):
        checks.append((name, cond, msg))

    # Starting owners check
    okc = calc_country("OKC", owners)
    otn = calc_country("OTN", owners)
    hls = calc_country("HLS", owners)
    ksr = calc_country("KSR", owners)
    str_ = calc_country("STR", owners)

    expect("OKC_start_2seg_1hub", okc["segs"] == 2 and okc["chain"] == 2 and okc["hubs"] == 1, str(okc))
    expect("OKC_start_roshen", okc["roshen"] == 6.5, str(okc))
    expect("OTN_start_2seg_2hub", otn["segs"] == 2 and otn["chain"] == 2 and otn["hubs"] == 2, str(otn))
    expect("OTN_start_roshen", otn["roshen"] == 9.0, str(otn))
    expect("HLS_start_2seg_1hub", hls["segs"] == 2 and hls["chain"] == 2 and hls["hubs"] == 1, str(hls))
    expect("KSR_start_2seg_2hub", ksr["segs"] == 2 and ksr["chain"] == 2 and ksr["hubs"] == 2, str(ksr))
    expect("STR_start_silent_0", str_["segs"] == 0 and str_["roshen"] == 0.0 and str_["supply"] == 0.0, str(str_))

    # Subject counts as controlled & contiguous
    subj_otn = calc_country("OTN", owners, subjects_of={"OKC": "OTN"})
    expect("Subject_extends_chain", subj_otn["segs"] == 4 and subj_otn["chain"] == 4 and subj_otn["hubs"] == 3, str(subj_otn))

    # Ally (NOT subject) does NOT count
    ally_otn = calc_country("OTN", owners, subjects_of={})
    expect("Non_subject_excluded", ally_otn["segs"] == 2 and ally_otn["chain"] == 2, str(ally_otn))

    # Blockade zeroes Roshen transit income and applies -10% supply
    blk_otn = calc_country("OTN", owners, blockaded=True)
    expect("Blockade_zeroes_roshen", blk_otn["roshen"] == 0.0, str(blk_otn))
    expect("Blockade_reduces_supply", abs(blk_otn["supply"] - (otn["supply"] - 0.10)) < 1e-6, str(blk_otn))

    # Disconnected segments keep max_chain < controlled_segs
    split_owners = dict(owners)
    split_owners[33] = "STR"
    split_owners[31] = "STR"
    sp = calc_country("STR", split_owners)
    expect("Split_segments_no_false_chain", sp["segs"] == 2 and sp["chain"] == 1 and sp["hubs"] == 2, str(sp))
    expect("Split_segments_no_chain_roshen", sp["roshen"] == 8.0, str(sp))

    # Full corridor monopoly caps
    full_owners = {sid: "OTN" for sid in CORRIDOR_1_STATES}
    full = calc_country("OTN", full_owners)
    expect("Full_corridor_8_chain_6_hub", full["segs"] == 8 and full["chain"] == 8 and full["hubs"] == 6, str(full))
    expect("Full_corridor_supply_capped", full["supply"] <= 0.30, str(full))
    expect("Full_corridor_const_capped", full["const"] <= 0.25, str(full))
    expect("Full_corridor_ic_capped", full["ic"] <= 0.20, str(full))

    # Zero-segment blockaded nation gets -10% supply and 0 roshen
    blk_zero = calc_country("STR", owners, blockaded=True)
    expect("Zero_seg_blockade_floor", blk_zero["roshen"] == 0.0 and blk_zero["supply"] == -0.10, str(blk_zero))

    return checks


def layer4_fuzzer(n=500):
    rng = random.Random(42)
    tags = ["OKC", "OTN", "HLS", "KSR", "STR", "FRU", "BBK"]
    failures = []
    for i in range(n):
        owners = {sid: rng.choice(tags) for sid in CORRIDOR_1_STATES}
        subjects = {}
        for t in tags:
            if rng.random() < 0.2:
                over = rng.choice(tags)
                if over != t:
                    subjects[t] = over
        blockaded = {t: (rng.random() < 0.25) for t in tags}
        for t in tags:
            res = calc_country(t, owners, subjects_of=subjects, blockaded=blockaded[t])
            if not (0 <= res["chain"] <= res["segs"] <= 8):
                failures.append(f"Run {i} {t}: invalid chain/segs {res}")
            if not (0 <= res["hubs"] <= 6):
                failures.append(f"Run {i} {t}: invalid hubs {res}")
            if blockaded[t] and res["roshen"] != 0.0:
                failures.append(f"Run {i} {t}: blockaded but roshen>0 {res}")
            if res["supply"] > 0.3001 or res["const"] > 0.2501 or res["ic"] > 0.2001:
                failures.append(f"Run {i} {t}: cap exceeded {res}")
            if res["supply"] < -0.1001:
                failures.append(f"Run {i} {t}: supply below floor {res}")
    return failures


def layer5_monte_carlo(owners, runs=200):
    rng = random.Random(1337)
    tags = ["OKC", "OTN", "HLS", "KSR"]
    we_under_blockade = []
    roshen_totals = []
    for _ in range(runs):
        cur_owners = dict(owners)
        we = {t: 0.0 for t in tags}
        blk_timer = {t: 0 for t in tags}
        cd_timer = {t: 0 for t in tags}
        cum_roshen = 0.0
        for wk in range(52):
            # Occasional state flips
            if rng.random() < 0.08:
                sid = rng.choice(CORRIDOR_1_STATES)
                cur_owners[sid] = rng.choice(tags)
            for t in tags:
                if blk_timer[t] > 0:
                    blk_timer[t] -= 1
                    we[t] = min(100.0, we[t] + 0.5)
                if cd_timer[t] > 0:
                    cd_timer[t] -= 1
                res = calc_country(t, cur_owners, blockaded=(blk_timer[t] > 0))
                cum_roshen += res["roshen"]
                if cd_timer[t] == 0 and (res["hubs"] >= 1 or res["segs"] >= 2) and rng.random() < 0.15:
                    target = rng.choice([x for x in tags if x != t])
                    if blk_timer[target] == 0:
                        blk_timer[target] = 26  # 180 days ~ 26 weeks
                        cd_timer[t] = 26
        we_under_blockade.append(max(we.values()))
        roshen_totals.append(cum_roshen)
    avg_max_we = sum(we_under_blockade) / len(we_under_blockade)
    avg_roshen = sum(roshen_totals) / len(roshen_totals)
    ok = (5.0 <= avg_max_we <= 40.0) and (500.0 <= avg_roshen <= 2500.0)
    return ok, avg_max_we, avg_roshen


def main():
    print("=== PRYKARPATTIA RAILWAY CORRIDORS — 5-LAYER RED-TEAM AUDIT ===")
    l1 = layer1_static_scanner()
    print(f"[Layer 1] Static Scanner: {len(l1)} errors")
    for e in l1:
        print("  ERROR:", e)

    owners = layer2_map_baseline()
    print(f"[Layer 2] Real Map Baseline: 8 states loaded -> {owners}")

    l3 = layer3_named_tests(owners)
    l3_fail = [c for c in l3 if not c[1]]
    print(f"[Layer 3] Named Tests: {len(l3) - len(l3_fail)}/{len(l3)} passed")
    for name, ok, msg in l3_fail:
        print(f"  FAIL {name}: {msg}")

    l4 = layer4_fuzzer(500)
    print(f"[Layer 4] Red-Team Fuzzer (500 runs): {len(l4)} exploits/errors")
    for e in l4[:10]:
        print("  EXPLOIT:", e)

    l5_ok, avg_we, avg_r = layer5_monte_carlo(owners, 200)
    print(f"[Layer 5] Monte Carlo (200x52wk): {'PASS' if l5_ok else 'FAIL'} | avg_max_WE={avg_we:.1f}% | avg_yearly_corridor_roshen={avg_r:.1f}")

    total_fail = len(l1) + len(l3_fail) + len(l4) + (0 if l5_ok else 1)
    if total_fail:
        print(f"\nAUDIT FAILED ({total_fail} issues)")
        sys.exit(1)
    print("\nALL 5 LAYERS PASSED (0 issues)!")


if __name__ == "__main__":
    main()
