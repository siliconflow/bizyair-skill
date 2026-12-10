# Writing the prompt

Open this before a generation card (`modelzoo.md`, `apps.md`, `batch.md`) when you need to write a prompt.

## When to write one

- The candidate says "no prompt needed" (`prompt_required: false` in JSON; a dedicated tool such as background removal): skip the prompt.
- The user gave a detailed request, or asked to keep their wording: use it as it is, word for word.
- The request is short (a few words, no visual detail): expand it as below.

## Expanding by scene

- Image: add the subject (what, action, count, pose), the setting (place, background, light, time), one style (photo, illustration, 3D, watercolor), the composition (close-up, full body, top-down), and at most a few quality words.
- Video: the image points, plus motion, camera (push in, pull out, pan, follow, static) and pace.
- Editing: say what changes and what must stay the same.

Always add detail, never change the subject or theme. Do not stack quality words or mix styles (photo and anime).

## Examples

| User says | Prompt |
|---|---|
| a simple cat | A simple, plain cat sitting on a wooden floor, soft window light, one clean illustration style, centered full-body composition |
| Make the sky a sunset | Change the sky to a warm orange sunset. Keep the people, the building and their positions unchanged |
| a boat at sea (video) | A small wooden boat rocking on calm sea at dawn, slow push in from the bow, gentle steady pace |
