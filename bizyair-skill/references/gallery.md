# Work gallery

The gallery holds finished images and videos that people published on BizyAir. Use it to browse, search and view works, and, only on request, to like or favorite one. These are works, not AI apps or workflows. Needs an API Key.

## Command lookup

| The user gives | Command |
|---|---|
| Nothing specific ("show me the gallery") | `cli.py gallery` |
| A topic or title word | `cli.py gallery-search "<keyword>"` |
| An AI app | `cli.py gallery-app-works <app link or version ID>` |
| An exact model name or ID, across all apps | `cli.py gallery-search --model "<exact name or ID>"` |
| A model family or base model (such as `Flux`, `Qwen`, `Wan`) | `cli.py gallery-search --base-model "<family>"` |
| One work | `cli.py gallery-detail <work ID or link>` |

For more results, raise `--limit`.

## Filter options

| Option | Commands | Meaning |
|---|---|---|
| `--sort` | all lists | `Recently` or `Recommend`. Default `Recently`; `gallery-app-works` defaults to `Recommend`. No other sort exists |
| `--limit` | all lists | Works returned, default 20 |
| `--keyword` | `gallery`, `gallery-search` | Same as the positional keyword |
| `--model` | `gallery-search` | Works made with an exact model or app name (ignoring case, spaces and punctuation) or numeric ID. Take exact names from `gallery-detail` or earlier `resource_labels` |
| `--base-model` | `gallery-search` | Works made with any model or app in a model family or base model (for example `Flux`, `FLUX.2 Klein`, `Qwen-Image`) |
| `--max-scan` | `gallery-search --model` / `--base-model` | Pages to scan, 1-20, default 2 |
| `--refresh` | `gallery-search --model` / `--base-model` | Ignore the cache |
| `--reply-format` | all | `markdown` (default) or `json` |

- Search keywords match titles and descriptions literally. Use one short concrete word ("cat", "cyberpunk"), not a sentence.

## Likes and favorites

1. Act only when the user explicitly asks and names the work by ID, link, or number from a list you showed. Never like or favorite on your own.
2. Like: `cli.py gallery-like <work ID>`, once. Every call adds another like and it cannot be undone. Never repeat or retry it, even after an error.
3. Favorite: `cli.py gallery-favorite <work ID>`. This forks a copy into the user's account, visible in `my-profile forked --kind creation` (see `profile.md`). Tell the user that, not that it is a bookmark. The original is unchanged, and the user's own works cannot be favorited.
4. Unfavorite: `cli.py gallery-unfavorite <original work ID>` deletes that forked copy. Always pass the original work ID (the same ID passed to `gallery-favorite`), not the forked copy's ID.

## Limitations

- Unlike a work, delete a work, or change a work's public status.
- Publish a generated result as a gallery work. Publishing is done on bizyair.ai from web-run `WEBAPP` and `PLAYGROUND` outputs (CLI/API outputs do not appear in the website's publish list). `my-profile generated` shows which outputs already have a work page.
