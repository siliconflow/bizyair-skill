# ModelZoo single-run generation

ModelZoo is BizyAir's pay-per-run model API: explicit parameters, covering images, video, audio and image editing. This is the default way to generate. Every command here needs the API key, except the two menus.

## Steps

1. Pick the model.
   - The user names an endpoint (a slash-separated ID such as `qwen-image-2-1-official/text-to-image`): go to step 2.
   - The user asks for the menu: run `cli.py image-menu` (or `video-menu`) and show it unchanged. For a pick of 1-5, read that option's `endpoint` from `cli.py image-menu --reply-format json`. 6 means search (next bullet). 7 means AI app search (`apps.md`). Menu items 1-5 are text-to-image or text-to-video only; if the user gave an image, search instead.
   - Key choices remain open (model, budget tier, style, or key output specs), or the user asks for recommendations or comparisons: follow `model-selection.md` and present the options or parameter cards before running.
   - Otherwise (a single dedicated tool fits, or the user's intent is already complete): run one search, `cli.py pick-modelzoo-image "<keyword>"` for images or `pick-modelzoo-video` for video. Audio has no picker: use `cli.py modelzoo-list --category "Text to Speech"` (or `modelzoo-list tts`).
   - The keyword is a model or series name (`flux`, `seedream`, `wan`, `kling`), a task type (`text to image`, `image to video`), or a capability (`remove background`, `remove watermark`, `outpaint`, `image edit`, `style transfer`). Never pass style words or the user's whole sentence; they belong in the prompt.
   - When proceeding directly without recommendation, pick the single best-fitting live endpoint (a dedicated tool first) and go to step 2 with its `endpoint`. A dedicated tool is an endpoint that does one fixed job, such as `bizyair/image-tools/background-remover`; it is not a CLI command. To keep the shadow or add a new background, use an image-edit endpoint instead of background removal.
   - If ModelZoo has no dedicated endpoint, try a general image-edit endpoint with a clear prompt first. If that still cannot do it, tell the user why and search AI apps once (`apps.md`).
2. Write the prompt. Skip this for a candidate marked "no prompt needed" (`prompt_required: false` in JSON). Otherwise follow `image-prompts.md` for still images and editing, or `video-prompts.md` for video and audio.
3. Generate the quote card: `cli.py modelzoo-run <endpoint> --param prompt="<prompt>" [--image ./input.png] [--param <field>=<value>]`. It prints the parameter card, the `PRICE:` line, and a one-time `QUOTE_ID:<id>`, then exits 3 without submitting. On `INVALID_PARAM` (exit 2), fix what `issues` lists and generate the card again.
4. Check the card. Fields you did not set hold the endpoint's example values, such as sample optional prompts: override what does not belong to this request and generate a fresh quote. A required media field that still holds the example media stops step 3 with a `SAMPLE_MEDIA_URL` issue; ask the user for the file.
5. Check the model and `PRICE:` quote against the approval guidance in `SKILL.md` ("Execution approval and billing"): pause and show the model, key parameters, and price when it could surprise the user, or state the model and price and proceed when it fits the conversation. When ready to run, execute `cli.py submit <quote_id>`. On success, show the printed run summary card (model, prompt, submitted parameters, inputs, time and cost, and saved outputs) as `SKILL.md` says.

## Parameters

| Command | Option | Meaning |
|---|---|---|
| `image-menu`, `video-menu` | `--reply-format json` | The options as JSON; options 1-5 carry `endpoint` |
| `pick-modelzoo-image`, `pick-modelzoo-video` | `--limit` | Candidates returned, default 10 |
| | `--reply-format` | `markdown` (default) or `json` |
| `modelzoo-list "<keyword>"` | `--keyword`, `--category`, `--limit`, `--reply-format` | Search or filter by category (for example `--category "Text to Speech"`). Prints the total and `--limit` rows (default 20) as `endpoint \| name \| category \| from $price`; `json` gives `total`, `count` and `results` (with `min_price_usd`). For audio and endpoints the pickers do not rank |
| `modelzoo-detail <endpoint>` | `--full`, `--reply-format json` | `input_params` (names, types, options, defaults) and `outputs_example`; `--full` keeps strings over 4000 characters |
| `modelzoo-price <endpoint>` | `--full`, `--reply-format` | One `PRICE:` line with the price table in US dollars per run; `--full` adds the raw table; `json` gives `endpoint`, `price` and `price_table` |
| `modelzoo-md` | `--save`, `--out <dir or file>` | Export the ModelZoo catalog as Markdown (up to 2000 rows; truncated if the catalog exceeds the page cap), lowest tier in US dollars per run. Use it only when the user wants a catalog dump, never to pick a model. `--save` or `--out` writes the file (default `MODELS.md`) |
| `modelzoo-run <endpoint>` | `--param name=value` | Repeatable. There is no `--prompt`; the prompt is `--param prompt=...`. `seed=-1` is random. Clear an optional media field holding an example URL with `--param <field>=` |
| | `--image <file>`, `--audio <file>`, `--video <file>` | Repeatable; they replace the example media. `--image` fills only the first image field; set any other image field with `--param <field>=<url>`, using `cli.py upload <file>` for a local file |
| | `--image-url <url>` | Repeatable; fills only a field named `image_urls` |
| | `-o`, `--output` | A media file name such as `out.png` names the output file, and several outputs become `out-01.png`, `out-02.png`; any other path is a folder, and results go into `<dir>/<request_id>/`. When iterating across multiple revisions of the same asset, use incrementing version names (such as `poster-v1.png`, `poster-v2.png`) instead of overwriting earlier files; each `run.json` records `source_files` so you can trace or branch from any earlier revision. See `tasks.md` |
| `submit <quote_id>` | `--api-key` | Submits a saved quote once (valid 15 minutes), re-verifies the live price, waits up to 15 minutes, downloads the outputs, and prints `RESULT:` |

Every command also takes `--api-key`.

## Error handling

- The run times out or the outcome is unclear: the task may still finish and charge. Never run it again. Use the `request_id` with `tasks.md` (`modelzoo-status`).
- A failed download is not a failed task: the output URLs are still printed. Fetch the files with `cli.py modelzoo-status <request_id> -o <dir>`.
- `NO_API_KEY` or key errors: go to `account.md`.
