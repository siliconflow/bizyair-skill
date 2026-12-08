# ModelZoo generation and menus

Generates images, video, audio and text with ModelZoo endpoints: per-run model APIs with explicit parameters, including the featured models on the image and video menus. Open it for any generation request that does not name an AI app, a workflow or an app link; those go to the AI app module.

## Commands

| Command | What it does | Key options | Effect |
|---|---|---|---|
| `cli.py image-menu` | Prints the image menu: 1-5 featured text-to-image models, 6 ModelZoo search, 7 AI app search, and a recommended number. | `--json` (structured options; models carry `endpoint`), `--prompt "<request>"` and `--image <file>` (tailor the recommendation) | read, offline |
| `cli.py video-menu` | Same for video: 1-5 featured text-to-video models, 6, 7. | `--json`, `--prompt "<request>"`, `--image <file>`, `--audio <file>` | read, offline |
| `cli.py pick-modelzoo-image "<keyword>"` | Searches ModelZoo for a model or capability and returns ranked candidates and `reply_markdown`. Image endpoints rank first. | `--limit` (1-30, default 10), `--reply-format` (`json` default, `markdown` prints only `reply_markdown`) | read |
| `cli.py pick-modelzoo-video "<keyword>"` | Same, video endpoints rank first. | `--limit`, `--reply-format` | read |
| `cli.py modelzoo-list "<keyword>"` | Plain literal search. Prints `endpoint \| name \| category` for the first 20 matches. Use it for audio and other endpoints the pickers do not rank. | `--keyword` (same as the positional), `--limit` (>= 1, fewer rows) | read |
| `cli.py modelzoo-detail <endpoint>` | Prints the endpoint schema as JSON: `input_params` (field names, types, options, defaults) and `outputs_example`. | `--full` (do not cut strings over 4000 characters) | read |
| `cli.py modelzoo-price <endpoint>` | Prints the price table on one line, USD per run for each tier. | `--full` (also the raw table) | read |
| `cli.py modelzoo-run <endpoint>` | Without `--confirm-run`: validates the parameters and prints the confirmation card (every field with its value and options, `PRICE:`), exit 3. With it: submits, waits up to 15 minutes, downloads the outputs, prints `RESULT:`. | `--param name=value` (repeatable; `seed=-1` is random), `--image <file>`, `--image-url <url>`, `--audio <file>`, `--video <file>` (each repeatable), `--image-mode` (`auto` default, `base64`, `oss`), `-o` / `--output` (directory, or file name with extension), `--confirm-run` | charges with `--confirm-run` |
| `cli.py modelzoo-status <request_id>` | Checks a ModelZoo task once: `status` (`Success`, `Failed`, otherwise still running), `message`, output URLs. Does not wait. With `-o`, a `Success` task's outputs are downloaded and `run.json` written; `saved_files` lists the paths, and a failed download exits 1 with `download_errors`. | `-o <dir>` (after the request ID), `--full` | read; writes local files with `-o` |
| `cli.py modelzoo-md` | Exports the whole ModelZoo catalog as Markdown grouped by category, with each endpoint's lowest price per run. | `--save` (also writes `bizyair-outputs/MODELS.md`), `--out <dir or file>` (target for `--save`) | read; writes a local file with `--save` |

## Running a ModelZoo model

1. Find the endpoint.
   - The user names an endpoint (a slash-separated ID such as `qwen-image-2-1-official/text-to-image`): use it.
   - The user wants to choose a model or asks for the menu: run `python3 scripts/cli.py image-menu --prompt "<request>"` (or `video-menu`) and show its output unchanged. For a pick of 1-5, take that option's `endpoint` from `image-menu --json` (or `video-menu --json`). 6 means search as below. 7 means AI app search (`pick-image` / `pick-video`, AI app module).
   - Otherwise search once: `python3 scripts/cli.py pick-modelzoo-image "<keyword>"` (or `pick-modelzoo-video`). Audio has no picker: `python3 scripts/cli.py modelzoo-list tts`.
   - Forward the candidates in `reply_markdown` unchanged and in order, and let the user choose. A block marked as instructions for the agent is for you: follow it, do not show it.
