# Browse the work gallery

The gallery holds finished images and videos that people published on BizyAir. Use it to browse, search and view works, and, only on request, to like or favorite one. These are works, not AI apps or workflows. Needs an API Key.

## What the user wants

| The user gives | Command |
|---|---|
| Nothing specific ("show me the gallery") | `cli.py gallery` |
| A topic or title word | `cli.py gallery-search "<keyword>"` |
| An AI app | `cli.py gallery-app-works <app link or version ID>` |
| A model name or ID, across all apps | `cli.py gallery-search --model "<exact name or ID>"` |
| One work | `cli.py gallery-detail <work ID or link>` |

For more results, repeat with `--page 2`, `--page 3`.

## Options

| Option | Commands | Meaning |
|---|---|---|
| `--sort` | all lists | `Recently` or `Recommend`. Default `Recently`; `gallery-app-works` defaults to `Recommend`. No other sort exists |
| `--page` | all lists | Page number |
| `--page-size` | `gallery`, `gallery-search` | 1-50, default 20 |
| `--limit` | all lists | 1-100, default 20 |
| `--keyword` | `gallery`, `gallery-search` | Same as the positional keyword |
| `--model` | `gallery-search` | Works made with a model or app. The name must equal the real name ignoring case, spaces and punctuation ("Qwen Image 2.1" does not match "Qwen Image 2.1 Turbo"), or be an exact numeric ID. Take exact names from `gallery-detail` (related resources) or `resource_labels` in earlier `--model` results |
| `--max-scan` | `gallery-search --model` | Pages to scan, 1-20, default 2 |
| `--refresh` | `gallery-search --model` | Ignore the cache |
| `--reply-format` | all | `markdown` (default) or `json` |

- Search keywords match titles and descriptions literally. Use one short concrete word ("cat", "cyberpunk"), not a sentence.

## Like and favorite

1. Act only when the user explicitly asks and names the work by ID, link, or number from a list you showed. Never like or favorite on your own.
2. Like: `cli.py gallery-like <work ID>`, once. Every call adds another like and it cannot be undone. Never repeat or retry it, even after an error.
3. Favorite: `cli.py gallery-favorite <work ID>`. This forks a copy into the user's account, visible in `my-profile forked --kind creation` (see `profile.md`). Tell the user that, not that it is a bookmark. The original is unchanged, and the user's own works cannot be favorited.
4. Unfavorite: `cli.py gallery-unfavorite <work ID>` deletes that forked copy.

## Cannot do

- Unlike a work, delete a work, or change a work's public status.
- Publish a generated result as a gallery work. Tell the user to publish it from bizyair.ai. `my-profile generated` shows which of their outputs already have a work page.
