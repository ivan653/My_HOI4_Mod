# My HOI4 Mod — Project Instructions & Technical Notes

## Project Goal
Create a large-scale total-conversion mod for **Hearts of Iron IV** (target version: `1.20.*` / Operation Postern `v1.20.1.0`) featuring:
- Substantial map overhaul (fully custom map);
- New countries, regions, politics, and history;
- Complex gameplay mechanics (custom national focuses, decisions, national spirits, events, and systemic mechanics).

## Working Directories
- **Mod Project Workspace:** `/home/ivan/ImportantFiles/My HOI4 Mod`
  - `mod/` — mod root directory loaded by the HOI4 launcher
  - `tools/` — generation and validation scripts (e.g. `generate_demo_map.py`)
  - `Історія і геймплей/LORE.md` — countries, leaders, ideologies, and mod lore
- **Base Game Installation:** `/home/ivan/.local/share/Steam/steamapps/common/Hearts of Iron IV`
- **Paradox User Data / Mod Descriptors / Logs:** `/home/ivan/.local/share/Paradox Interactive/Hearts of Iron IV`
- **Archived Stage 1 MVP Notes:** `ARCHIVE_STAGE1_MVP.md`

---

## Critical Engine Requirements & Lessons Learned (HOI4 1.20)

These technical constraints were discovered and verified while debugging the custom map and total-conversion setup:

### 1. Province Geometry — Avoid Identical `center_x` (`SIGFPE`)
- During map post-processing (`ThreadedPostPostRead`), HOI4 computes integer slope `dy / dx` between province bounding-box centers.
- If adjacent provinces are arranged in a perfectly aligned vertical grid so their bounding boxes share the exact same `center_x`, `dx == 0` causes an integer divide-by-zero crash (`SIGFPE`).
- **Rule:** Always stagger or offset vertical borders between rows of provinces (and sea zones) so no two provinces share identical `center_x`. Ensure every province is a single 4-connected component with no 4-way X-crossings.

### 2. Indexed BMP Headers (`biClrUsed = 0`)
- `rivers.bmp`, `terrain.bmp`, `cities.bmp`, and `trees.bmp` must be 8-bit indexed (`P`) BMPs using the exact vanilla color palettes.
- Pillow writes `biClrUsed = 256` (or `255`) in the BMP header, which fails HOI4's `_pRiverDefinition->GetColors() == 0` check (`MAP_ERROR: Palette in rivers.bmp is probably not correct`).
- **Rule:** Zero out `biClrUsed` and `biClrImportant` (bytes `46..54` of the BMP header) after saving indexed BMPs.

### 3. Coastal Provinces MUST Have `naval_base_spawn` in `map/buildings.txt`
- Every land province marked `coastal = true` in `definition.csv` **must** have a `naval_base_spawn` entry in `map/buildings.txt`:
  `state_id;naval_base_spawn;x;9.50;z;0.00;adjacent_sea_province_id`
- Missing port spawn entries cause a `SIGSEGV` immediately after clicking **Start** (`Launching SINGLEPLAYER-game`), because the engine looks up an uninitialized/zeroed port/state reference.
- Also avoid trailing blank lines in `map/buildings.txt` (which trigger `invalid arguments count`).
- Note coordinate conversion: HOI4 world `X = bmp_x`, world `Z = (map_height - 1) - bmp_y`.

### 4. Default Generic Focus Tree Fallback (`default = yes`)
- When using `replace_path="common/national_focus"`, there must always be at least one focus tree with `default = yes` (e.g., `common/national_focus/00_generic.txt` with `id = generic_focus`).
- Without a `default = yes` fallback, initialization crashes with `SIGSEGV` (`pTree && "Country focus tree is not set"`).

