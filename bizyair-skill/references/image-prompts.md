# Still image prompt craft guide

Open this before a generation card (`modelzoo.md`, `apps.md`, `batch.md`) when drafting prompts for still images, image editing, or multi-reference compositing. Apply only the guidance below that fits the user's request and keep prompts natural. For video or standalone audio prompts, read `video-prompts.md`.

## Prompt applicability

- The candidate says "no prompt needed" (`prompt_required: false` in JSON, such as a dedicated background or watermark remover): skip the prompt.
- The user gave a detailed prompt or asked to keep their wording: use it word for word.
- The request is short (a few words with little visual detail): expand it using the rules below without changing the user's subject or theme.

## Core principles

1. **Write coherent visual briefs over tag lists.** Modern image models follow clear physical descriptions far better than comma-separated quality tags. Write scene descriptions in natural English unless the model and requested text language work better in the user's language (for example Chinese typography on multilingual models).
2. **Match prompt density to required precision.** Use lean open prompts for atmospheric painting, stylized illustration, and visual exploration so the model retains creative breadth. Write detailed structured prompts for posters, exact typography, multi-panel comics, diagrams, packaging, candid realism, and multi-reference edits.
3. **Anchor medium, light, and color mood up front.** State the visual medium, light source, brightness key, and overall color mood early in the prompt so they match the user's intent. When the request leaves lighting open, natural daylight, soft open shade, or clean studio light are reliable starting points.
4. **Keep one coherent physical world.** Light direction, color temperature, shadow softness, wardrobe, and backdrop must obey the same physical environment. Avoid contradictory adjectives (`harsh noon sunlight` mixed with `cozy dark studio`) or mixed visual styles.
5. **Describe what should appear and keep `negative_prompt` separate.** State directly what fills open areas, margins, and negative space (`clean solid cream upper margin`, `plain matte backdrop`). Stacking negative phrases inside the positive prompt can activate unwanted tokens. Fill `negative_prompt` only when the endpoint exposes that parameter, put exclusions only in `negative_prompt`, and never duplicate the same exclusions inside the positive `prompt`. When no separate `negative_prompt` field exists, limit positive-prompt exclusions strictly to unwanted overlays such as `no logos`, `no extra text`, and `no watermarks`.

## Prompt structures

Choose the structure that fits the complexity and reuse needs of the piece before drafting.

### Open atmospheric brief

Use a short, direct paragraph stating subject, artistic medium, lighting, and mood when expressive invention matters more than rigid layout control.

### Five-pillar scene paragraph

Use one flowing paragraph for standard single-subject stills covering five visible elements in order: visual medium and deliverable, subject and physical action, setting with foreground and background depth, framing and canvas placement, and lighting paired with color and surface texture.

### Sectioned brief

Use clean plain-text labeled sections (such as Subject, Layout, Lighting, and Typography) for multi-zone posters, strict typography, or cohesive multi-image series where fixed camera and lighting lines stay identical across runs while subject and setting change. Avoid raw JSON inside prompts, which can cause quoting errors or render keys as visible text.

## Scenario controls

Apply only the subsection matching the current concept so rules from one medium never bleed into another.

### Photorealistic photography and natural portraits

- **Drop legacy quality buzzwords.** Omit `masterpiece`, `best quality`, `8k`, `ultra-detailed`, `flawless skin`, `perfect symmetry`, `Unreal Engine`, and `airbrushed`, which pull modern models toward waxy skin, over-sharpened halos, or synthetic HDR retouching.
- **Use camera-visible texture when realism is wanted.** For candid or documentary portraits, replace vague realism labels with concrete surface texture such as skin pores, fine vellus hair, stray flyaway hairs, natural skin sheen, fabric weave and creases, glass smudges, or cold condensation droplets. Keep skin and lighting clean when the user asks for a polished commercial or studio portrait.
- **Calibrate capture device and light honesty.** Match everyday candid shots with smartphone optics, companion eye-level perspective, natural indoor or overcast light, and subtle shadow sensor grain. Match editorial portraits with analog film formats, film stock grain, and directional window falloff. Use clean softbox optics for commercial or studio portraits.
- **Define body bounds, gaze, and natural contact.** State full-body visibility when feet belong in frame, note gaze direction when it matters, and describe held objects naturally without over-detailing finger mechanics.
- **Account for every light source.** Explain how scene light lands across skin, hair, clothing, and background so subjects sit inside the environment, and name the main light source in dim scenes. Put unwanted style defaults (such as `airbrushed skin`, `HDR`, `CGI sheen`, `ring light`, or `stock-photo posing`) in `negative_prompt` only when the endpoint exposes that parameter; otherwise guide the look affirmatively through concrete lighting and texture.

