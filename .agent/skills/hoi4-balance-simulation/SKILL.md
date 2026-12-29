---
name: hoi4-balance-simulation
description: Build and run fast discrete-time Python Monte Carlo simulations, Red-Team adversarial exploit auditors, and HOI4 on_weekly telemetry logs to tune focus trees, decisions, Peace Deals, political power, command power, and Roshen economy balance.
---

# HOI4 Balance Simulation & Adversarial Auditing — Workspace Skill

Use this skill when designing, auditing, or tuning the balance of national focuses, crisis decisions, shared systems (Peace Deals, Railways, Drones/NRK, Roshen economy), mission timers, political power (`PP`), and command power (`CP`) in **My HOI4 Mod (Prykarpattia)**.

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
- When updating mission timeouts, decision costs, or Roshen formulas in `mod/`, keep the corresponding simulator in sync and re-run it to verify no `PP`/`CP` deadlocks, healthy outcome distributions, and sustainable Roshen trajectories.

---

## 2. 5-Layer Red-Team Adversarial Balance & Fuzzing Methodology (`tools/audit_*.py`)

Never ship a complex interactive, diplomatic, or economic mechanic to in-game testing without passing a **5-layer automated audit**:

1. **Layer 1 — Static Clausewitz Pitfall Scanner:** Scans mod scripts & `.yml` files for silent-zero `var:<var>.<field>` chains, invalid `country = var:...` tokens, forbidden `>=`/`<=` in `check_variable`, missing UTF-8 BOM, and missing uppercase diplomatic `_TITLE` keys.
2. **Layer 2 — Real Mod Map Baseline Loader:** Parses actual state counts, populations, factories, and starting OOB divisions directly from `mod/history/` (never rely solely on toy numbers).
3. **Layer 3 — Named Geopolitical, Exploit & Edge-Case Suite (30+ deterministic tests):** Enforces Conservation Laws (*Solvency*, *Non-Fungibility*, *Opening Inertia*, *Existential Resolve / "Ethiopia"*), low-VP occupation behavior, and realistic regional matchups.
4. **Layer 4 — Randomized Adversarial Red-Team Fuzzer (500+ runs):** Randomly pairs real Prykarpattia nations and attempts greedy/malicious exploits (Day-0 land theft, debt bribery, sweetener spam, capital/vassal extortion) — must achieve **0 exploits**.
5. **Layer 5 — Discrete-Time Monte Carlo Timeline Simulator (200+ runs):** Simulates multi-month trajectories (stalemates, offensives, attrition, existential defense) and asserts healthy statistical pacing bounds (median resolution week, resistance rate, zero deadlocks).

- **Canonical reference:** `tools/audit_peace_deals.py` (746+ total checks across all 5 layers: 46 named scenarios + 500 fuzz + 200 Monte Carlo + static scanner, running in `<0.2s`). Keep `tools/audit_*.py` synced 1-to-1 whenever tuning constants in `mod/common/scripted_effects/`.
- **Crisis + Uprising War Combat Check (`tools/audit_babianka.py`):** For political separatism crises, never simulate only the decision timer — always include a **Lanchester-style combat simulation** comparing real parent vs. rebel battalion counts, `core_defence` / fervor spirits, mutiny shock debuffs, and wartime Roshen factory loss. Also enforce the **Total-Core Anti-Separatist Guard** inside `peace_deals_core_effects.txt` (`NOT = { all_owned_state = { is_core_of = ROOT } }`) so AI regimes never sign partial peace treaties leaving rump enclaves containing their own national cores.
- **Engine gate:** Always finish with `python3 tools/validate_mod.py` (`0` errors) and check `logs/error.log` after launch.

---

