---
name: hoi4-focus-tree-design
description: Design, structure, audit, and balance custom HOI4 (1.20+) national focus trees for mod countries, ensuring narrative consistency with Prykarpattia lore, economy balance, and clean Clausewitz scripting.
---

# HOI4 Focus Tree Design & Balance — Workspace Skill

Use this skill when designing, reviewing, expanding, or refactoring national focus trees (`mod/common/national_focus/*.txt`) for countries in the **My HOI4 Mod (Prykarpattia)** total conversion.

## 1. Pre-Design Audit (Always Check First)
Before proposing or editing a focus tree for `<TAG>`, inspect:
1. **Lore & Neighbors:** `Історія і геймплей/LORE.md` (ideology, leader, narrative role, neighbors, uprisings).
2. **Country Setup:** `mod/history/countries/<TAG>*.txt` (starting stability, war support, research slots, politics, popularities, OOB).
3. **States & Economy Baseline:** `mod/history/states/` owned by `<TAG>` (total states, manpower, `industrial_complex`, `arms_factory`, resources) and `mod/history/units/<TAG>_1936.txt`.
4. **Characters & Spirits:** `mod/common/characters/<TAG>.txt` and `mod/common/ideas/country_ideas.txt`.
5. **Events & Decisions:** `mod/events/` (e.g., `HLS_uprisings.txt` for `MLD`, `UHR`, `LKH`, `SKP`, `SRA`) and `mod/common/decisions/`.
6. **Existing Tree:** `mod/common/national_focus/<TAG>_focus.txt` (if present).

---

## 2. Mod-Wide Balance & Narrative Rules

### A. Scale Rewards to Prykarpattia's Map
- Prykarpattia is a fractured regional map where states typically have **1,000–4,000 manpower** and **0–1 factories** per state, and mid-sized countries start with **~15–35 states**, **0–5 civilian factories**, and **0–2 military factories**.
- **Never copy vanilla major-power numbers.** Calibrate rewards to local scale:
  - Small industrial focus: `+1` civilian or military factory, or `+1–2` infrastructure / building slots.
  - Major industrial capstone: `+2` factories (or `+1` civ + `+1` mil) with a meaningful prerequisite chain or trade-off.
  - Manpower: `+1,000` to `+3,000` for local recruitment focuses (note that `shared_army_focus.txt` already grants larger shared-branch manpower if the country picks Mass Mobilization or Mercenaries).
  - Research slots: Most countries start with `2` or `3` slots; cap focus-tree additions to `+1` (rarely `+2` for major powers like `KSR`/`OTN`/`HLS` late-game) and gate behind mid/late-tree prerequisites.

### B. Roshen Chocolate Economy Synergy
- Refer to `.agent/skills/roshen-chocolate-economy/SKILL.md`:
  - Civilian factories generate `+1.5` Roshen/week each; population generates `pop / 10 * tax_rate`.
  - Regular battalions cost `0.15` Roshen/week (scaled by army doctrine), mercenaries cost `0.60` Roshen/week.
- **Design implication:** Focuses that spawn free divisions or encourage army expansion should be paired with economic/tax/civilian-industry options or explicit upkeep trade-offs so countries don't accidentally spiral into `roshen_deficit_active`.
- **Mid-game tag spawns:** Whenever a focus or event spawns a new tag (e.g., separatist communes), call `roshen_init_economy = yes` on it and provide a baseline `political_power_gain` if needed so micro-states do not drift into negative PP while running focuses.

### C. Shared Army Branch Coordination (`SHARED_ARMY_reform`)
- Every country tree that includes `shared_focus = SHARED_ARMY_reform` embeds the 4-branch military doctrine tree at **`x = 18, y = 0`**, spanning **`x = 12` to `x = 24`** down to `y = 4`.
- **Rules:**
  - Keep country-specific focuses **out of `x = 12..24` (at `y = 0..5`)** so icons never overlap. Recommended unique tree zone: **`x = 0..11`** (or **`x = 26+`** for a separate right-hand diplomatic/colonial branch).
  - Avoid negative absolute `x` coordinates (e.g., `x = 1` with `relative_position_id` offset `-7` pushes focuses to `x = -6`, clipping or crowding the left edge).
  - Do **not** duplicate the 4 shared doctrines (Professional, Mass Mobilization/TCC, Territorial Defense, Mercenaries). Instead, give countries flavor military focuses (border forts, local militias, partisan integration, weapon workshops) that complement any chosen doctrine.

