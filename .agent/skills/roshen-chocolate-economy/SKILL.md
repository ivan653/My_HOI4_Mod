---
name: roshen-chocolate-economy
description: Architecture, formulas, UI components, and modding rules for the Roshen Chocolate Economy (currency, population income tax slider, battalion upkeep, deficit penalties, and chocolate trade/treaty systems).
---

# Roshen Chocolate Economy — Workspace Skill

This skill documents the **Roshen Chocolate Economy** in `mod/`, including population taxes, industry income, battalion upkeep, custom Scripted GUI windows, and HOI4 scripting rules specific to this system.

## Core Files
- **Scripted Effects:** `mod/common/scripted_effects/roshen_economy_effects.txt` (`roshen_init_economy`, `roshen_recalculate_economy`, `roshen_weekly_tick`)
- **On Actions:** `mod/common/on_actions/roshen_economy_on_actions.txt` (`on_startup`, `on_weekly`, `on_state_control_changed`)
- **Dynamic Modifiers:** `mod/common/dynamic_modifiers/roshen_economy_modifiers.txt` (`roshen_economy_deficit_modifier`, `roshen_tax_rate_modifier`)
- **Topbar & Tax Slider GUI:** `mod/interface/roshen_economy_topbar.gui`, `mod/interface/roshen_economy.gfx`, `mod/common/scripted_guis/roshen_economy_scripted_gui.txt`
- **Economy Decisions:** `mod/common/decisions/roshen_economy_decisions.txt`, `mod/common/decisions/categories/roshen_economy_categories.txt`
- **Economic Diplomacy, Trade & Sanctions (replaced legacy `roshen_trade_mockup_*` / `roshen_trade_demo_*`):** `mod/common/scripted_diplomatic_actions/prk_diplomacy_actions.txt`, `mod/common/scripted_effects/prk_diplomacy_core_effects.txt`, `mod/common/scripted_effects/prk_diplomacy_influence_sanctions_effects.txt`, `mod/interface/prk_diplomacy.gui`
- **Localisation (UTF-8 with BOM):** `mod/localisation/english/roshen_economy_l_english.yml`, `prk_diplomacy_l_english.yml`, `mod/localisation/ukrainian/prk_diplomacy_l_ukrainian.yml`

## Economic Formulas

### 1. Population Income Tax
- Every **140 controlled citizens** earn **1 Roshen Chocolate / week** (`roshen_pop_earnings = sum(state_population / 140)` across `every_controlled_state`).
- Tax rate variable: `roshen_tax_rate` (default `20`, range `0..100`, adjustable in steps of `5%` or `10%` via the custom slider UI).
- Weekly tax revenue: `roshen_tax_income = roshen_pop_earnings * roshen_tax_rate / 100`.
- Dynamic modifier (`roshen_tax_rate_modifier`, neutral at `20%`):
  - `stability_factor = (20 - roshen_tax_rate) * 0.005` (`+10%` at `0%` tax, `0%` at `20%`, `-40%` at `100%`).
  - `war_support_factor = (20 - roshen_tax_rate) * 0.0025` (`+5%` at `0%` tax, `0%` at `20%`, `-20%` at `100%`).
- Recalculated automatically on `on_startup`, `on_weekly`, `on_state_control_changed`, and whenever the player moves the tax slider.

### 2. Industry & Base Income
- Base state income: `2.0` Roshen/week.
- Civilian factory income: `roshen_civ_income = num_of_civilian_factories * 1.5`.
- Optional bonus/upkeep variable: `roshen_extra_weekly_income` (defaults to `0` when unset; used by `STR` *"U Chobaniuka"*, datacenter upkeep, democratic village shops, and `UHR_LAKE` joint focuses).
- Dedicated railway transit variable: `roshen_railway_income` (maintained separately by `prk_railway_core_effects.txt`, zeroed during railway blockades).
- Dedicated trade/concession flow variable: `roshen_trade_income` (weekly trade contracts, credit repayments, transit quotas, and economic concession dividends from `prk_diplomacy_*`).
- Dedicated sanctions deduction variable: `roshen_sanctions_penalty` (subtracted from weekly income, capped at `min(30, 40% of civ + trade + 4)`).
- Total weekly income: `roshen_weekly_income = 2 + roshen_civ_income + roshen_tax_income + roshen_extra_weekly_income + roshen_railway_income + roshen_trade_income - roshen_sanctions_penalty`. (All three lines `Railways`, `Trade & Contracts`, and `Sanctions` are exposed in `ROSHEN_TOPBAR_TOOLTIP`.)