### 5. Required `replace_path` Entries & 1.20 Total-Conversion Files
- Every `replace_path` must be kept in sync in **both** `mod/descriptor.mod` and `<Paradox User Data>/mod/my_hoi4_mod.mod`.
- **HOI4 1.20 specific:** `common/ai_faction_theaters` references vanilla strategic region IDs and must be replaced via `replace_path="common/ai_faction_theaters"` with a valid custom theater file (`00_demo_theaters.txt`).
- `common/ai_areas` should contain at least one valid area (`default.txt`) referencing custom land strategic regions.
- Override `tutorial/tutorial.txt` with `tutorial = {}` so vanilla tutorial scripts do not reference missing states/provinces.
- Populate `map/supply_nodes.txt`, `map/railways.txt`, `map/weatherpositions.txt`, and `map/unitstacks.txt` with valid custom map IDs/coordinates, and terminate `map/adjacencies.csv` with `-1;-1;;-1;-1;-1;-1;-1;-1 `.

### 6. Asset & Debugging Conventions
- **Debugging Launch Flags:** Use `-debug -crash_data_log` (not just `-debug_mode`). Full `-debug` mode surfaces critical map validation errors in `logs/error.log` (such as missing coastal ports) that are silent in normal mode.
- **Localisation:** All `.yml` files must be encoded as **UTF-8 with BOM** (`utf-8-sig`) and begin with `l_english:`.
- **Flags:** Uncompressed 32-bit `.tga` in `gfx/flags/` (`82x52`), `gfx/flags/medium/` (`41x26`), and `gfx/flags/small/` (`10x7`).
- **Rivers (`rivers.bmp`):** Strictly 1-pixel-wide, 4-connected paths (no 2×2 blocks, no diagonal jumps), starting with index `0` (green source) and terminating adjacent to index `254` (water).
- **Documentation Language:** Always write all project instructions, lore documents, and technical notes in **English**.
- **Automatic Skill Updates:** Whenever significant new technical experience, algorithms, engine invariants, or workflow fixes are discovered during a task, **always proactively propose** updating (or update) the relevant `.agent/skills/*/SKILL.md` file with the new findings, canonical entry-point scripts, and parameter-sync rules (see `.agent/rules/proactive-skill-updates.md`).

### 7. AI Army Retention & Mobilization Laws (`_manpower.txt`)
- **AI Defines & Strategy:** Because Prykarpattia states have small populations (`675–88k`) and `0–7` military factories, vanilla `NAI` (`WANTED_UNITS_MANPOWER_DIVISOR = 21000`) causes AI countries to disband their starting divisions. Keep `mod/common/defines/01_prykarpattia_ai_defines.lua` (`WANTED_UNITS_MANPOWER_DIVISOR = 25`, `WANTED_UNITS_WEIGHT_FRONTS_WANT = 0.85`, `WANTED_UNITS_MIN_DEFENCE_FACTOR = 1.5`) and `mod/common/ai_strategy/00_prykarpattia_global_ai.txt` (`build_army = 30`).
- **Mobilization Laws Invariant:** `mod/common/ideas/_manpower.txt` must retain `law = yes`, `use_list_view = yes` inside `mobilization_laws`, and valid `allowed` blocks on laws (never `allowed = { always = no }`, which leaves countries with `0%` mobilization and causes divisions to be deleted at `1936.01.01.13`).

### 8. Custom Autonomy, Decisions & Newly Spawned Tags
- **Custom `autonomy_state`:** Put dynamic conditions (`has_country_flag = ...`) in `can_take_level`, not `allowed` (which is cached at startup). Set `is_puppet = no` with `can_not_declare_war = yes` and `can_decline_call_to_war = yes` when subjects should not be auto-dragged into overlord wars.
- **Decision `custom_cost_text`:** Always define both `<key>` and `<key>_blocked` in localisation `.yml` files.
- **Mid-Game Tag Spawns:** Any country spawned after `on_startup` (e.g. separatist communes) must explicitly call `roshen_init_economy = yes` so its Roshen treasury starts at `50` instead of `0`.

---

## Core Gameplay Mechanics

### 1. Roshen Chocolate Economy & State Budget Allocation
- Weekly `roshen_chocolates` treasury (`on_weekly` → `roshen_weekly_tick`), combining base/factory/population tax income (`roshen_tax_rate`) with 4 budget sliders (`roshen_army_funding`, `roshen_social_funding`, `roshen_police_funding`, `roshen_merc_funding`), deficit penalties (`roshen_economy_deficit_modifier`), and weekly AI management (`roshen_ai_manage_budget`).
- **Details & Key Files:** See `.agent/skills/roshen-chocolate-economy/SKILL.md` (`mod/interface/roshen_economy_topbar.gui`, `mod/common/scripted_guis/roshen_economy_scripted_gui.txt`, `mod/common/scripted_effects/roshen_economy_effects.txt`, `mod/common/dynamic_modifiers/roshen_economy_modifiers.txt`).