2. Write the prompt. Skip this for candidates with `prompt_required: false`.
   - Use a detailed request as it is. If the user asks to keep their wording, pass it verbatim.
   - Expand a short request (a few words, no visual detail) with what helps: subject (what, action, count, pose), setting (place, background, light, time), one style (photo, illustration, 3D, watercolor), composition (close-up, full body, top-down), and at most a few quality words.
   - Video: also give motion, camera (push in, pull out, pan, follow, static) and pace.
   - Editing: say what changes and what must stay the same.
   - Add detail, never change the subject or theme: "a simple cat" does not become a mechanical cat. Do not stack quality words or mix styles (photo and anime).
   - Flux, Nano Banana and GPT Image follow English best: write a natural English description, not a literal translation. Qwen and Seedream understand Chinese well. Video models take either.
3. Make the card: `python3 scripts/cli.py modelzoo-run <endpoint> --param prompt="<prompt>" --image ./input.png --param <field>=<value>`. It prints the card, exits 3 and submits nothing. On `INVALID_PARAM` (exit 2), fix what `issues` lists and make the card again.
4. Read the card before showing it. Every field you did not set holds the endpoint's example value, including sample image URLs and sample optional prompts. Override what does not belong to this request. If an image field still holds a sample and the user gave no image, ask for one.
5. Show the user the model, the price and the parameters that matter, and ask. For changes, make the card again.
6. After a clear yes, run the same command with `--confirm-run` appended. Give the user the `[saved]` local paths. Show images as `![result](url)` and a video as a bare URL on its own line.
7. If the run timed out, or its outcome is unclear but you have the `request_id`, check with `python3 scripts/cli.py modelzoo-status <request_id> -o <dir>`: once it is `Success`, the outputs are saved there. Never run again to find out.

## Good to know

- Every command here except the two menus needs the API key, the searches included.
- A search keyword is a model or series name (`qwen image`, `flux`, `seedream`, `wan`, `kling`, `pixverse`), a task type (`text to image`, `image to video`), or a capability phrase the picker maps to endpoints: `remove background`, `cutout`, `remove watermark`, `outpaint`, `expand canvas`, `image edit`, `image to image`, `change background`, `retouch`, `style transfer`. Anything else is matched literally as one string, so never pass style words (`cyberpunk`, `realistic`, `product shot`) or the user's sentence; they belong in the prompt.
- `pick-modelzoo-image` and `pick-modelzoo-video` find the same endpoints and only rank them differently. Run one, not both.
- Dedicated tools (`background-remover`, `watermark-remover`, `outpaint`) need no prompt. To keep the shadow or put in a new background, use `image edit`, not background removal. With no dedicated match, use a generic edit endpoint with the picker's `suggested_prompt`; do not switch to AI apps.
- Inquiry ("is there something for style transfer?"): pick once and answer from ModelZoo only. If the keyword is the question itself and contains a capability phrase, the reply already offers to check AI apps and workflows, and `followup_query` is the word to search them with once the user agrees. Otherwise make that offer yourself.
- Menu items 1-5 are text-to-image or text-to-video only. With an input image, search instead.
- `modelzoo-run` has no `--prompt`. Use `--param` with the field name the card shows (usually `prompt`), quote each value, and keep the command on one line.
- Pass the user's files with `--image`, `--audio` and `--video`; they replace the example media. Never copy example URLs from `modelzoo-detail` into `--param`.
- `--image` fills only the first image field. Set another image field (a last frame, for example) with `--param <field>=<url>`, getting the URL of a local file from `cli.py upload <file>`. `--image-url` fills only a field named `image_urls`.
- When an endpoint takes several reference images (for example `ref_images`), add `--image-mode oss`. The default sends small images inline, and that pipeline then fails with `LoadImage: Invalid data`.
- A run stops waiting after 15 minutes and exits 1 with status `Timeout`; the task may still finish and charge. `status` and `outputs` do not know ModelZoo request IDs; use `modelzoo-status`.
- Outputs go to a new folder under `bizyair-outputs/` in the current directory, with a `run.json` manifest. A failed download does not fail the task; the output URLs are still printed.
- `modelzoo-price` amounts are USD per run. `modelzoo-md` prices are credits per run (1,000 credits = $1) for the cheapest tier. The card's `PRICE:` line is the quote for the actual parameters.
- `modelzoo-list` returns only the first 20 matches. `modelzoo-md` pages through the whole catalog with many requests: use it when the user wants the full list, never to pick a model.