## 3. HOI4 `1.20.*` Diplomatic & Scripted GUI Pitfalls (Verified)
- **`scripted_diplomatic_actions` Scope:** `ROOT` is the **initiator (player)** and `THIS` is the **target country** — **NOT `FROM`**. Always check `has_war_with = ROOT` in `visible`/`selectable`, and store `PREV.id` inside `ROOT = { ... }` in `complete_effect`.
- **Diplomatic Action Localisation Case:** HOI4 resolves diplomatic action button titles using **UPPERCASE** `<ACTION_KEY>_TITLE` and `<ACTION_KEY>_ACTION_DESC` (e.g. `PRK_NEGOTIATE_PEACE_ACTION_TITLE`).
- **`diplomatic_relation` Target Syntax:** `diplomatic_relation = { country = var:... }` fails to parse (`Malformed token`). Always scope into `var:target = { diplomatic_relation = { country = ROOT relation = non_aggression_pact active = yes } }`.
- **Trigger vs. Effect `if` Blocks:** `if = { limit = { ... } }` is an **effect** keyword and is invalid inside a `limit = { ... }` trigger block; express conditional triggers with `OR = { AND = { ... } AND = { ... } }`.
- **Floating-Point Drift Variables:** Do not `round_variable` an equilibrium-drift accumulator (like `prk_war_exhaustion`) on every tick or sub-0.5 weekly changes will stall; format integers in localisation via `[?var|0]` instead.
- **Chained `var:target.variable` Silent-Zero Pitfall:** Reading `var:prk_pd_target.surrender_progress` or `[?prk_pd_target.prk_war_exhaustion]` directly on the RHS or in localisation silently evaluates to `0` without logging an error in `error.log`. Always scope into `var:prk_pd_target = { set_temp_variable = { t_x = some_var } }` and copy `t_x` onto `ROOT` display variables.
- **Unclipped `selected_state_context` Map Pickers:** Vanilla `selected_state_view` clips child windows outside `434px` width. Omit `parent_window_token = selected_state_view` and float at `orientation = LOWER_LEFT` (`x = 444`) so the picker is never clipped.
- **AI vs. Player Shared State Variable Races:** Pause AI weekly builders that write per-state variables (like `prk_pd_state_cost`) while `any_country = { is_ai = no has_country_flag = ... }` has the corresponding player GUI open.
- **Low-VP Map Occupation:** Many Prykarpattia field/forest states have `0` Victory Points, so vanilla `surrender_progress` underreports territorial losses; always use `max(surrender_progress, occupied_states_ratio * 0.85)` for War Exhaustion and Peace Acceptance.
- **`on_startup` Scope Is `None`:** Top-level calls to scripted effects inside `on_startup = { effect = { ... } }` fail with `Invalid Scope ... provided: None`. Always invoke init/array effects inside `every_country` / `random_country` (guarded by a global flag), and inside reusable multi-caller scripted effects prefer `for_each_scope_loop` + `PREV` over `ROOT` so the effect works identically from `on_startup`, `on_weekly`, `on_state_control_changed`, and target-scoped diplomacy/decisions.
- **Multi-Tab Scripted GUIs (`containerWindowType` `*_visible` Pitfall):** `*_visible` triggers inside a `scripted_gui` do **not** reliably hide nested `containerWindowType` tab panels — the last panel draws on top. Always declare each tab panel as its own top-level `containerWindowType` and its own `scripted_gui` block with an explicit `visible = { ... }` condition.
- **Dynamic Flag/Variable Suffixes (`@var:` Is Invalid):** Clausewitz does **not** expand `@var:<temp>` inside flag or variable names (e.g., `my_flag_@var:t_tgt` fails silently). Only native `@ROOT`, `@PREV`, `@THIS`, `@FROM`, and `@TAG` work — store pairwise cooldowns on the target country using `@ROOT`.
- **Vanilla Button Sprites & Bitmap Font Glyphs:** `GFX_button_190x34` does **not** exist in vanilla HOI4 (renders a fallback portrait/helmet sprite and logs `Could not find sprite type`); use `GFX_button_148x34` or `GFX_button_221x34`. Unicode bullet `•` (U+2022) renders as `?` in `hoi_16mbs`; always use ASCII `-`.

---

## 4. In-Engine Telemetry (`on_weekly` + `game.log`)

When verifying tactical AI behavior, peace conferences, or war outcomes in the actual HOI4 engine:
1. Add a temporary `on_weekly` effect logging key variables to `logs/game.log`:
   ```pdx
   log = "[GetDateText] [Root.GetTag] PP:[?political_power] CP:[?command_power] STAB:[?stability] ROSHEN:[?roshen_chocolates] DIVS:[?num_divisions]"
   ```
2. Run HOI4 (`-debug -crash_data_log`, never `-hands_off`) and parse `logs/game.log` to compare real engine behavior against the Python model.
3. Remove temporary `log = ...` hooks before committing.
