# Search the model hub

The model hub holds model assets with versions (Checkpoint, LoRA, VAE, UNet, Controlnet, Workflow, Application and more), each with an author, cover and file size. Searching is read-only and free. Hub assets do not generate anything by themselves. To generate now, use `modelzoo.md`.

## What the user wants

| The user wants | Command | API Key |
|---|---|---|
| Search models by name, type or base model | `cli.py models ["<keyword>"] [--type <type>] [--base-model <base>]` | no |
| See how a type is spelled | `cli.py model-types` | no |
| One model with all its versions | `cli.py model-detail <model ID or link>` | yes |
| Their own published models, including ones still under review (those do not show in `models`) | `cli.py my-profile published --kind model` (see `profile.md`) | yes |

1. Search with a short name-like keyword. Put the type and base model in filters, not in the keyword: `cli.py models "anime" --type LoRA --base-model Qwen-Image`.
2. If you are unsure how a type is spelled, run `model-types` and reuse a value it prints.
3. Take the chosen item's `id` (`--reply-format json` gives `results[].id`) and run `model-detail <id>`.
4. Tell the user the versions that matter (base model, size, available or not) and give the `page_url`.

## Options

| Option | Commands | Meaning |
|---|---|---|
| `--type` | `models` | Comma-separated, e.g. `LoRA,VAE` |
| `--base-model` | `models` | Comma-separated, e.g. `Qwen-Image` |
| `--source` | `models`, `model-types` | `community` (default) or `official` |
| `--sort` | `models` | `Most Used` (default), `Recently`, `Most Liked`, `Auto`. With `--source official` the default is `Auto` |
| `--page` | `models` | Page number |
| `--page-size` | `models` | 1-100, default 20 |
| `--limit` | `models` | 1-100, default 20 |
| `--keyword` | `models` | Same as the positional keyword |
| `--reply-format` | all three | `markdown` (default) or `json` |

- `total` in the output is the full match count; use `--page 2` for more.

## Cannot do

- Download or load a model file. The user opens the `page_url` and downloads or adds the model there.
