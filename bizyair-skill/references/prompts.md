# Prompt craft guide

Open this before a generation card (`modelzoo.md`, `apps.md`, `batch.md`) when you need to write a prompt. Covers modern DiT and VLM-encoded image, video, editing, and audio models (FLUX, Qwen-Image, MiniMax H3, Wan 2.2, LTX-2, Krea, MOSS, and TTS/SFX pipelines).

## Prompt applicability

- The candidate says "no prompt needed" (`prompt_required: false` in JSON; a dedicated tool such as background removal): skip the prompt.
- The user gave a detailed request, or asked to keep their wording: use it word for word.
- The request is short (a few words, no visual detail): expand it using the craft rules below. Add concrete visual detail without changing the user's subject or theme.

## Core principles

1. **Write like a cinematographer, not a tag list**: modern models are trained on rich natural-language captions. Describe concrete physical reality (subject, pose, material, spatial layout, light direction, and optical lens behavior) in clean English sentences.
2. **Drop outdated quality buzzwords**: tokens such as `masterpiece, best quality, 8k, ultra-detailed, photorealistic, trending on artstation` often degrade modern models, producing waxy skin, over-sharpened halos, or synthetic HDR looks. Imply quality through physical specifics instead (`natural skin pores`, `fine wool weave`, `crisp catchlights`, `shot on 85mm lens at f/2.0`).
3. **Keep visual consistency across details**: light direction, color temperature, shadows, clothing, and background must obey the same physical scene. Avoid contradictory adjectives (`harsh noon sunlight` mixed with `cozy dark studio`) or mixed visual styles (photo and anime).
4. **Describe what should appear; keep `negative_prompt` separate**: write positive prompts affirmatively (`clean solid cream upper margin`, `plain matte backdrop`) rather than stacking negative phrases (`no text, no watermark, no hands`), which can activate those unwanted tokens in modern models. Fill `negative_prompt` only when the endpoint exposes that parameter, put exclusions only in `negative_prompt`, and never duplicate the same exclusions inside the positive `prompt`.

## Still image generation (T2I)

Structure prompts around the physical elements that control the image (adapt length naturally to scene complexity):

> [Shot Type & Framing] of [Subject: appearance, wardrobe, expression/pose],
> in [Environment & Foreground/Background Depth].
> [Light Source, Direction & Quality].
> [Camera, Focal Length, Aperture & Color/Film Texture].

### Optical and lighting vocabulary (non-exhaustive)

These are common starting points rather than a closed list. Use any accurate photography, cinematography, art-direction, or lighting term that fits the specific scene:

- **Framing and angle**: `extreme close-up`, `medium waist-up portrait`, `three-quarter full-body shot`, `wide environmental shot`, `overhead flat-lay`, `low-angle perspective`, `eye-level candid framing`, `subject placed on the left third`.
- **Lens and depth of field**:
  - Portraits: `85mm lens at f/2.0, shallow depth of field, soft background bokeh`
  - Environmental / lifestyle: `35mm lens at f/2.8, natural perspective`
  - Architecture / landscapes: `24mm wide-angle lens at f/11, crisp focus from foreground to distant horizon`
  - Products / textures: `100mm macro lens at f/8, sharp edge-to-edge material detail`
- **Lighting**: describing the **source, direction, and softness** gives far more reliable lighting than vague mood words:
  - `soft diffused daylight from a large north-facing window on the left`
  - `warm low-angle golden hour sunlight creating a soft rim light along the shoulders`
  - `clean studio softbox key light with gentle shadow falloff on a seamless neutral backdrop`
  - `overcast outdoor light with even skin tones and soft ambient shadows`

## Video generation (T2V)

Treat video prompts as a **single-shot director's brief** (keep length proportional to the action without padding):

> [Camera Motion & Speed] + [Framing].
> [Subject & Wardrobe] performs [One Clear Continuous Action] with [Natural Micro-Movements],
> in [Consistent Environment].
> [Lighting & Atmosphere]. [Lens & Motion Texture].

### Video-specific rules

1. **Describe camera motion and pace clearly**: naming both direction and speed (`slow cinematic push-in`, `steady left-to-right tracking shot`, `gentle orbital arc`, `slow upward tilt`) prevents erratic drift. When a scene needs a fixed frame (such as dance, pose, or lip-sync clips), anchor it explicitly (`locked-off tripod shot, completely static camera`).
2. **Keep actions coherent within the clip length**: cramming too many big movements into a short 4-6 second clip causes limb warping; favor one clear continuous action paired with natural secondary motion (`hair swaying lightly`, `fabric rippling`, `natural blinking and breathing`).
3. **Keep physics continuous**: avoid describing sudden scene cuts, teleporting objects, or conflicting postures.

## Image-to-video (I2V) and image editing

1. **For I2V, describe only what moves next**: the input image already fixes the subject's appearance and scene setting, so focus the prompt on camera motion, subject action, and ambient movement (`The camera slowly pushes in as the subject moves smoothly and environmental details respond naturally`) without re-describing static appearance.
2. **For image editing and multi-reference runs, state both what changes and what stays untouched**:
   - Name the exact target to modify and reference inputs explicitly when supported (`<Picture 1>`, `<Picture 2>`).
   - Explicitly list what stays untouched (`preserve the subject's facial identity, hair, posture, scene background, and original lighting; replace only the jacket with the garment from <Picture 2>`).

## Audio and speech prompts

- **Speech (TTS)**: write natural, speakable sentences (avoid tongue-twisters, abbreviations, or awkward symbols) sized to the target clip length (roughly 2.2-2.6 English words per second at normal pacing), and specify tone (`calm conversational tone`, `warm studio voice, clear articulation, clean isolated studio acoustics`).
- **Sound effects (SFX)**: specify the exact sound source, physical material, acoustic space, and cleanliness (`close-mic recording of dry autumn leaves rustling under slow footsteps on a quiet secluded forest path, crisp foreground texture, clean outdoor ambience`).

## Prompt revision guidelines

Do not resubmit on your own if a result looks weak. Show it to the user and ask first (`SKILL.md`). Common defects to look for when the user asks to retry include extra fingers or warped limbs, plastic airbrushed faces, unintended text or watermarks, tight awkward crops that cut off heads or hands, aspect ratio mismatch, and flat lifeless lighting.

When revising the prompt for a retry, adjust the concrete physical causes behind the defect (lens focal length, light direction, framing hierarchy, camera distance, or simplified motion) instead of piling on generic "high quality" adjectives.