### Illustration, painting, and handcrafted mediums

- **Lead with tangible material craft.** Name the exact medium or visual style at the opening and pair it with physical surface traits such as paper grain, impasto brushwork, cut-paper cast shadows, or print ink texture.
- **Keep photographic optics out.** Omit camera sensor and skin-pore language so the model stays faithful to the artistic medium.

### Posters, typography, comics, and data visuals

- **Lock split-canvas geometry and clean joins.** State exact canvas ratios, zone proportions, and clean borders without unintended frames, tape, or mockup edges.
- **Quote exact lettering in the requested language.** Keep every required word in the user's requested language inside quotation marks, specify its typographic role, placement, and occurrence count, describe surface curvature when text sits on 3D packaging or creased materials, and close with `no extra text` and `no unrelated logos` (or put those exclusions in `negative_prompt` when exposed).
- **Use color names first and HEX codes selectively.** Pair concrete color names with material finishes; add exact HEX codes only when strict brand matching is needed on design-capable endpoints.
- **Script structured multi-part formats explicitly.** Break multi-panel comics into one concrete visual beat and spatial progression per panel. Write infographics, diagrams, and interface previews as finished shipped artifacts with exact quoted labels, clear hierarchy, and ample white space.

### Reference compositing, edits, and transparent cutouts

- **Assign one boundary per reference input.** Check `modelzoo-detail` for the endpoint's required reference syntax (such as `<Picture 1>`, `<Picture 2>` where supported) and state each uploaded image's exact role (identity, clothing, prop, or setting) so stray backgrounds and color casts stay isolated.
- **Separate changes from invariants.** Name the single requested edit at the start and close with an explicit preservation sentence locking untouched elements (for example, preserve the subject's facial identity, hair, posture, scene background, lighting, and camera angle; replace only the jacket with the garment from the second reference image).
- **Branch cleanly from the sharpest master.** When the user asks for iterative edits, change one variable per pass from the cleanest approved base image to prevent cumulative softening (remember each pass is a new paid run subject to `SKILL.md` approval rules).
- **Handle transparent cutouts by capability.** To remove the background from an existing image, use a dedicated background-remover endpoint (`prompt_required: false`, `modelzoo.md`). For text-to-image, prompt `isolated on a transparent background, crisp edges` only on endpoints whose live description explicitly supports transparent RGBA or layered output (`model-selection.md`). On standard RGB models, generate on a clean solid backdrop and offer a follow-up background-removal step if the user wants transparency.

## Visual lexicon

These are common starting points; add any concrete photography or lighting term that fits the scene. Treat camera specs as visual appearance cues guiding perspective, depth, and surface rendering.

### Framing and angle

`extreme close-up`, `medium waist-up portrait`, `full body visible, feet included`, `three-quarter full-body shot`, `wide architectural view`, `overhead flat-lay`, `isometric three-quarter view`, `low-angle perspective`, `eye-level candid companion framing`, `subject placed on the left third`

### Bright daylight lighting

`crisp morning sunlight`, `soft overcast open-shade daylight`, `bright north-facing window daylight with soft side falloff`

### Studio and commercial lighting

`high-key seamless white softbox lighting`, `clean overhead studio diffuser with crisp soft shadows`

### Intentional atmospheric and night lighting

`low-angle golden hour rim light`, `practical warm 3200K lamp glow at dusk`, `direct on-camera flash in dim room with crisp wall shadow`, `cool neon street reflections`

### Photographic lens feel

- **Portraits.** `85mm lens at f/2.0, shallow depth of field, soft background bokeh`
- **Candid smartphone and street.** `24mm smartphone main lens`, `35mm lens at f/2.8, natural environmental perspective`
- **Architecture and landscapes.** `24mm wide-angle lens at f/11, sharp front-to-back focus`
- **Products and textures.** `100mm macro lens at f/8, crisp edge-to-edge surface detail`
