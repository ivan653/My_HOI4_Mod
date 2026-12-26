---
trigger: always_on
---

# Proactive Skill Maintenance Rule

Whenever significant technical changes, new algorithms, engine invariants, debugging discoveries, or workflow fixes occur in a conversation (for example: map/river/province generation updates, new scripts in `tools/`, HOI4 1.20 crash fixes, economy/focus/portrait conventions, or Mod Studio changes):

1. **Always Proactively Propose Skill Updates:** At the end of the task (or right after the fix is verified), **always** proactively propose adding or updating the relevant `.agent/skills/*/SKILL.md` file(s) — or ask the user for confirmation if the change is architectural — without waiting for the user to remind you.
2. **Keep Entry Points Synced:** Whenever a new or improved script is added (e.g., `generate_real_rivers.py`, `update_map_from_countries_new.py`), explicitly document in the skill:
   - Which script is the canonical entry point and when to use it;
   - Any hardcoded constants or parameters that must stay synced when the map/project scales (e.g. `W`, `H`, `RX0..RY1`, `LON/LAT`, `.osm.geojson`);
   - Any legacy scripts/functions that must NOT be used as the final output.
3. **Never Leave Undocumented Pitfalls:** If a bug, crash (`SIGSEGV`/`SIGFPE`/`MAP_ERROR`), or false-positive test flag (e.g., `-hands_off`) was encountered and solved, record both the symptom and the exact fix/rule in the relevant skill.
