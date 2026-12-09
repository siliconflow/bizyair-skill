# ModelZoo: pick a model and generate once

ModelZoo is BizyAir's pay-per-run model API: explicit parameters, covering images, video, audio and image editing. This is the default way to generate. Every command here needs the API key, except the two menus.

## Steps

1. Pick the model.
   - The user names an endpoint (a slash-separated ID such as `qwen-image-2-1-official/text-to-image`): go to step 2.
   - The user asks for the menu or wants to choose: run `cli.py image-menu --prompt "<request>"` (or `video-menu`) and show it unchanged. For a pick of 1-5, read that option's `endpoint` from `cli.py image-menu --json`. 6 means search (next bullet). 7 means AI app search (`apps.md`). Menu items 1-5 are text-to-image or text-to-video only; if the user gave an image, search instead.
   - Anything else: run one search, `cli.py pick-modelzoo-image "<keyword>"` for images or `pick-modelzoo-video` for video. Audio has no picker: use `cli.py modelzoo-list tts`.
   - The keyword is a model or series name (`flux`, `seedream`, `wan`, `kling`), a task type (`text to image`, `image to video`), or a capability (`remove background`, `remove watermark`, `outpaint`, `image edit`, `style transfer`). Never pass style words or the user's whole sentence; they belong in the prompt.
   - From the candidates, pick the one best-fitting model yourself, a dedicated tool first, and go to step 2 with its `endpoint`. When several fit equally, take the option `image-menu --json --prompt "<request>"` (or `video-menu`) recommends. Show `reply_markdown` unchanged only when the user asked to choose. A dedicated tool is an endpoint that does one fixed job, such as `bizyair/image-tools/background-remover`; it is not a CLI command. To keep the shadow or add a new background, use an image-edit endpoint instead of background removal.
   - If ModelZoo has no dedicated endpoint, try a general image-edit endpoint with a clear prompt first. If that still cannot do it, tell the user why and search AI apps once (`apps.md`).
2. Write the prompt. Skip this for a candidate with `prompt_required: false`. Otherwise follow `prompts.md`.
3. Make the card: `cli.py modelzoo-run <endpoint> --param prompt="<prompt>" [--image ./input.png] [--param <field>=<value>]`. It prints the card and exits 3; nothing is submitted. On `INVALID_PARAM`, fix what `issues` lists and make the card again.
4. Check the card. Fields you did not set hold the endpoint's example values, such as sample optional prompts: override what does not belong to this request. A required media field that still holds example media is marked on the card; ask the user for the file.
5. Tell the user the model and the `PRICE:` quote. Run the same command with `--confirm-run`. Give the user the printed `[saved]` paths, then report as SKILL.md says.

## Parameters

| Command | Option | Meaning |
|---|---|---|
| `image-menu`, `video-menu` | `--prompt "<request>"` | Tailors the recommended option |
| | `--image <file>`, `--audio <file>` (`--audio` on `video-menu` only) | Same, when the user has an input file |
| | `--json` | Structured options; models carry `endpoint` |
| `pick-modelzoo-image`, `pick-modelzoo-video` | `--limit` | 1-30, default 10 |
| | `--reply-format` | `json` (default) or `markdown` (prints only `reply_markdown`) |
| `modelzoo-list "<keyword>"` | `--keyword`, `--limit` | Plain literal search, shows at most 20 rows as `endpoint \| name \| category`. For audio and endpoints the pickers do not rank |
| `modelzoo-detail <endpoint>` | `--full` | `input_params` (names, types, options, defaults) and `outputs_example`; `--full` keeps strings over 4000 characters |
| `modelzoo-price <endpoint>` | `--full` | Price table in US dollars per run, one line; `--full` adds the raw table |
| `modelzoo-md` | `--save`, `--out <dir or file>` | Whole catalog as Markdown, lowest tier in credits per run (1,000 credits = $1). Use it only when the user wants the full list, never to pick a model. `--save` writes `MODELS.md` |
| `modelzoo-run <endpoint>` | `--param name=value` | Repeatable. There is no `--prompt`; the prompt is `--param prompt=...`. `seed=-1` is random |
| | `--image <file>`, `--audio <file>`, `--video <file>` | Repeatable; they replace the example media. `--image` fills only the first image field; set any other image field with `--param <field>=<url>`, using `cli.py upload <file>` for a local file |
| | `--image-url <url>` | Repeatable; fills only a field named `image_urls` |
| | `--image-mode` | `auto` (default), `base64`, `oss`. Several images are uploaded automatically |
| | `-o`, `--output` | A directory (results go into `<dir>/<request_id>/`), or a file name with an extension |
| | `--confirm-run` | Submits and waits up to 15 minutes, downloads the outputs, prints `RESULT:` |

Every command also takes `--api-key`.

## When it goes wrong

- The run times out or the outcome is unclear: the task may still finish and charge. Never run it again. Use the `request_id` with `tasks.md` (`modelzoo-status`).
- A failed download is not a failed task: the output URLs are still printed. Fetch the files with `cli.py modelzoo-status <request_id> -o <dir>`.
- `NO_API_KEY` or key errors: go to `account.md`.
