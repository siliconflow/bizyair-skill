# ComfyUI workflows

Search community workflows (ComfyUI node graphs) and export one as a JSON file. Searching needs no API key; exporting does.

## What the user wants

| The user wants | Run | Notes |
|---|---|---|
| Find a workflow by topic | `cli.py search-workflows "<keyword>"` | Show `reply_markdown` as is. Use a short model or task word (`flux`, `qwen`, `wan`, `face swap`, `upscale`); matching is literal. On 0 results, ask for another word or a link. Do not switch to `pick-image` and offer apps as workflows. |
| Export a workflow file | `cli.py download-workflow <ID or link>` | Takes a workflow or an AI app ID or link. Give the user `saved_path`. |
| Run a workflow | `cli.py run <ID>` (see `apps.md`) | The `run` card says whether it can run. |

## Parameters

| Command | Flag | Meaning |
|---|---|---|
| `search-workflows` | `--limit` | Results shown (1-100, default 20) |
| | `--page`, `--page-size` | Paging (page size default 50) |
| | `--sort` | "Most Used", Recently, "Most Liked" or Auto; default Recently |
| | `--base-models "<base model>"` | Filter by base model |
| | `--remote-source community\|official` | Default community |
| | `--reply-format json\|markdown` | Default json |
| `download-workflow` | `-o <dir or .json file>` | Where to save |
| | `--version <label or version ID>` | Default the first version |
| | `--force` | Overwrite; otherwise an existing file gets a `-1`, `-2` suffix |
| | `--no-meta` | Skip the `.meta.json` description file |

Every command takes `--api-key`.

## The exported file

It is ComfyUI UI-format JSON, not an API prompt. Opening it locally may need BizyAir custom nodes and models, and it may differ from the website's download button.
