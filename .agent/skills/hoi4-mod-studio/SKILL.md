---
name: hoi4-mod-studio
description: Architecture, launch workflow, and maintenance guide for the local HOI4 Mod Studio visual editor (focuses, events, decisions, ideas, characters, flags, state map, localisation, and Git auto-sync).
---

# HOI4 Mod Studio — Workspace Skill

**HOI4 Mod Studio** is a local visual web editor for Hearts of Iron IV (`1.20.*`) located in `editor/`, reading and writing directly to `mod/`.

## Launchers & Installer
- **Windows Launcher:** `HOI4_Mod_Studio.bat` — pulls latest Git changes, runs `npm install` (if needed) + `npm run build`, starts `node server/index.js` on `http://localhost:3001`, and opens the browser.
- **Linux Launcher:** `HOI4_Mod_Studio.sh` — same workflow for Linux.
- **Windows One-Click Installer:** `Install_HOI4_Mod_Studio.bat` — installs Git, Node.js LTS, and Python via `winget`, clones `https://github.com/ivan653/My_HOI4_Mod.git` to `%USERPROFILE%\My_HOI4_Mod`, builds `editor/`, and creates a Desktop shortcut.
- **Important `.bat` rule:** Always keep `.bat` files with **CRLF (`\r\n`)** line endings and avoid multi-byte UTF-8 Cyrillic inside `if (...)` blocks (use `goto` labels and ASCII messages).

## Backend (`editor/server/`)
- `index.js` — Express API server on `127.0.0.1:3001` (override via `HOST=0.0.0.0` for LAN) with localhost CORS restriction, serving both `/api/*` and built `editor/dist/`.
- `clausewitz.js` — Clausewitz AST tokenizer, parser, and serializer with line/column diagnostics, `rgb {}`/`hsv {}` color blocks, `\n`/`\t` string escape preservation, and comment-safe key/value parsing.
- `modIndex.js` — Indexes and safely saves (via `resolveModPath` traversal guard + `mtime` cache + `extraChildren`/`categoryProps` preservation) countries, states, characters, ideas, focuses, events, decisions, on_actions, scripted triggers/effects, OOBs, and `.yml` localisation (always written as **UTF-8 with BOM**).
- `assets.js` & `imageCodec.js` — Pure Node.js `.tga` (uncompressed/RLE) and `.dds` (DXT1/DXT3/DXT5/BGRA) to `.png` converter for browser previews, plus pure Node.js PNG → 32-bit uncompressed `.tga` writer with area-average/bilinear resampling for flags (`82x52`, `41x26`, `10x7`) and portraits (`156x210`, `65x67`). Brace-aware `.gfx` scanner + vanilla localisation key cache.
- `assetHelper.py` — Python/Pillow helper used for generating `state_map.png`, `state_id_grid.png`, and `state_centroids.json` from `mod/map/provinces.bmp` and `mod/history/states/*.txt`.
- `gitSync.js` — Git status (with PAT masking), concurrency mutex, setup, pull, sync (`git add mod/ .gitignore`, commit, pull --rebase, push), interactive browser login, and debounced auto-sync on save.
- `hoi4Sync.js` — Cross-platform Paradox `mod/` descriptor sync (`link` or mirroring `copy` mode with stale-file cleanup) and OS-path validation.
- `validator.js` — Checks duplicate IDs, broken focus prerequisites (shared-focus aware), missing `default = yes` focus tree, missing event namespaces, `mobilization_laws` invariants, `custom_cost_text_blocked`, UTF-8 BOM on `.yml`, `buildings.txt` trailing blank lines, `descriptor.mod` `replace_path` sync, and missing localisation (with vanilla filtering + Quick Fix metadata).
- `devTools.js` — HOI4 Live Logs (`error.log`/`game.log`/`exceptions.log`), Cross-Reference `findUsages`, `safeRenameId` (with dry-run), and whitelisted Python `tools/` runner (`simulate_hls_crisis.py`, etc.).

## Frontend (`editor/src/`) & QA
- `components/StudioContext.tsx` & `components/CommandPalette.tsx` & `components/ErrorBoundary.tsx` — Global Toast notifications, accessible Confirm/Prompt dialogs, `Ctrl+K` Command Palette, and per-tab ErrorBoundaries with `React.lazy` code-splitting and persistent tab mounting.
- `components/DevToolsHub.tsx` — HOI4 Live Logs viewer, Find Usages & Safe Rename ID, and Python simulation runner.
- Quality Gate: run `cd editor && npm run check` (`tsc --noEmit && node --test tests/*.test.mjs && vite build`).
- `components/ScriptBuilder.tsx` — Visual block/rule builder for triggers, effects, logic (`AND`/`OR`/`NOT`/`if`), scopes (`ROOT`/`FROM`/`every_owned_state`), and variables, with bidirectional **Code ↔ Visual** toggle.
- `components/FocusEditor.tsx` — Interactive pan/zoom Focus Tree canvas with real GFX icons, reward summary badges, drag-to-move grid, and `prerequisite` / `mutually_exclusive` SVG links.
- `components/EventsEditor.tsx` & `components/DecisionsEditor.tsx` — Visual editors for events, options, decisions, categories, and missions.
- `components/IdeasAndScriptsEditor.tsx` — National spirits (with searchable/sortable `ModifierPickerModal` covering all 651+ HOI4 modifiers), `on_actions`, `scripted_effects`, and `scripted_triggers`.
- `components/CharactersAndFlagsEditor.tsx` & `components/ImageCropperModal.tsx` — Leader/advisor/commander editor, flag manager, and interactive drag/zoom/crop modal for PNG/JPG → `.tga`.
- `components/StateMapExplorer.tsx` — Interactive state map (up to 800% zoom) with hover/selection pins, country filter, and search/sort, usable standalone or as a picker modal from `ScriptBuilder`.
- `components/GitWidget.tsx` — Sidebar Git status, auto-sync toggle, Pull/Sync buttons, and Git setup modal.