### D. Narrative & Geopolitical Coherence
- Flag and challenge any focus concept that:
  - Grants effortless annexation/cores without diplomatic, covert, or military tension;
  - Ignores a country's defining starting problem (e.g., `HLS` oligarchs/separatism, `KSR` rural partisans, `STR` irredentism toward `SRA` in `HLS` state `204`);
  - Gives overpowered buffs without drawbacks or mutually exclusive opportunity costs.

---

## 3. Structural & Clausewitz Scripting Standards (HOI4 `1.20.*`)

1. **Semantic IDs:** Never leave generated IDs like `<tag>_focus_tree_focus_1`. Use `<TAG>_<branch>_<short_name>` (e.g., `STR_stabilize_the_council`, `STR_support_sra_rebels`).
2. **Symmetric `mutually_exclusive`:** Every `mutually_exclusive = { focus = B }` on `A` **must** have `mutually_exclusive = { focus = A }` on `B`. Missing the reverse link is a critical bug.
3. **Pacing (`cost`):**
   - `cost = 5` (35 days): Opening political focus, small stability/PP adjustments, urgent crisis responses.
   - `cost = 7` (49 days): Standard economic, diplomatic, or administrative reforms.
   - `cost = 10` (70 days): Major ideological pivots, war goals, faction creation, or capstone national spirit upgrades.
4. **Soft-Lock Prevention:**
   - Add `bypass = { ... }` for focuses targeting another tag or state (e.g., `NOT = { country_exists = HLS }` or `owns_state = 204`).
   - Use `available = { ... }` for war/alliance/ideology gates, and `cancel_if_invalid = yes` when prerequisites could break mid-focus.
5. **AI & UI Polish:**
   - Include meaningful `ai_will_do` factors/modifiers (not just `factor = 1` everywhere). For mutually exclusive AI decisions with equal weights, use a startup/focus `random_list` flag so the engine does not deterministically pick the top decision in the file.
   - Add `search_filters = { ... }` (`FOCUS_FILTER_POLITICAL`, `FOCUS_FILTER_INDUSTRY`, `FOCUS_FILTER_WAR_SUPPORT`, `FOCUS_FILTER_STABILITY`, `FOCUS_FILTER_ANNEXATION`, `FOCUS_FILTER_RESEARCH`, `FOCUS_FILTER_MANPOWER`).
   - Replace placeholder `GFX_goal_generic_construct_civ_factory` with thematic icons.
   - Whenever a decision uses `custom_cost_text = <key>`, always define `<key>_blocked` in `.yml` localisation, and add `ai_hint_pp_cost = <N>` when it consumes PP via `custom_cost_trigger` so the AI budgets PP for it.
   - **AI PP & CP Spending on Decisions:** Even with high `ai_will_do`, HOI4 AI hoards PP for 150-PP laws/advisors (e.g., `limited_conscription` when starting manpower is low) and ignores `cost > 0` decisions unless an active `ai_strategy` sets **both** `pp_spend_priority` (`id = decision`, `value = 500`, `id = idea`, `value = -200`) **and** `pp_spend_amount` (`id = decision`, `value = 150`, `id = idea`, `value = -200`). For Command Power-gated decisions, seed `add_command_power` in the unlock effect/decision so AI isn't starved waiting for daily CP tick.
   - **Custom Autonomy & Civil-War Neutrality (HOI4 `1.20.*`):** Put dynamic flag checks in `can_take_level` (never `allowed`, which is cached at startup), use `always = no` in `ai_overlord_wants_garrison`, and combine `is_puppet = no` with `ai_strategy` `dont_join_wars_with` to keep non-hostile subjects out of internal civil wars cleanly. **Known DLC leak:** vanilla `sea_warlord_subject.txt` (`default = yes`, "No Compromise, No Surrender" KMT icon) can leak onto subjects like `SKP`/`HLS`; override `sea_warlord_subject.txt` and `sea_integrated_warlord_subject.txt` with `allowed = { always = no }`.
   - **Anti-Flanking Rebel Spawns:** Keep the parent country's starting OOB outside future separatist spawn states, and split rebel militias into enough low-battalion divisions (e.g., `BBK`: `12` two-battalion divisions across 7 states) pinned with `prioritize_location` so players cannot walk through empty provinces into instant encirclement.
   - **Custom Scripted GUI / Crisis Icons:** Match vanilla HOI4 1940s aesthetics (beveled shields/stamps/seals, muted brass/steel/olive/crimson/parchment, 1px dark `#0E100F` outline + subtle drop shadow, 4x supersampled LANCZOS downscale to exact `.tga` frame size) instead of flat bright vector circles. Save multi-frame `.tga` bars and status/tier icons (`noOfFrames = N`) as uncompressed 32-bit RGBA with exact `(frame_width * N) × frame_height` dimensions.
   - **Map-Targeted Decisions (`on_map_mode`):** For `state_target = yes` decisions, set `on_map_mode = map_only` to keep the decision list uncluttered, and keep `custom_cost_text` / `*_blocked` compact (e.g. `10 CP, 10 PP`) because HOI4 renders it directly under each map pin.
   - **GUI Hot-Reload Caveat:** Console `reload loc` only refreshes dynamic `[Get...]` / `[?...]` scripted localisation; static `text = "KEY"` labels in `.gui` files are cached at startup and require `reload <file>.gui` or a full game restart.
