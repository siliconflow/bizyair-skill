# Video and audio prompt craft guide

Open this before a generation card (`modelzoo.md`, `apps.md`, `batch.md`) when drafting prompts for text-to-video, image-to-video, multi-reference video, or standalone audio (speech and sound effects). Treat a video prompt as a concise physical shooting brief, and apply only the guidance below that fits the user's request and the chosen endpoint's capabilities. For still image and image-editing prompts, read `image-prompts.md`.

## Prompt applicability

- The candidate says "no prompt needed" (`prompt_required: false` in JSON): skip the prompt.
- The user gave a detailed prompt or asked to keep their wording: use it word for word.
- The request is short (a few words with little visual or motion detail): expand it using the rules below without changing the user's subject or theme.

## Core principles

1. **Coordinate the active layers for the chosen endpoint.** Direct camera, subject, action, environment, and lighting together. Add audio direction only when the endpoint supports native synchronized audio (`model-selection.md`, `modelzoo-detail`).
2. **Anchor capture medium, brightness key, and color grade up front (text-to-video).** For text-to-video, open with lens or capture texture, light source, exposure brightness, and color grade so tone stays steady across the clip. For image-to-video, leave static appearance and lighting to the input still.
3. **Separate invariants from motion.** On text-to-video and multi-reference runs, anchor what stays constant (character identity, wardrobe, props, set layout, light direction, and color grade) apart from camera movement and intended action.
4. **Keep physical motion coherent from start to ending hold.** Describe object interactions smoothly from start to finish without over-scripting mechanical limb steps. Pair one clear main action per 4 to 6 second beat with subtle secondary physics (breathing, drifting dust motes, billowing fabric, shifting hair strands, rising steam, or water ripples) and plan a calm ending hold. Avoid teleporting objects, conflicting postures, or unintended cuts on single-shot models.
5. **Direct camera and sound concretely.** Replace empty words such as `cinematic` with explicit shot scale, axis, speed, focus behavior, and (when native audio is supported) concrete sound sources.
6. **Keep visual exclusions in `negative_prompt`.** Describe visual scenes and open backgrounds affirmatively in the positive prompt. Fill `negative_prompt` only when the endpoint exposes that parameter, put visual exclusions only in `negative_prompt`, and never duplicate them in `prompt`. Short editing, tempo, or audio directives (`one continuous shot`, `real time`, `ambient sound only`) direct camera or sound behavior; use them only when the endpoint supports those controls.

## Production routes and prompt structures

Decide the production route and shot structure before drafting the scene.

### Still-first image-to-video or text-to-video

Use pure text-to-video for open atmospheric, conceptual, or motion-led clips. When strict facial identity, exact product packaging, readable on-screen interfaces, or intricate staging is central, you can propose a two-step workflow (generate a clean keyframe still first, then animate it through a ModelZoo image-to-video endpoint). Because that adds a second paid generation, ask the user before switching from single-step text-to-video (`SKILL.md`). In image-to-video prompts, leave static appearance to the input still and focus on camera path, subject action, secondary physics, and supported audio.

### Single continuous one-take structure

Default choice for 4 to 6 second product, macro, atmosphere, first-person, and tracking clips. Open with capture medium, lens texture, lighting brightness, and color grade (on text-to-video), state `one continuous shot` with camera trajectory and shot scale, guide the subject through one clear physical arc into a settled ending frame, and add the audio plan only if the endpoint generates native audio.

### Director breakdown structure

Useful for single-scene character-object interaction, spoken dialogue (on native-audio endpoints), and strict continuity without rapid cuts. Organize the prompt into clean labeled blocks covering camera behavior, subject identity and fixed eyeline, location and starting prop positions, physical action path, invariants, ending frame, and (when native audio is supported) dialogue and ambient sound rules.

### Time-coded multi-beat structure (multi-shot endpoints only)

Use only when `modelzoo-detail` confirms the endpoint supports multi-shot or time-coded prompts (typically 5 to 15 second clips with variable-speed ramps, angle cuts, whip-pan or match-cut transitions, or timed speech windows). Open with visual setup, invariants, and uploaded reference roles, then assign short windows such as `00:00-00:02`, `00:02-00:04`, and `00:04-00:06` specifying framing, camera move, physical beat, transition, and sound cue per window. On single-shot models, skip timestamps so the model does not morph awkwardly or render clock digits on screen.

## Scenario controls

Apply only the subsections matching the current shot and endpoint capabilities.

### Documentary realism or commercial polish

- **Candid documentary and handheld clips.** Specify lived-in human texture using cues such as `spontaneous`, `intimate`, `genuinely self-recorded`, `realistic skin texture`, `minimal makeup`, and `a few loose hair strands`.
- **Commercial product, food, and fashion clips.** Specify controlled studio polish using cues such as `high-key minimalist commercial studio lighting`, `glass-like specular highlights`, and `crisp tabletop reflections`.

