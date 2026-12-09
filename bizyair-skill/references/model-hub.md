# Model hub

The model hub holds model assets with versions (Checkpoint, LoRA, VAE, UNet, ControlNet, Workflow, Application, ...), each with an author, cover and file size. Users load them in workflows or download them from the model page; browsing costs nothing. Open the ModelZoo module instead when the user wants to generate something now with a per-call endpoint (`pick-modelzoo-image`, `pick-modelzoo-video`, `modelzoo-list`): hub assets do not generate anything by themselves, and ModelZoo endpoints cannot be loaded or downloaded.

## Commands

| Command | What it does | Key options | Effect |
|---|---|---|---|
| `cli.py models ["keyword"]` | Lists or searches hub models. | `--type` (comma-separated, e.g. `LoRA,VAE`), `--base-model` (comma-separated, e.g. `Qwen-Image`), `--source` (`community` default, `official`), `--sort` (`Most Used`, `Recently`, `Most Liked`, `Auto`; default `Most Used`, `Auto` with `--source official`), `--page`, `--page-size` (1-100, default 20), `--limit` (1-100, default 20), `--keyword` (same as the positional), `--reply-format` (`markdown` default, `json`) | read |
| `cli.py model-detail <model ID or link>` | Shows one model and all its versions: base model, file size, availability, cover, description. | `--reply-format` (`markdown`, `json`) | read |
| `cli.py model-types` | Counts the types found in the first 100 models, to pick a `--type` value. | `--source` (`community`, `official`), `--reply-format` | read |

## Finding a model and its versions

1. Search with a short name-like keyword and put the type and base model in filters, not in the keyword: `cli.py models "anime" --type LoRA --base-model Qwen-Image`.
2. If you are unsure how a type is spelled, run `cli.py model-types` and reuse a value it prints.
3. Take the `id` of the chosen item (`--reply-format json` gives `results[].id`) and run `cli.py model-detail <id>`.
4. Tell the user the versions that matter (base model, size, available or not) and relay the `page_url` from the output. The skill does not download model files; the user downloads or adds the model from that page.

## Good to know

- `--type` and `--base-model` take one comma-separated value. Repeating the flag keeps only the last one.
- The number of results is the smaller of `--page-size` and `--limit`. For 50 results pass `--page-size 50 --limit 50`; for more, use `--page 2`. `total` in the output is the full match count.
- `--source official` returns a very small list. Do not present it as the whole catalog; search the default community source for anything general.
- `model-types` is a sample, not a full list. A type it does not show can still exist; its `known_types` field lists the usual types.
- Put the ID or link right after `model-detail`, before any option: `cli.py model-detail 57031 --reply-format json`.
- `model-detail` takes the model `id` from `models` or a model page link (`/community/models/publicity/<id>` or `/community/models/my/<id>`). An app page link carries a version ID, not the model ID; use `info` for apps.
- Markdown output of `model-detail` lists only the first 10 versions. Use `--reply-format json` to see all of them.
- A version `description` can be a whole HuggingFace README. Summarize it; do not paste it.
- `models` and `model-types` work without an API key; `model-detail` needs one.
- An Application item without a version ID has no `page_url`. Leave the link out; do not build one from the model ID.
- A model the user just published is under review and does not appear in `models`. To list the user's own models, use `my-profile published --kind model` (account module). Publishing is in `references/publish.md`.
