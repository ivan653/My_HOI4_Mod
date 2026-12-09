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

3. **Rivers (`rivers.bmp`) Before Provinces**
   - Mark only outer sea and real large lakes (`>= 250 px`) as `254` (water) in `rivers.bmp` so tiny ponds do not chop streams.
   - Stitch `waterway=river/stream/canal/drain` polylines, preserve OSM upstream → downstream orientation (reverse only if needed), self-shortcut tiny loops, and run multi-pass tributary stitching into strictly **4-connected 1px paths** with **zero 2×2 blocks**.
   - Every river must start with index `0` (green source) and end adjacent to `254` (water) or merge into an existing river with index `1` (red).

4. **Biome-Pure, River-Bounded Provinces**
   - Partition each biome (`urban`, `forest`, `plains`) separately using `rivers_arr <= 11` as a strict barrier so no province crosses a river or mixes biomes.
   - Maintain target density ratio **`1.0` (urban) : `0.75` (plains) : `0.50` (forest)** (e.g., `A_URBAN = 200 px`, `A_PLAINS = 266.7 px`, `A_FOREST = 400 px`).
   - Use farthest-point seeding + multi-source BFS (or vectorized nearest-seed for large components), then resolve all X-crossings and absorb any disconnected fragments so every province is a single 4-connected component.

5. **HOI4 1.20 Crash-Prevention Invariants**
   - **Unique `center_x`:** Adjacent provinces must never share identical bounding-box `center_x` (prevents `SIGFPE` divide-by-zero in `ThreadedPostPostRead`).
   - **Indexed BMP Headers:** Zero out `biClrUsed` and `biClrImportant` (bytes `46..54`) in `rivers.bmp`, `terrain.bmp`, `cities.bmp`, and `trees.bmp`.
   - **Coastal Ports (`buildings.txt`):** Every `coastal = true` land province must have a `naval_base_spawn` entry pointing to an adjacent sea province. Every state must have `industrial_complex`, `arms_factory`, `air_base`, and `rocket_site_spawn` at guaranteed interior pixels, with **no trailing newline**.
   - **States & Subdivisions:** Subdivide large towns/cities into directional/functional states (e.g., `Otyniia Center`, `Railway`, `North`, `South`, `West`, `East`), partition `Fields`/`Forest` via farthest-point seeding + multi-source BFS (`~7–8` provs/state), and split any disconnected islands so **0 enclave states** exist.
   - **Dynamic Tags (`D01`–`D75`):** When using `replace_path="common/country_tags"` and `replace_path="common/countries"`, always include `zz_dynamic_countries.txt` (`dynamic_tags = yes`) and `D01.txt`–`D75.txt` — otherwise peace conferences crash (`not enough dynamic tags` → `SIGSEGV`).
   - **Railways & Supply:** Trace `railways.txt` through the land province adjacency graph along `railway=rail`, and place `supply_nodes.txt` at key stations.
   - **Localisation & Descriptors:** Put `STATE_*`, `VICTORY_POINTS_*`, `STRATEGICREGION_*`, `SUPPLYAREA_*` in `localisation/english/replace/` (UTF-8 with BOM). Keep `replace_path` (including `common/ai_faction_theaters`) synced in both `mod/descriptor.mod` and `<Paradox User Data>/mod/*.mod`, and provide `tutorial/tutorial.txt` (`tutorial = {}`) + `default = yes` generic focus tree.

6. **Verification**
   - Always test with `run_hoi4 -gdpr-compliant -debug` and confirm `0` `MAP_ERROR` entries in `logs/error.log`.

7. **Updating States & Lakes from an Edited `countries_map.png`**
   - **State Borders (`tools/apply_states_from_countries_map.py`):** Changing borders/owners in `countries_map.png` requires rebuilding `mod/history/states/` (contiguous IDs `1..N` covering all land provinces, keeping `victory_points` attached to their province's new state, and preserving capital/uprising IDs), plus remapping `map/supplyareas/`, `events/HLS_uprisings.txt`, `history/countries/*.txt` (`capital`), and `history/units/*_1936.txt` (ensure division spawn `location`s belong to the owning country).
   - **Buildings (`map/buildings.txt`):** Whenever states are split/merged/renumbered, regenerate `industrial_complex`, `arms_factory`, `air_base`, and `rocket_site_spawn` for **all** `1..N` states at a **strictly interior** pixel of each state (never raw `mean()`, which can fall outside C-shaped states), AND regenerate all `coastal = true` `naval_base_spawn` entries with updated `state_id`s (missing ports cause `SIGSEGV` at `1936.01.01.12`).
   - **Carving Lakes & Merging Enclaves (`tools/apply_lakes_and_enclaves.py`):** Painting `(212, 235, 255)` on `countries_map.png` does not make water in-game; carve new lakes into `provinces.bmp`, `definition.csv` (`lake;false;lakes;1`), `heightmap.bmp` (`85`), `terrain.bmp` (`14`, zeroing `biClrUsed`), `strategicregions/1-Prykarpattia.txt`, and remove them from states and `unitstacks.txt`. Reassign any split land-province slivers to keep every province 4-connected, and resolve any `center_x` collisions between adjacent provinces.

8. **3D Roads & Ambient Objects (`tools/build_3d_roads_test.py`)**
   - **Static `.mesh` Invariants:** Omit `skin` and `skeleton` on static `ambient_object` meshes (otherwise GPU instancing stretches vertices to the corner of the screen). Use CCW outward winding (`+Y` normal for horizontal surfaces) and set `*_specular.dds` to `(0, 0, 0, 0)` (zero RGB and zero alpha gloss) for matte asphalt/gravel.
   - **`ambient_object.txt` Coordinates & Rotation:** `position` `Y` is absolute (`heightmap * 0.1`, NOT auto-snapped to terrain); sample `heightmap.bmp` along the entire segment (`max_h * 0.1 + 0.04`) with slope-aware adaptive length splitting (`L1/L2/L5/L10/L15`) and a deep skirt (`y_bot = -0.35`). `rotation = { pitch yaw roll }` is in **degrees**, CCW around `+Y` (`yaw_deg = -math.degrees(math.atan2(dx, -dy))`).
   - **Clearing Procedural City Buildings (`map/cities.txt` + `cities.bmp`):** In vanilla `map/cities.txt`, `color_index = 0` is a low-density hut group, NOT empty. To clear buildings from road corridors using index `0` in `cities.bmp`, override `mod/map/cities.txt` keeping only `color_index = 15`.
