# ComfyUI workflows

Search community workflows (ComfyUI node graphs). Searching needs no API key. Give the user the `Source` link to open a workflow on the website.

## Command lookup

| The user wants | Run | Notes |
|---|---|---|
| Find a workflow by topic | `cli.py search-workflows "<keyword>"` | Show the output as is. Use a short model or task word (`flux`, `qwen`, `wan`, `face swap`, `upscale`); matching is literal. On 0 results, ask for another word or a link. Do not switch to `pick-image` and offer apps as workflows. |
| Run a workflow | `cli.py run <ID>` (see `apps.md`) | The `run` card says whether it can run. |

## Parameters

| Command | Flag | Meaning |
|---|---|---|
| `search-workflows` | `--limit` | Results shown (default 20) |
| | `--sort` | "Most Used", Recently, "Most Liked" or Auto; default Recently |
| | `--base-models "<base model>"` | Filter by base model |
| | `--remote-source community\|official` | Default community |
| | `--reply-format json\|markdown` | Default markdown |

Every command takes `--api-key`.