### 2. Migration Control Mechanic
- **Unlock & UI:** Unlocked by `SHARED_SHARED_MIGRATION_FOCUS_start` (`migration_init = yes`, flag `migration_control_unlocked`), revealing `migration_control_category` with custom progress bars (`mod/interface/migration_gui.gui`, `mod/common/scripted_guis/migration_scripted_gui.txt`).
- **Equilibrium-Drift Model:** Both **State Prestige** (`mig_prestige`, `0..100`) and **National Crime** (`mig_crime`, `0..100`) drift weekly by up to `±2` toward calculated equilibrium targets (`mig_prestige_target`, `mig_crime_target`).
- **Prestige & Manpower:** Target prestige depends on ideology, stability, Roshen economy/taxes/social welfare, war & war duration (`mig_war_weeks`), and permanent focus/decision bonuses (`mig_prestige_perm_bonus`). Above `25` prestige, grants `weekly_manpower = (mig_prestige - 25) * 2` (up to `+150/week`).
- **Crime & Penalties:** Target crime rises with migration inflow pressure, low stability, and war, and decreases with law enforcement funding and permanent reductions (`mig_crime_perm_reduction`). Above `20` crime, applies `stability_factor` and `industrial_capacity_factory` penalties via `migration_control_modifier`.
- **Key Files:** `mod/common/scripted_effects/migration_scripted_effects.txt`, `mod/common/dynamic_modifiers/migration_dynamic_modifiers.txt`, `mod/common/decisions/migration_decisions.txt`, `mod/common/national_focus/shared_shared_migration_focus.txt`.

### 3. Holoskiv Separatism Crisis (`HLS` & 5 Villages)
- **Proclamation & Side Selection:** Completing `HLS_defend_holoskiv` or `HLS_side_with_separatists` in `mod/common/national_focus/HLS_focus.txt` runs `HLS_proclaim_all_communes`, carving `MLD`, `UHR`, `LKH`, `SKP`, and `SRA` (`579`, `422`) into `autonomy_hls_self_proclaimed_commune` subjects (retaining `HLS_subject_color`). Choosing separatists opens `hls_crisis.40` to switch the player (`change_tag_from = HLS`) to a village using `HLS_separatist_focus.txt` while AI `HLS` stays on its loyalist tree.
- **Loyalist vs. Village Decisions (`HLS_crisis_decisions.txt`):** `HLS` chooses **Force Suppression** (1 state at a time per village, `25 CP + 10 PP`, `35` days, scaled mission timers) or **Compromise** (shared `HLS_trust_<v>` variable `0..100%` resolving to `90–100%` Integrated Puppet, `70–89%` Puppet, `50–69%` Colony, `30–49%` Dominion, `0–29%` Independence, transferring all core village states). Villages have universal decisions for autonomy leverage, militia/forts, and seizing states. Ignored villages trigger fallback uprisings via `HLS_uprisings.txt`.

### 4. Other Regional & Shared Mechanics in `mod/`
- **Forest Union (`FRU`) Balance of Power:** `mod/common/bop/FRU_bop.txt`, `FRU_focus.txt`, `FRU_uprisings.txt` (5-stage tribal uprising if BoP drops below `-95%`).
- **Strupkiv (`STR`) & `SRA` Irredentism:** `STR_focus.txt`, `STR_sra_decisions.txt`, `STR_sra_events.txt` (West `579, 422` in `HLS`; East `580, 462` in `BDN`).
- **State `574` Mine:** `mod/common/decisions/categories/mine_categories.txt` and `mod/events/mine_events.txt`.
- **Shared Army Doctrines (`SHARED_ARMY_reform`):** `shared_army_focus.txt`, `shared_army_ideas.txt`, and `mercenary_infantry.txt` (`x = 12..24`).
