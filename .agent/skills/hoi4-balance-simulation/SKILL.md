---
name: hoi4-balance-simulation
description: Build and run fast discrete-time Python Monte Carlo simulations and HOI4 on_weekly telemetry logs to tune focus trees, decisions, political power, command power, and Roshen economy balance.
---

# HOI4 Balance Simulation — Workspace Skill

Use this skill when designing, auditing, or tuning the balance of national focuses, crisis decisions, mission timers, political power (`PP`), command power (`CP`), and Roshen Chocolate Economy for any country in **My HOI4 Mod (Prykarpattia)**.

## 1. Discrete-Time Python Simulation (`tools/simulate_*.py`)

Always ground simulations in real mod files rather than hardcoded estimates:
- **States & Economy Baseline:** Parse `mod/history/states/*.txt` for owned states (`manpower`, `industrial_complex`, `arms_factory`) and `mod/history/countries/<TAG>*.txt` for starting `stability`, `war_support`, `research_slots`, and national spirits.
- **Army Baseline:** Parse `mod/history/units/<TAG>_1936.txt` for division count and battalion count (e.g., `battalions * 0.30` Roshen/week base upkeep, scaled by army doctrine).
- **Engine Constants (`00_defines.lua`):**
  - Base daily `PP` gain: `2.0` (scaled by `political_power_factor` from stability, spirits, and `roshen_budget_police_pp`), minus `1.0/day` while a national focus is active.
  - Base daily `CP` gain: `0.4/day` (`14 CP` per 35 days).
- **Roshen Chocolate Economy Tick (every 7 days):**
  - `pop_earnings = total_pop / 140.0`
  - `tax_income = pop_earnings * (tax_rate / 100.0)`
  - `weekly_income = 2.0 + total_civ * 1.5 + tax_income`
  - `weekly_expenses = regular_upkeep + total_pop * 0.0005 * (social_fund/100) + total_pop * 0.00035 * (police_fund/100) + merc_cost`
  - Negative `roshen_chocolates` activates `roshen_deficit_active` (`-10%` stability, `-15%` org, `-10%` attack).

### Reference Implementation
- `tools/simulate_hls_crisis.py` — 200-run Monte Carlo simulator for the Holoskiv (`HLS`) separatism crisis across `ai_default`, `player_force`, `player_compromise`, and `player_mixed` strategies.
- When updating mission timeouts, decision costs, or Roshen formulas in `mod/`, keep the corresponding simulator in sync and re-run it to verify:
  - No unintended `PP` or `CP` deadlocks;
  - Expected distribution of outcomes (e.g., peace/autonomy tiers vs. wars);
  - Reasonable Roshen budget trajectory without accidental permanent deficit.

## 2. In-Engine Telemetry (`on_weekly` + `game.log`)

When verifying tactical AI behavior, peace conferences, or war outcomes in the actual HOI4 engine:
1. Add a temporary `on_weekly` effect logging key variables to `logs/game.log`:
   ```pdx
   log = "[GetDateText] [Root.GetTag] PP:[?political_power] CP:[?command_power] STAB:[?stability] ROSHEN:[?roshen_chocolates] DIVS:[?num_divisions]"
   ```
2. Run HOI4 in observer/hands-off mode (`-debug -crash_data_log`) and parse `logs/game.log` to compare real engine behavior against the Python model.
3. Remove temporary `log = ...` hooks before committing.
