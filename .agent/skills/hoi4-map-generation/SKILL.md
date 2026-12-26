---
name: hoi4-map-generation
description: Generate and validate custom Hearts of Iron IV (1.20+) maps from OpenStreetMap GeoJSON data, including biome-pure river-bounded provinces, density ratios, railways, buildings, and localisation.
---

# HOI4 Custom Map Generation Skill

Use this skill when generating, updating, or debugging custom Hearts of Iron IV (`1.20.*`) maps from OpenStreetMap GeoJSON (`.osm.geojson`) or procedural geometry.

## Core Pipeline (`tools/generate_geojson_map.py`)

1. **Map Dimensions & Projection**
   - Use dimensions that are multiples of 256 (e.g., `2048x1024` for regional maps; `terrain/` DDS colormaps at half-resolution `1024x512`; `trees.bmp` at `600x300`).
   - Map `(lon, lat)` linearly from the GeoJSON bounding box into an interior land rectangle surrounded by 4 sea provinces (`1..4`).

2. **Cohesive Biomes & Admin-Aware Settlements**
   - **Urban (`terrain=13`, `cities=13`):** Rasterize `landuse=residential/industrial/commercial/retail` with gentle `MaxFilter(3)` → `MinFilter(3)` (plus tight building fallback outside forests) and speck threshold `25 px` so narrow linear villages stay intact.
   - **Admin Boundaries:** Rasterize `place=town/village` & `boundary=administrative` polygons into `settlement_admin_grid` so urban provinces and settlement states respect real village borders without bleeding into neighboring towns.
   - **Forest (`terrain=1`, `trees=4/7`):** Rasterize `natural=wood` + `landuse=forest`, apply `MaxFilter(5)` → `MinFilter(5)` to fill micro-gaps.
   - **Water / Lakes (`terrain=14`):** Rasterize `natural=water` + `water=lake/pond/reservoir/basin`; promote large interior lakes (`>= 250 px`) to dedicated `lake` provinces.
   - **Plains (`terrain=0`) & Marsh (`terrain=9`):** Remaining land and wetlands.

3. **Rivers (`rivers.bmp`) — Real Hydrography & Vanilla Junction Rules (`tools/generate_real_rivers.py`)**
   - Mark outer sea and all real lake provinces (from `provinces.bmp` / `definition.csv`, `ptype in ("sea", "lake")`) as `254` (water) in `rivers.bmp`.
   - Use **exact Liang-Barsky segment-rectangle clipping** against `[RX0, RX1-1] x [RY0, RY1-1]` (never drop out-of-bounds vertices, which creates straight chords and loses border-entering rivers), preserve OSM meanders (`min_step = 1.5 px`), split rivers cleanly when crossing lakes (`254`), and bridge short culvert/pond gaps using **DEM-guided downhill Dijkstra** (`tools/dem_cache.npy`) — never straight 90° connectors.
   - **CRITICAL Vanilla HOI4 Junction Rule:** Every connected river system (main trunk + all tributaries) must have **EXACTLY ONE** green source (`0`, at the main trunk headwater). **NEVER** place a green `0` on a tributary that merges via a red flow-in pixel (`1`) — tributaries must start with a normal blue pixel (`3`) and end with `1` orthogonally adjacent to the main river (`deg == 2`, zero adjacent `0/1/2/254`, zero 2×2 blocks). Putting `0` on a tributary causes HOI4 to trace it from `0` and cut it off with a visible gap before the main river!
   - Assign width indices (`3..6`) by real basin hierarchy (e.g. Vorona `4→5→6`, major tributaries `3→4→5`, small streams `3`).

