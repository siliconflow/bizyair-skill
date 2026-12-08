# AI apps and workflows

Community AI apps (a form you fill in and run) and workflows (ComfyUI node graphs you can view and export): finding them, opening one by link or ID, running an app, exporting a workflow. Open this when the user names an app, workflow or play, or sends a bizyair.ai app or workflow link or ID. Generation that names no app goes to the ModelZoo module; work links (`/creation/<id>`) go to the gallery module.

## Commands

| Command | What it does | Key options | Effect |
|---|---|---|---|
| `cli.py pick-image "<keywords>"` | Searches AI apps and workflows for an image task, ranks them, returns `reply_markdown` | `--limit` (default 10), `--reply-format json\|markdown` (default json); sort default "Most Used" | read |
| `cli.py pick-video "<keywords>"` | Same, ranked for a video task | same as `pick-image` | read |
| `cli.py search-workflows "<keyword>"` | Searches workflows only, one request, no keyword expansion | `--limit` (1-100, default 20), `--reply-format json\|markdown` (default json); sort default Recently | read |
| `cli.py search "<keyword>"` | One raw list request over all object types | `--modality` (`Application`, `Workflow` or a model type), `--compact` (short table of `--limit` rows); sort default Recently | read |
| `cli.py browse` | Lists objects with no keyword | `--modality` as for `search`; sort default Recently | read |
| `cli.py info <link or ID>` | Shows name, type, `page_url`, execution ID, whether it can run, inputs and fields | none | read |
| `cli.py prefill <link or ID>` | Prints the same card as `run` without `--confirm-run` | run options below | read |
| `cli.py run <link or ID>` | Without `--confirm-run`: prints the confirmation card with the `PRICE:` line, submits nothing, exits 3. With it: submits the app task, waits up to 15 minutes, downloads the outputs | run options below; `--confirm-run`; `-o <dir or file>` (default a new folder under `bizyair-outputs/`) | charges with `--confirm-run` |
| `cli.py download-workflow <link or ID>` | Exports the workflow behind a public workflow or AI app as ComfyUI JSON plus `.meta.json` | `-o <dir or .json file>` (default `bizyair-outputs/workflows/`), `--version <version label or version ID>` (default the first), `--force` (overwrite), `--no-meta` | read; writes a local file |
| `cli.py app-md` | Prints every community AI app (up to 2000, most used first) as a Markdown table with execution IDs | `--save` (writes `APPS.md` under `bizyair-outputs/`), `--out <dir or file>` (with `--save`) | read; `--save` writes a local file |

The five search and list commands also take `--sort` ("Most Used", Recently, "Most Liked", Auto), `--page`, `--page-size`, `--base-models "<base model>"` and `--remote-source community|official` (default community), and need no API key. The other commands need one. Every command takes `--api-key`.

Run options, the same for `prefill` and `run`:

- `--prompt "<text>"`: goes into every text field of the app except negative prompts.
- `--param "<key>=<value>"`, repeatable: sets one field. The key is the field name on the card, or its `variable_name` (`93:CLIPTextEncode.text`).
- `--image`, `--audio`, `--video <local file>`, repeatable: fill the app's media inputs in order. Local paths only.
- `--aspect-ratio`, `--resolution`, `--duration <seconds>`, `--seed <n>` or `--random-seed`, `--steps`, `--width`, `--height`, `--model-name`: used only when the app has that field.

## Running an AI app

1. Get the target. If the user gave a link or ID, use it. Otherwise run `cli.py pick-image "<keywords>"` or `cli.py pick-video "<keywords>"`, show `reply_markdown` as is, and let the user pick by number. Use that candidate's `id` or `page_url`.
2. To learn what the app does or see all its fields, run `cli.py info <link or ID>` (fields are in `result.summary.resolved_contract.fields`).
3. Write the prompt as described in [generate.md](generate.md), then run `cli.py run <link or ID> --prompt "..." [--image ./in.png] [--param "..."]`. Without `--confirm-run` it only prints the card.
4. Read the card. "Current status" says whether it can run. `[to be filled in]` and `[to provide N image(s)]` mark missing inputs: get them from the user and print the card again.
5. Show the card and ask whether to run.
6. After the go-ahead, run the same command with `--confirm-run` added and nothing else changed.
7. Report from the `RESULT:` line and give the user the `OUTPUT_FILE:` paths.

## Finding and exporting workflows

1. Run `cli.py search-workflows "<keyword>"` and show its `reply_markdown`.
2. On 0 results, ask for a more specific model or task word, or a link. Do not switch to `pick-image` and offer apps as workflows.
3. Export with `cli.py download-workflow <ID or page_url>` and give the user `saved_path`.
4. To run a workflow, pass its ID to `run`. This works only when it has a linked app, which is what actually runs. Without one, the user can only open it in the ComfyUI editor on bizyair.ai.

## Good to know

- Search matches object names literally, not by meaning. Use short English model or task words (`flux`, `qwen`, `wan`, `face swap`, `image to video`, `lip sync`, `upscale`), not descriptions.
- `pick-image` and `pick-video` split comma-separated and multi-word keywords and add common synonyms, up to 5 terms. That takes several requests, so they are slower than `search-workflows`, which sends the keyword as is.
- One user request gets one search command. On 0 results, ask for another word or a link instead of starting another round.
- `--modality` takes object types: `image` is read as `Application` and `video` as `Workflow`. Pass `Application` or `Workflow`.
- App runs and app pages use the version ID. Pass `id` or `page_url` from command output, never `bizy_model_id` or `asset_id`, and relay `page_url` as given instead of building links.
- A number that is both an app version and a model hub asset is read as the app. For the asset, use `model-detail` (model hub module).
- Targets can be a bare number, an app page link (`/community/app/<id>`) or a workflow page link (`/community/models/publicity/<id>`). `comfy-ui?id=...` editor links fail with `WORKFLOW_LINK_NOT_SUPPORTED`: ask for the community page link.
- `has_linked_app` in workflow results is only a hint. Check the card status before saying it can run.
- If the card says it stops at the parameter layer, `run` fails with `REMOTE_APP_RUN_NOT_SUPPORTED`. Tell the user to run it on bizyair.ai; do not retry.
- `--prompt` overwrites every non-negative text field. If the app has several, set each with `--param`.
- The card lists at most 8 fields and does not show `--param` values. Tell the user what you set; `info` has the full list.
- When two fields share a name, the card shows a `parameter key`; use it, as in `--param "78:easy mathInt.a=100"`. A short name matching several fields fails with `AMBIGUOUS_PARAM`. Unknown keys are not rejected, so copy keys from the card or `info`.
- Quote every `--param` and keep it on the same command line.
- For media given as a URL, download it first or set the field with `--param "<variable_name>=<url>"`. If the app ships demo media, `run` stops with `REMOTE_APP_RUN_REQUIRES_USER_MEDIA` until the user supplies their own.
- If `run` times out, the task may still finish and charge. Never rerun: take the `REQUEST_ID:` it printed to `cli.py status` and `cli.py outputs` (tasks module).
- `download-workflow` writes ComfyUI UI-format JSON, not an API prompt. It may need BizyAir custom nodes and models locally and may differ from the web download button. Model assets fail with `NOT_A_WORKFLOW`; private or unavailable versions fail too. Existing files get a `-1`, `-2` suffix unless `--force`.
- `app-md` is a catalog dump, not a search, and lists AI apps only. Its header gives exported versus platform total. To recommend an app, use `pick-image` or `pick-video`.
