---
name: prykarpattia-design-vision
description: Author's creative style, lore tone, systems philosophy, collaboration workflow, and approved country concepts (including Strupkiv) for My HOI4 Mod (Prykarpattia).
---

# Prykarpattia Mod — Author Style, Lore Vision & Design Philosophy

Load this skill whenever designing new focuses, narrative events, country reworks, or systemic mechanics so that every addition matches the author's exact voice, humor, and strategic vision.

## 1. Core Setting & Narrative Tone
- **Origin Premise:** A nuclear war erupts following a botched assassination attempt on US President Trump by the "Roshen" company led by Petro Poroshenko (the failed *"Chocolate Mossad"* operation delivering a rigged chocolate bar to the White House). Major world states collapse or lose influence. Across the Otyniia and Korshiv hromadas in Prykarpattia, power fragments among ambitious local characters whose personal backgrounds and quirks directly shape state policy due to the compact scale of their domains.
- **Signature Tone (Absurd-Yet-Grounded Post-Apocalypse):**
  - Fuse **authentic local micro-geography and real village landmarks** (*brickworks, veterinary clinic, "U Chobaniuka", Babianka, Uhornyky Monastery, "Zorepad" store, Uhornyky Lake*) with **serious HOI4 grand-strategy systems** and sharp, self-aware irony.
  - Every country has a defining starting identity and internal tension:
    - **Holoskiv (`HLS`):** Oligarchic republic nominally led by inexperienced Ivan Pasichniak; magnates ruin the economy, driving 5 subjugated villages into separatism (`MLD`, `UHR`, `LKH`, `SKP`, `SRA`).
    - **Korshiv Socialist Republic (`KSR`):** Communist Party dictatorship under former Korshiv Vocational Agrarian Lyceum student Viktor Boiechko; stable core vs. stubborn rural partisans on the fringes.
    - **Ost-Kalush Company (`OKC`):** Corporate state under Director-General Andrii Tkachuk (seized Vorona via financial schemes and raids); governs territory strictly as a business asset (including shadow narcotics smuggling).
    - **Forest Union (`FRU`):** Formally united coalition of field commanders in the southern woods (Kubaivka vs. 5 tribes Balance of Power).
    - **Small Peasant States (`TRH`, `BRT`, `SDL`, `BHR`, `STN`, `BDN`):** Small populations, field-dominated regions, grain & natural produce trade.

## 2. Systems Design Philosophy
1. **Flexible & Self-Balancing Over Hardcoded Locks:** Build mechanics on adaptive, multi-factor formulas and natural trade-offs rather than brittle scripted prohibitions or country-specific hacks.
2. **Shared Foundations First:** Build deep multinational systems (Peace Deals, Railway Corridors, Drones/NRK, Tractor Techs, Soft Power/Trade, Hybrid Ecology) before wiring country-specific focus trees on top of them.
3. **No Free Lunch:** Every strong buff must carry systemic costs (Roshen upkeep, ecological degradation, stability/diplomatic backlash, or mutually exclusive opportunity cost).
4. **Always Clarify in Detail Before Implementing:** When given a new goal, audit existing mod files first, propose a concrete architectural vision, and ask thorough, structured clarifying questions before coding.
5. **Automated Red-Team Balance Verification:** Never ask the author to hunt for exploits manually in-game — run an automated Red-Team Python auditor (`tools/audit_*.py`) first (see `hoi4-balance-simulation`).

## 3. Strupkiv (`STR`) Rework & Babianka (`BBK`) Arc (IMPLEMENTED)
- **Starting Setup:** `fascism` with **Ivan Chobaniuk** (`STR_ivan_chobaniuk`, fixed to `fascism_ideology`); `12` starting divisions (`36` bats) placed in Strupkiv-proper (`49, 50, 357`) outside Babianka; `64` unique focuses (`x = 33..81`) with clean semantic `STR_*` IDs and fixed `STR_no_borders` (`OR` instead of `AND`).
- **Babianka Separatism Crisis (`BBK`):** Dynamic `bbk_unrest` & `bbk_raid_prep` Scripted GUI (`STR_babianka_*`); all 10 Babianka states carry starting `add_core_of = BBK` (`87,88,89,160,431,449,517` in `STR` = 60% of civs; `86,346,402` in `OTN`). `STR_spirit_night` has 3 outcomes (`75+` clean, `40–74` messy, `<40` botched uprising). `BBK` spawns **`12` two-battalion divisions** (`12..16` with `OTN`/`FRU` covert support) spread across all 7 states with `prioritize_location` + `BBK_freedom_fervor`, plus `STR_babianka_mutiny_shock`. Audited by `tools/audit_babianka.py` (Lanchester war sim).
- **"U Chobaniuka" Monopoly:** Connected directly to `roshen_extra_weekly_income` (`+2.5` Restaurant, `+2.5` Store, `+5.0` & `+40` one-time on *Absolute Monopoly*, `+10 bbk_unrest`).
- **Great AI-zation, Ecology & "Project Atlantis":** Interactive `STR_aization_ui` Scripted GUI (`+0.3%` research, `+0.4%` planning, `+0.3%` prod, `+0.001` coord per `1%` `str_ai_power`). Intermediate `STR_deforestation` (`+10%` AI, `+15` eco, sets `STR_strupkiv_forest_cleared` hook for future 3D tree swap). Optional `STR_project_atlantis` (`+15%` AI, `+30` eco, `FRU`/`OTN`/`HLS` backlash). *Technological Singularity* promotes **AI "Geminenko"** (`STR_geminenko`, placeholder DDS) and hooks `STR_project_swarm_tech` + `STR_army_of_nrk_tech`.
- **Economy & Foreign Policy:** Brickworks → *Dig Deeper* (steel/tungsten/aluminium); Vet Clinic (*Horses*, *Cows*, *Dogs* all takeable); *Strupkiv Lyceum* (`+1` research slot `2→3`); MIC *Hora* / *Dolyna*. Consensus buyouts: `HLS` (`150` Roshen + NAP for `579, 422`), `BDN` (`60` Roshen + NAP for `580, 462`). Late expansion: `FRU` (`165, 170, 182, 425`), all 4 `OTN` border states (`346, 402, 477, 577`), Uhornyky Lake (checks no active NAP).
- **Democratic Branch (`STR_kick_vania_out`, Oleh Smoliak):** `STR_oleh_smoliak` wired from `Media/Олег Смоляк.jpeg` (`156×210` DDS); short civil war risk if democratic support `<35%` (or soft exit for `30` Roshen + `50 PP`). Includes *Legacy of Deputy Hryhoruk* (1848 MP), *Vintoniak Press*, *Compromise with Babianka* (peaceful `BBK` reunification + cosmetic tag **`STR_SBR`** *Strupkiv-Babianka Republic*), *Koropetskyi School* + 4 local shops (*Furashka*, *U Kyryla*, *Styl*, *Prydorozhnii*), *Clean Oprashyna* (`-15 eco_damage`), and *Uhornyky Lake Initiative* unlocking the shared `UHR_LAKE_joint_pact` branch.
- **Pending Follow-Ups:** Custom portrait for AI "Geminenko", `trees.bmp` → 3D entity swap for `STR_strupkiv_forest_cleared`, and overriding vanilla `sea_warlord_subject.txt` / `sea_integrated_warlord_subject.txt` to fix the `SKP`/`HLS` "Warlord Subject" icon leak.
