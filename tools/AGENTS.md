# `tools/` — Canonical vs. Legacy Scripts Manifest

Always check this manifest before running or modifying scripts in `tools/`. Load `.agent/skills/hoi4-map-generation/SKILL.md` for full map pipeline details.

## Shared Constants (Must Stay Synced)
Canonical expanded map constants live in `tools/generate_geojson_map.py`:
- `W=3072, H=2048`, `RX0=546, RY0=236, RX1=2526, RY1=1812`
- `LON=[24.515..25.105]`, `LAT=[48.490..48.802]`
- GeoJSON: `planet_24.515,48.490_25.105,48.802.osm.geojson`
- Downstream scripts must dynamically import these constants — never hardcode legacy `2048×1024` bounds.

## Canonical Active Scripts
- **Validation & MCP:**
  - `tools/validate_mod.py` — Deterministic mod verifier (UTF-8 BOM, braces, `_manpower.txt`, `custom_cost_text`, BMP headers, `replace_path` sync, `buildings.txt`).
  - `tools/hoi4_mcp_server.py` — Local stdio MCP server for HOI4 lookups and log inspection.
- **Map Generation & Rebuild (`3072×2048`):**
  - `tools/generate_geojson_map.py` — Core projection, biomes, and base constants.
  - `tools/generate_real_rivers.py` — Real OSM hydrography + vanilla HOI4 junction rules (run **before** `rebuild_expanded_map.py`).
  - `tools/rebuild_expanded_map.py` — Canonical full map rebuild (Prut lake barrier, states, Lloyd-Voronoi provinces, buildings, strategic regions, supply areas, localisation).
  - `tools/rebuild_railways_from_osm.py` — Loop-free OSM railway & supply node tracing.
  - `tools/fetch_heightmap.py` — DEM heightmap fetching and `dem_cache.npy` generation.
  - `tools/upgrade_map_visuals.py` — Terrain colormaps (`1536×1024` DDS) and visual upgrades.
  - `tools/resync_3d_heights.py` — Resync baked 3D object heights to `heightmap.bmp`.
  - `tools/apply_countries_from_expanded_psd.py` / `tools/update_countries_roads_map_expanded_psd.py` — Expanded PSD country/road sync.
  - `tools/update_map_from_countries_new.py` — Contains `generate_vanilla_provinces` and province placement utilities.
  - `tools/seamless_outer_states.py` — Organic river-bounded outer macro-state dissolution.
- **Assets & Portraits:**
  - `tools/create_hoi4_portrait.py` — Portrait conversion to `156×210` RGBA DDS.
- **Balance Simulations & In-Engine Scenario Runner:**
  - `tools/simulate_hls_crisis.py` — Discrete-time Holoskiv crisis Monte Carlo simulation.
  - `tools/scenario_runner/runner.py` — Automated zero-touch HOI4 `1.20.*` test harness (`submod_builder.py`, `parse_telemetry.py`, `x11_input.py`, `scenarios/*.json`, unit tests in `test_scenario_runner.py`). Launches via `SDL_VIDEODRIVER=x11` (never `-hands_off` or `-human_ai`), auto-unpauses/sets speed 5, captures `PRK_TEL|` telemetry, and restores `dlc_load.json`.

## Legacy / One-Off Scripts (Do NOT Use as Final Map Output)
- `tools/generate_demo_map.py` — Early Stage 1 MVP demo generator.
- `tools/apply_countries_map.py`, `tools/apply_states_from_countries_map.py`, `tools/generate_states_map.py`, `tools/generate_merged_states_map.py` — Pre-expansion `2048×1024` pipeline.
- `tools/build_3d_roads_test.py`, `tools/add_otyniia_roads.py`, `tools/preview_otyniia_vps.py` — Targeted Otyniia prototypes.
