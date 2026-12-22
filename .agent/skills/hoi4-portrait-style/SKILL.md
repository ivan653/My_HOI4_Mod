---
name: hoi4-portrait-style
description: Generate, convert, register, and wire vanilla Hearts of Iron IV style leader and general portraits (tight close-up bust, smooth semi-realistic digital painting, plain light grey-beige studio backdrop, 156x210 RGBA DDS).
---

# HOI4 Vanilla Portrait Style — Workspace Skill

Use this skill whenever generating or updating **leader** or **general** portraits for countries in **My HOI4 Mod (Prykarpattia)**.

## 1. Visual Style (Official Vanilla HOI4)
Always generate portraits matching the classic **official Hearts of Iron IV** style:
- **Framing:** Tight close-up **head-and-shoulders bust** (head fills ~65–70% of the vertical height).
- **Rendering:** **Smooth, crisp, semi-realistic digital painting** with fine skin texture, clean edges, and natural shading — **never** loose/muddy oil brushstrokes.
- **Lighting:** Soft directional front-left studio lighting with subtle rim highlight.
- **Background:** **Plain mottled light grey-beige gradient studio backdrop** (NO forest trees, NO buildings, NO busy scenery, NO text, NO watermarks).
- **Uniforms:** Period-accurate 1930s–1940s military tunics / collars with subtle faction-appropriate tabs, straps, or insignia.

## 2. Prompt Template (for `image-generator`)
```text
Generate a vertical 3:4 portrait in the EXACT official vanilla Hearts of Iron IV leader/general portrait style: tight close-up head-and-shoulders bust, smooth high-detail semi-realistic digital painting (crisp skin texture, clean edges, NOT loose brushstrokes), soft directional front-left studio lighting, set against a PLAIN mottled light grey-beige gradient studio backdrop (NO trees, NO scenery, NO background objects). Subject: <NAME>, <AGE/ROLE/GENDER/APPEARANCE>, wearing <UNIFORM/COLLAR/STRAP DETAILS>. No text, no watermark.
```

## 3. Technical Format & Wiring Checklist
1. **Convert to DDS:** `156×210` pixels, `RGBA`, using `ImageOps.fit(..., (156, 210), method=Image.Resampling.LANCZOS, centering=(0.5, 0.35))`.
2. **File Path:** `mod/gfx/leaders/<TAG>/portrait_<TAG>_<character_id>.dds`.
3. **Register Sprite:** Add `GFX_portrait_<TAG>_<character_id>` in `mod/interface/mod_portraits.gfx`.
4. **Assign Character:** Reference `large = GFX_portrait_<TAG>_<character_id>` inside `mod/common/characters/<TAG>.txt`.
5. **Recruit in History:** Ensure `recruit_character = <TAG>_<character_id>` is in `mod/history/countries/<TAG>*.txt`.
6. **Localisation:** Save `mod/localisation/english/<TAG>_characters_l_english.yml` in **UTF-8 with BOM (`utf-8-sig`)**.
