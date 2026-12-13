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
- **Automatic Skill Updates:** Whenever significant new technical experience, engine invariants, or workflow fixes are discovered during a task, automatically update the relevant `.agent/skills/*/SKILL.md` file with the new findings.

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
