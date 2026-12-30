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

## 4. Automated In-Engine Scenario Runner & Telemetry (`tools/scenario_runner/`)

When verifying real tactical AI behavior, supply/railways, combat, peace deals, or war outcomes in the actual HOI4 `1.20.*` engine, use the **zero-touch companion submod runner** instead of manually editing `mod/`:
- **Canonical entry point:** `tools/scenario_runner/runner.py`
  - Single scenario: `python3 tools/scenario_runner/runner.py --scenario <name>` (e.g. `baseline`, `hls_crisis_watch`, `peace_deal_stress`, `otn_str_war`)
  - Batch run: `python3 tools/scenario_runner/runner.py --all`
  - Diff two runs: `python3 tools/scenario_runner/runner.py --diff <report_A> <report_B>`
  - Offline build check: `python3 tools/scenario_runner/runner.py --all --dry-run`
- **Architecture:**
  - `submod_builder.py` generates a temporary companion submod (`dependencies = { "My HOI4 Mod (Demo)" }`, no `replace_path`) containing `common/on_actions/zzz_prk_telemetry_on_actions.txt`.
  - `runner.py` backs up and restores `~/.local/share/Paradox Interactive/Hearts of Iron IV/dlc_load.json` inside a `finally`-safe context manager (even on `Ctrl+C`/crash), clears stale `game.log`/`error.log`, isolates the mod from workshop mods, launches HOI4, and terminates automatically on `PRK_TEL|DONE`.
  - `parse_telemetry.py` parses `PRK_TEL|` lines and `error.log` into `timeline.json` + `summary.md` and evaluates JSON `assertions`.
  - Unit tests: `python3 -m unittest tools/scenario_runner/test_scenario_runner.py -v`.
- **Verified HOI4 `1.20.*` Telemetry Pitfalls:**
  - **Bracket Stripping in `log = "..."`:** Square brackets like `[PRK_TEL]` are parsed as scripted localisation and silently stripped from `game.log`. Always use a plain delimiter prefix such as `PRK_TEL|`.
  - **`[Root.GetTag]` Inside `on_startup` → `every_country`:** Evaluates to empty string (`tag=`) because `ROOT` is `None` in `on_startup`. Use `[This.GetTag]` inside `every_country`.
  - **Headless Pacing (`SDL_VIDEODRIVER=x11` + `x11_input.py`):** Launching with `-gdpr-compliant -debug -crash_data_log -start_tag=<TAG> -nosound` (and **never** `-hands_off` [SIGSEGV at `Session change`] and **never** `-human_ai` [freezes AI front-line movement across all tags in HOI4 `1.20.*`!]). `runner.py` auto-detects `$DISPLAY` (e.g. `:1`), forces `SDL_VIDEODRIVER=x11`, and uses `ctypes` (`libX11`/`libXtst`) in `x11_input.py` to focus HOI4 and send `KP_Add x5 + Space` right after `PRK_TEL|START`, running completely unattended at ~`4s`/game-week.
  - **Mod Start Date:** Prykarpattia starts on **`2028.6.1`** (not `1936.1.1`). All scenario `until_date` values must be `> 2028.6.1`.
  - **Scenarios & Delayed Events:** Use `scheduled_effects` in scenario JSON (`date > YYYY.M.D` in `on_daily`) rather than Day-0 `on_startup` when declaring test wars. Canonical 5-year organic match: `baseline_5yr` (`start_tag=PRB`, `2028.6.1 → 2033.6.1`, ~22 min).
  - **Full Telemetry Fields:** `PRK_TEL|WEEK` logs vanilla (`pp`, `cp`, `stab`, `ws`, `civ`, `mil`, `divs`, `bats`, `mp_k`, `states`, `ctrl`, `surr`, `cas`, `xp`, `axp`, `b_man`, `ideo`, `fac`, `sub`, `war`) and mod (`roshen`, `r_net`, `r_tax`, `r_arm`, `r_soc`, `r_pol`, `we`, `stlm`, `food`, `f_net`, `kh`, `eco`, `rw_seg`, `rw_inc`, `tr_inc`, `tr_q`) metrics plus `WAR_START`, `PEACE_CONF`, `CAPITULATE`, `ANNEX`, `PUPPET`, `RELEASE_PUPPET`, `RELEASE_FREE`, `GOV_CHANGE`, `FACTION_CREATE`, `FACTION_JOIN`, and `STATE_CTRL`.
  - **Verified HOI4 `1.20.*` Script Bugs Found via 5-Year Run:**
    - `supply_factor` in dynamic modifiers logs `Incorrect usage of supply_factor modifier (use supply_consumption_factor instead)` — always use `supply_consumption_factor` with inverted sign (negative = better supply).
    - `instant_effect = { ... }` is invalid inside `history/countries/*.txt` (causes entire block to be skipped); call `add_equipment_production` directly at top level.
    - `owner` in event triggers must be lowercase (`OWNER` logs `invalid event target: OWNER`).
    - `allow_mission_type = { ... }` inside air equipment archetypes and `stability`/`war_support` inside `start_civil_war` are rejected by HOI4 `1.20.*`.
    - `relative_position_id` in national focuses must reference a focus defined **earlier** in the same file.
  - **AI Peace Deals Guards (`peace_deals_core_effects.txt`):**
    - `Pass 2` uses 3 contiguous expansion waves (`is_owned_by = ROOT` or already in `ROOT.prk_pd_demand_states`) so deep conquerors do not return interior occupied states on peace.
    - `Pass 3`/`Pass 4` (Roshen reparations) require `any_of_scopes = { array = prk_pd_enemy_states is_controlled_by = ROOT }` so stalemate AI cannot extort reparations without occupying territory.
    - Finishing Blow Guard stalemate threshold is `26` weeks when one side occupies `>= 55%` of the other.
    - **Alliance & Capitulation Peace Guard** (`peace_deals_actions.txt` & `prk_peace_ai_weekly_check`): both sides must satisfy `has_capitulated = no` and `OR = { is_in_faction = no is_faction_leader = yes }` so junior faction members cannot sign separate peaces or resurrect already-capitulated enemies mid-war.
  - **Multiplayer-Safe Alliance Peace Conference (`peace_deals_conf_effects.txt`, `peace_deals_conf_scripted_gui.txt`, `prk_peace_conf.gui`, `peace_deals_conf_l_english.yml`):**
    - Auto-routes from `peace_deals_actions.txt` when the faction leader has live allied war participants; uses zero `random` calls and isolates each member's bids on its own country scope (`prk_conf_bid_states`, `prk_conf_pol_targets`, `prk_conf_ready`) with deterministic tiebreaks (`Higher Bid > Core +10000 > Controller +1000 > War Contribution %`).
    - Ideology-aware AI (`prk_conf_ai_place_bids`): `democratic` AI skips foreign non-core annexations and bids on **Change Government** (`45 pts`) or **Democratic Puppet** (`70 pts`, requires `>=50%` occupation or capitulation). Political demands execute **after** `white_peace` and `leave_faction = yes`.
    - **Scope/Trigger Pitfalls Verified in Live E2E (`alliance_conf_e2e_test`):** Never assume `ROOT == host` inside multi-caller scripted effects (save `t_conf_host = THIS.id`); never use `owner = {}` inside `every_state` (iterate `every_enemy_country -> every_owned_state`).
    - Audited by **Layer 6** in `tools/audit_peace_deals.py` (12 deterministic conflict, order-independence, ideology, puppet, solvency & Roshen split tests) and live-verified by `alliance_war_peace_test` / `alliance_conf_e2e_test`.