### 3. Battalion Upkeep, State Budget Allocation & Deficit
- **Budget Allocation (`0..200%`, step `10%`, neutral at `100%`):**
  - **Army (`roshen_army_funding`):** Base `0.30` Roshen/week per regular battalion, separated from Drone/NRK units (no double-counting in `reg_bats`), scaled by army doctrine ideas (`shared_army_professional_*` = `×1.4`, `shared_army_mass_mob_*` = `×0.8`, `shared_army_tdf_*` = `×0.6`). Scales `army_org_factor`, `army_attack_factor`, and `experience_gain_army_factor`.
    - **Drone & NRK Upkeep (`roshen_drone_nrk_upkeep`):** Line battalions `fpv_drone_battalion` & `combat_nrk` = **`0.80` Roshen/week** (`0.60` for `combat_nrk` with `STR_army_of_nrk_tech` 25% discount); support companies `heavy_bomber_drone_company`, `uav_recon_company`, `nrk_logistics_company`, `ew_antidrone_company` = **`0.40` Roshen/week**. Included inside `roshen_regular_upkeep` and scaled by `roshen_army_funding`.
  - **Social Welfare (`roshen_social_funding`):** Base `roshen_total_pop * 0.0005`. Scales `stability_factor`, `monthly_population`, and **Migration Prestige** (`-15..+15`).
  - **Law Enforcement (`roshen_police_funding`):** Base `roshen_total_pop * 0.00035`. Scales `political_power_factor`, `resistance_growth`, and **Migration Crime** (`+15..-15`).
  - **Mercenary Wages (`roshen_merc_funding`):** Unlocked by `SHARED_ARMY_mercenaries` (`roshen_merc_budget_unlocked`). Base `1.20` Roshen/week per battalion (`mercenary_infantry`). Scales `army_org_factor` and `breakthrough_factor`.
- **Deficit & AI:** Negative `roshen_chocolates` sets `roshen_deficit_active`, enabling `roshen_economy_deficit_modifier` (`army_org_factor = -0.15`, `army_attack_factor = -0.10`, `stability_factor = -0.10`, `consumer_goods_factor = 0.10`). AI countries manage taxes and budget weekly via `roshen_ai_manage_budget`:
  - **Deficit austerity:** cuts peacetime army/social/police down to `50%` and raises tax up to `45%` (`55%` when `roshen_chocolates < 0`).
  - **Surplus reinvestment:** above `400` Roshen (`net > 10`) pushes social up to `180%` and police up to `160%`; above `600` (`net > 15`) pushes army up to `150%`.
  - **AI army spam cap:** `01_prykarpattia_ai_defines.lua` sets `WANTED_UNITS_INDUSTRY_FACTOR = 3.5` and `WANTED_UNITS_MIN_DEFENCE_FACTOR = 1.1`; `00_prykarpattia_global_ai.txt` applies `prykarpattia_global_roshen_austerity` (`build_army = -200`) whenever `roshen_chocolates < 30` or `roshen_weekly_net < 0`.

## Custom Tax Slider UI
- Clicking the Roshen Chocolate balance in the topbar (`roshen_topbar_btn`) toggles `roshen_tax_window_open`.
- The slider uses vanilla `GFX_slider_202` (202px track) + `GFX_scroll_drager` moved dynamically via `properties = { tax_slider_handle = { x = roshen_tax_slider_x } }` where `roshen_tax_slider_x = roshen_tax_rate * 2`.
- Supports `-5%` / `+5%` buttons (`GFX_zoom_out` / `GFX_zoom_in`), 11 clickable 10% zones along the track (`0%..100%`), quick presets (`0%, 20%, 50%, 80%, 100%`), and `Base (20%)` reset.

## Critical HOI4 Scripting Rules for This System
1. **NEVER use `>=` or `<=` in `check_variable`:** Clausewitz fails to parse them and breaks brace-matching for the rest of the file. Always use `check_variable = { var = X value = Y compare = greater_than_or_equals }` (or `less_than_or_equals`).
2. **Always write `.yml` localisation in UTF-8 with BOM (`utf-8-sig`).**
3. **Equipment transfers:** Prefer `add_equipment_to_stockpile` (`amount = -N` on seller, `amount = N producer = FROM` on buyer) for instant guaranteed transfers. Note that DLC Tank/Plane Designer custom variants cannot be enumerated in Scripted GUI (only base types/chassis).
4. **Console testing:** Close any selected state window before running `eval_effect`, or wrap with an explicit country tag (e.g., `eval_effect STR = { set_variable = { roshen_chocolates = 500 } }`).
