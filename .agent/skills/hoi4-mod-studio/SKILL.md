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
- `index.js` — Express API server on port `3001` serving both `/api/*` and built `editor/dist/`.
- `clausewitz.js` — Clausewitz AST tokenizer, parser, and serializer.
- `modIndex.js` — Indexes countries, states, characters, ideas, focuses, events, decisions, on_actions, scripted triggers/effects, and `.yml` localisation (always written as **UTF-8 with BOM**).
- `assets.js` & `imageCodec.js` — Pure Node.js `.tga` (uncompressed/RLE) and `.dds` (DXT1/DXT3/DXT5/BGRA) to `.png` converter for browser previews, plus pure Node.js PNG → 32-bit uncompressed `.tga` writer for flags (`82x52`, `41x26`, `10x7`) and portraits (`156x210`, `65x67`). Auto-detects vanilla HOI4 Steam paths on Windows and Linux (or `HOI4_PATH` env) to index 21,380+ GFX sprites and 651+ vanilla modifiers (`GET /api/modifiers`).
- `assetHelper.py` — Python/Pillow helper used for generating `state_map.png`, `state_id_grid.png`, and `state_centroids.json` from `mod/map/provinces.bmp` and `mod/history/states/*.txt`.
- `gitSync.js` — Git status, setup (with optional GitHub PAT), pull, sync (`git add mod/ .gitignore`, commit, pull --rebase, push), interactive browser login, and debounced auto-sync on save. Uses `timeout: 25000`, `GIT_TERMINAL_PROMPT: '0'`, and `GCM_INTERACTIVE: 'never'` for background syncs so Windows never hangs.
- `validator.js` — Checks duplicate IDs, broken focus prerequisites, missing `default = yes` focus tree (prevents HOI4 1.20 `SIGSEGV`), missing event namespaces, and missing localisation.

## Frontend (`editor/src/`)
- `components/ScriptBuilder.tsx` — Visual block/rule builder for triggers, effects, logic (`AND`/`OR`/`NOT`/`if`), scopes (`ROOT`/`FROM`/`every_owned_state`), and variables, with bidirectional **Code ↔ Visual** toggle.
- `components/FocusEditor.tsx` — Interactive pan/zoom Focus Tree canvas with real GFX icons, reward summary badges, drag-to-move grid, and `prerequisite` / `mutually_exclusive` SVG links.
- `components/EventsEditor.tsx` & `components/DecisionsEditor.tsx` — Visual editors for events, options, decisions, categories, and missions.
- `components/IdeasAndScriptsEditor.tsx` — National spirits (with searchable/sortable `ModifierPickerModal` covering all 651+ HOI4 modifiers), `on_actions`, `scripted_effects`, and `scripted_triggers`.
- `components/CharactersAndFlagsEditor.tsx` & `components/ImageCropperModal.tsx` — Leader/advisor/commander editor, flag manager, and interactive drag/zoom/crop modal for PNG/JPG → `.tga`.
- `components/StateMapExplorer.tsx` — Interactive state map (up to 800% zoom) with hover/selection pins, country filter, and search/sort, usable standalone or as a picker modal from `ScriptBuilder`.
- `components/GitWidget.tsx` — Sidebar Git status, auto-sync toggle, Pull/Sync buttons, and Git setup modal.