4. **Vanilla-HOI4-Style Province Placement (`tools/update_map_from_countries_new.py`)**
   - Follow this strict priority hierarchy when placing provinces inside `countries_map_new.png` states:
     1. **Adequate vanilla shape & size:** Compact hexagonal-like polygons (`median neighbor degree ~6`, `p10 ~145 px`, `median ~260 px`, `max ~450 px`), `width <= 40 px`, `height <= 40 px`, `ratio <= 3:1`, zero tiny `< 20 px` slivers, zero protruding thin fingers, zero 45° diagonal ribbons.
     2. **Strict river separation:** Partition each state along `rivers.bmp <= 11` (`MIN_BANK_SLIVER_PX = 20`) so rivers run cleanly along province borders without provinces straddling both banks.
     3. **Soft biome correspondence:** Inside each `(state, river-bounded bank)`, run **biome-weighted Lloyd-relaxed Centroidal Voronoi Tessellation (CVT)** (`8` iterations, corner-first 2D-jittered seeding to prevent symmetric vertical/horizontal stripes, `0.76×` distance / `0.58×` `dist²` affinity in the final 3 passes so borders naturally snap onto smooth forest/urban edges without creating fingers or C-shapes), followed by 2 passes of 3×3 majority smoothing and **2D PCA principal-axis bisection** (`L1 > 38` or `L1/L2 > 2.6`) to cleanly cut 45° diagonal ribbons perpendicular to their long axis. Assign terrain by majority biome (`urban` if `>= 35%`, `forest` if `>= 45%`, else `plains`).
   - **Geographic Remapping on Full Province Regeneration:** Whenever land province IDs are regenerated from scratch, snapshot `old_pgrid` and `old_state_grid` **before** overwriting `provinces.bmp` to geographically remap:
     - `provinces = { ... }` in existing `history/states/*.txt` (keeps exact state IDs, names, capitals, and populations when `apply_states_from_countries_map.py` runs)
     - `victory_points` in `history/states/*.txt` AND `VICTORY_POINTS_<pid>` keys in `localisation/**/*.yml`
     - `map/supply_nodes.txt`, `map/railways.txt` (+ `update_railways_connectivity`), and `history/units/*_1936.txt` (`location`).

5. **HOI4 1.20 Crash & Map-Load-Failure Prevention Invariants**
   - **Zero Black `(0, 0, 0)` Pixels in `provinces.bmp`:** Even a single unfilled `(0, 0, 0)` pixel (e.g., an unfilled 1px river pixel) causes HOI4 to auto-create `N+1;0;0;0;land;false;unknown;0` in `definition.csv.fixed.csv`, log `prov N+1 has no continent`, and abort with `Failed to load the map`. Always fill all `pgrid == 0` pixels and `assert not np.any(pgrid == 0)`.
   - **No Trailing Newline in `definition.csv` or `buildings.txt`:** Match vanilla HOI4's exact EOF format, keep `definition.csv` IDs strictly contiguous `0..max_pid` with zero 0-pixel land provinces, and run `center_x` nudging + 4-way X-crossing cleanup **before** pruning & compacting PIDs (in post-apply X-crossing cleanup, only overwrite corners of provinces with `> 5 px`).
   - **Unique `center_x`:** Adjacent provinces must never share identical bounding-box `center_x` (prevents `SIGFPE` divide-by-zero in `ThreadedPostPostRead`).
   - **Indexed BMP Headers:** Zero out `biClrUsed` and `biClrImportant` (bytes `46..54`) in `rivers.bmp`, `terrain.bmp`, `cities.bmp`, and `trees.bmp`.
   - **Coastal Ports (`buildings.txt`):** Every `coastal = true` land province must have a `naval_base_spawn` entry pointing to an adjacent sea province. Every state must have `industrial_complex`, `arms_factory`, `air_base`, and `rocket_site_spawn` at guaranteed interior pixels, with **no trailing newline**.
   - **States & Subdivisions:** Subdivide large towns/cities into directional/functional states (e.g., `Otyniia Center`, `Railway`, `North`, `South`, `West`, `East`), partition `Fields`/`Forest` cleanly, and split any disconnected islands so **0 enclave states** exist.
   - **Dynamic Tags (`D01`–`D75`):** When using `replace_path="common/country_tags"` and `replace_path="common/countries"`, always include `zz_dynamic_countries.txt` (`dynamic_tags = yes`) and `D01.txt`–`D75.txt` — otherwise peace conferences crash (`not enough dynamic tags` → `SIGSEGV`).
   - **Railways & Supply:** Trace `railways.txt` through the land province adjacency graph along `railway=rail`, and place `supply_nodes.txt` at key stations.
   - **Localisation & Descriptors:** Put `STATE_*`, `VICTORY_POINTS_*`, `STRATEGICREGION_*`, `SUPPLYAREA_*` in `localisation/english/replace/` (UTF-8 with BOM). Keep `replace_path` (including `common/ai_faction_theaters`) synced in both `mod/descriptor.mod` and `<Paradox User Data>/mod/*.mod`, and provide `tutorial/tutorial.txt` (`tutorial = {}`) + `default = yes` generic focus tree.
   - **No Post-Hoc `R|r` River Re-Centering:** Never run a post-hoc river-pixel re-centering pass on `provinces.bmp` after `center_x`, `coastal`, `buildings.txt`, `railways.txt`, and `unitstacks.txt` are built — reassigning river pixels shifts bounding boxes and breaks `center_x` uniqueness, coastal ports, and 4-connectivity, causing `SIGSEGV` on campaign launch.
   - **Loading Speed Note:** Editing `provinces.bmp` invalidates `definition.csv.cache` and `naval_dist.cache` (first launch after edits is slower); keeping total provinces compact (~3,800–4,200 with smooth borders) avoids slow `Creating Borders` / precalculation times.