### Eyeline, clean open backgrounds, and tempo

- **Fix an explicit eyeline.** State where the subject looks (workspace, held prop, or fixed off-camera companion) so high-angle, side, or orbiting camera moves do not pull the gaze awkwardly into the lens.
- **Keep open horizons and skies uncluttered.** Describe empty space affirmatively (such as an open cloudless sky, quiet flat horizon, or uninterrupted coastline) and place explicit exclusions in `negative_prompt` when the endpoint supports it.
- **State natural pace affirmatively.** Use `steady real-time motion` when natural physical speed matters. State explicit speed-ramp windows only when acceleration or slow motion is a deliberate hook on a capable endpoint.

### Native audio and spoken dialogue (native-audio endpoints only)

Check `modelzoo-detail` before adding audio blocks; skip this section on silent video models.

- **Ambient-only sound.** Specify `ambient sound effects only, natural room tone` followed by exact physical sound sources and room acoustics when you want natural sound without a music score.
- **Dialogue four-part specification.** Keep spoken lines in the user's requested language, sized naturally to the clip length (roughly 2.2 to 2.6 words per second in English, or equivalent natural pacing in Chinese or other languages). Specify speaker identity, the spoken line, vocal delivery (tone, accent, volume, and acoustic space), and the listener's physical reaction.
- **Speaking and silent windows.** Separate speaking intervals from silent intervals marked `mouth closed and still` or `chewing, not speaking` when clips combine speech with pauses, eating, drinking, or looking down. State explicitly when a character continues speaking while looking down so lip-sync stays active.

### Multi-reference roles

- **Check endpoint syntax and assign one role per asset.** Inspect `modelzoo-detail` for the endpoint's exact reference token syntax (for example `@Image1`, `@Video1`, `@Element1` on Kling reference-to-video, or numbered image fields on other endpoints), and declare what each uploaded asset controls (character identity and outfit, product prop, or room environment).

## Standalone audio and speech prompts

For dedicated TTS or sound-effect endpoints (no video track):

- **Speech (TTS).** Keep the script in the user's requested language, using natural speakable sentences sized to the target length (roughly 2.2 to 2.6 words per second in English, or equivalent natural pacing in other languages). Check `modelzoo-detail` for separate voice, style, or emotion fields: put tone and acoustic instructions only in dedicated style parameters or voice selection, never inside a plain spoken-text field where the model would read them aloud.
- **Sound effects (SFX).** Specify the exact sound source, physical material, acoustic space, and cleanliness (`close-mic recording of dry autumn leaves rustling under slow footsteps on a quiet secluded forest path, crisp foreground texture, clean outdoor ambience`).

## Camera and transition lexicon

Use concrete cinematography terms for lens feel, framing, movement, and edits.

### Capture medium feel

`50mm Cooke Speed Panchro vintage lens, soft highlights, restrained halos`, `personal smartphone documentary footage`, `early-2000s home DV camcorder, 4:3 framing`, `live TV sports broadcast camera with slight grain`, `bleach-bypass 35mm film grain`, `luxury feature-animation CGI`, `ink-wash animation with brushstroke motion trails`

### Shot scale and angle

`extreme wide establishing shot`, `wide environmental shot`, `medium action shot`, `medium close-up chest up`, `close-up expression`, `extreme close-up on eyes or mouth`, `extreme macro texture shot`, `top-down overhead bird's-eye`, `low-angle upward shot`, `over-the-shoulder shot`, `first-person POV wide-angle`

### Focal length and depth of field

`18mm ultra-wide deep focus`, `24mm wide deep focus`, `35mm moderate depth of field`, `50mm classic lens shallow focus`, `85mm portrait shallow bokeh`, `100mm macro razor-thin focus`

### Camera axis and speed

`locked-off tripod shot, completely static camera`, `gentle handheld breathing`, `subtle micro-push-in`, `fixed focal length axial dolly push-in`, `variable-speed axial push-in`, `steady lateral tracking shot`, `low-angle follow shot`, `smooth 180-degree orbital arc`, `360-degree orbit centered on subject`, `slow crane rise`, `slow dolly out`, `tilt up following rising motion then tilt down`

### Focus and optical mechanics

`focus continuously follows the character's face`, `rack focus from foreground prop to background subject`, `smooth optical zoom-in`, `macro rail slide`

### Cuts and transitions (multi-shot endpoints only)

`one continuous shot`, `direct cut`, `natural jump cuts`, `seamless whip-pan transition`, `match-cut on motion`, `foreground wipe reveal`, `continuous one-take pass-through`, `seamless physical morph`