6. **Localisation:**
   - Write `<TAG>_focus_l_english.yml` and crisis `.yml` files in **English** in `mod/localisation/english/`, and separate **Ukrainian** files (`l_ukrainian:`) in `mod/localisation/ukrainian/` — **both in UTF-8 with BOM (`utf-8-sig`)**.
   - **BOM Preservation:** File-editing tools (`edit_file`) and plain UTF-8 editors strip the BOM on save, causing `Missing UTF8 BOM` errors and raw keys in-game. Always re-apply and verify the `\xef\xbb\xbf` BOM (e.g. via Python `write_text(..., encoding='utf-8-sig')`) after editing any `.yml` file.
   - **Syntax & Brackets:** Keep `\n` escaped on a single line (never a literal newline inside a `.yml` value), and never use literal `[` `]` brackets in localisation text unless calling `[scripted_loc]` or `[?var]` (otherwise HOI4 parses `[TEXT]` as an invalid command and prints blank).

---

## 4. Collaboration Workflow with the User
When the user asks to design or review a country's focus tree:
1. **Critique First:** Point out structural bugs, coordinate collisions, narrative gaps, and balance issues in any existing draft or concept.
2. **Propose Architecture:** Present a clear visual/textual map of branches (Political/Ideological, Economy/Roshen, Foreign Policy/Expansion, Special/Flavor), with suggested costs, mutually exclusive choices, and trade-offs.
3. **Suggest Additions:** Offer 2–3 concrete narrative/mechanical hooks tied to neighboring tags, events, or custom decisions.
4. **Iterate Before Coding:** Confirm the structure and choices with the user before writing final Clausewitz script and localisation, unless the user explicitly asks for immediate implementation.

---

## 5. Vanilla HOI4 Industrial Branch Layout Blueprint (Soviet-Style)

When building or refactoring industrial branches for countries in this mod, model the layout after the **vanilla HOI4 Soviet industrial tree** (ref: `FRU_focus.txt` `x = -12..-4, y = 0..9`):

1. **Two parallel opening focuses** on Row 0 (e.g., Infrastructure + Tooling/Industry), spaced **2 `x`-units** apart.
2. **One central hub** on Row 1 requiring **both** openers (`AND`).
3. **Wide multi-wing fan-out** on Row 2 (2 distinct wings, spaced generously with **at least 2 `x`-units** between every pair of focuses on the same row so titles never overlap):
   - **Left wing (outer rail + choice diamond):** A narrow-gauge/infrastructure rail running alongside a **mutually exclusive Civilian vs. Military** pair, enclosing a **nested resource center** (e.g., steel/coal → side-by-side **Oil Production** and **Synthetic Rubber**), converging back at the bottom into an economic capstone and optional timed bunker/fortification drive.
   - **Right wing (paired chains):** Two parallel specialty tracks (e.g., Resource Management vs. Factory Efficiency) converging into repair/supply depots → munitions arsenal → mutually exclusive production doctrine (**Dispersed vs. Concentrated**) → late-game mutually exclusive choice (**Welfare vs. Total Labor Mobilization**).
4. **Visual cleanliness rules:**
   - Maintain **`>= 2` `x`-units** between any two focuses on the same `y` row (verified by Python script).
   - Keep **3+ `x`-units** of breathing room between the industrial branch and the neighboring political branch.
   - Route dashed (`OR`) lines across empty row gaps rather than directly through neighboring focus columns.
   - Balance every strong industrial bonus with meaningful trade-offs (consumer goods, stability, war support, timed buffs, or 150-day expansion quota missions).