6. **Verification & Rollback**
   - Always test with `DISPLAY=:0 "/home/ivan/.local/share/Steam/steamapps/common/Hearts of Iron IV/hoi4" -gdpr-compliant -start_tag=HLS` (or `-debug`) and confirm `0` `MAP_ERROR` entries in `logs/error.log` plus `Launching SINGLEPLAYER-game` → `End RestoreDeviceObjects` in `logs/game.log`.
   - **Do NOT pass `-hands_off`** when testing campaign startup in this mod — `-hands_off` triggers a false-positive `SIGSEGV` at `Session change` even on clean, working commits.
   - **Check `git log -n 5` before reverting:** Mod Studio auto-sync can advance `HEAD` with intermediate commits; verify the exact target commit hash before running `git archive <commit> mod/ | tar -x`.

7. **Updating States & Lakes from an Edited `countries_map.png`**
   - **State Borders (`tools/apply_states_from_countries_map.py`):** Changing borders/owners in `countries_map.png` requires rebuilding `mod/history/states/` (contiguous IDs `1..N` covering all land provinces, keeping `victory_points` attached to their province's new state, and preserving capital/uprising IDs), plus remapping `map/supplyareas/`, `events/HLS_uprisings.txt`, `history/countries/*.txt` (`capital`), and `history/units/*_1936.txt` (ensure division spawn `location`s belong to the owning country).
   - **Buildings (`map/buildings.txt`):** Whenever states are split/merged/renumbered, regenerate `industrial_complex`, `arms_factory`, `air_base`, and `rocket_site_spawn` for **all** `1..N` states at a **strictly interior** pixel of each state (never raw `mean()`, which can fall outside C-shaped states), AND regenerate all `coastal = true` `naval_base_spawn` entries with updated `state_id`s (missing ports cause `SIGSEGV` at `1936.01.01.12`).
   - **Carving Lakes & Merging Enclaves (`tools/apply_lakes_and_enclaves.py`):** Painting `(212, 235, 255)` on `countries_map.png` does not make water in-game; carve new lakes into `provinces.bmp`, `definition.csv` (`lake;false;lakes;1`), `heightmap.bmp` (`85`), `terrain.bmp` (`14`, zeroing `biClrUsed`), `strategicregions/1-Prykarpattia.txt`, and remove them from states and `unitstacks.txt`. Reassign any split land-province slivers to keep every province 4-connected, and resolve any `center_x` collisions between adjacent provinces.

8. **3D Roads & Ambient Objects (`tools/build_3d_roads_test.py`)**
   - **Static `.mesh` Invariants:** Omit `skin` and `skeleton` on static `ambient_object` meshes (otherwise GPU instancing stretches vertices to the corner of the screen). Use CCW outward winding (`+Y` normal for horizontal surfaces) and set `*_specular.dds` to `(0, 0, 0, 0)` (zero RGB and zero alpha gloss) for matte asphalt/gravel.
   - **`ambient_object.txt` Coordinates & Rotation:** `position` `Y` is absolute (`heightmap * 0.1`, NOT auto-snapped to terrain); sample `heightmap.bmp` along the entire segment (`max_h * 0.1 + 0.04`) with slope-aware adaptive length splitting (`L1/L2/L5/L10/L15`) and a deep skirt (`y_bot = -0.35`). `rotation = { pitch yaw roll }` is in **degrees**, CCW around `+Y` (`yaw_deg = -math.degrees(math.atan2(dx, -dy))`).
   - **Clearing Procedural City Buildings (`map/cities.txt` + `cities.bmp`):** In vanilla `map/cities.txt`, `color_index = 0` is a low-density hut group, NOT empty. To clear buildings from road corridors using index `0` in `cities.bmp`, override `mod/map/cities.txt` keeping only `color_index = 15`.
