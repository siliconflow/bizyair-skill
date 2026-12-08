# Work gallery

Browse, search and view works: the finished images and videos people publish on BizyAir, not AI apps or workflows. Also covers liking and favoriting a work. For the user's own published or forked works, open the account module (`my-profile`).

## Commands

| Command | What it does | Key options | Effect |
|---|---|---|---|
| `cli.py gallery` | Lists gallery works | `--sort` (Recently, Recommend; default Recently), `--page`, `--page-size` (1-50, default 20), `--limit` (1-100, default 20) | read |
| `cli.py gallery-search "<keyword>"` | Searches works by title and description | same as `gallery`; `--model "<name or ID>"` finds works by the app or model they used, with `--max-scan` (pages, 1-20, default 2) and `--refresh` (ignore the cache) | read |
| `cli.py gallery-app-works <app link or ID>` | Lists the public works made with one AI app | `--sort` (Recently, Recommend; default Recommend), `--page`, `--limit` (1-100, default 20) | read |
| `cli.py gallery-detail <work ID or link>` | Shows one work: author, counts, description, related resources (app and models used) | none | read |
| `cli.py gallery-like <work ID or link>` | Likes a work | none | writes account; cannot be undone |
| `cli.py gallery-favorite <work ID or link>` | Favorites a work by forking a copy into the user's account | none | writes account |
| `cli.py gallery-unfavorite <work ID or link>` | Deletes that forked copy | none | writes account |

All commands also take `--reply-format markdown|json` (default markdown) and `--api-key`.

## Finding and viewing works

1. Pick the entry point by what the user gives:
   - Nothing specific ("show me the gallery"): `cli.py gallery`.
   - A topic or title word: `cli.py gallery-search "<keyword>"`.
   - A known AI app: `cli.py gallery-app-works <app page_url or version ID>`.
   - A model name or ID, across all apps: `cli.py gallery-search --model "<exact name or numeric ID>"`.
2. Show the numbered list with each work's `page_url`, so the user can pick by number.
3. For one work, run `cli.py gallery-detail <work ID or page_url>`.
4. For more results, repeat with `--page 2`, `--page 3`, and so on.

## Liking and favoriting

1. Act only when the user explicitly asks and names the work by ID, link, or number from a list you showed. Never like or favorite on your own initiative.
2. Like: `cli.py gallery-like <work ID>`, once. Every call adds another like and there is no unlike, so never repeat or retry it, even after an error.
3. Favorite: `cli.py gallery-favorite <work ID>`. This forks a copy into the user's account, visible in `my-profile forked --kind creation`; tell the user that, not that it is a bookmark. The original work is unchanged. The user's own works cannot be favorited.
4. Unfavorite: `cli.py gallery-unfavorite <work ID>` deletes that forked copy.

## Good to know

- Put the work ID or link first: `gallery-detail`, `gallery-like`, `gallery-favorite` and `gallery-unfavorite` take the first non-flag argument as the work.
- `gallery` and `gallery-search` return at most one page, so `--limit` above `--page-size` has no effect. For up to 50 works, raise both.
- Only two sorts exist. If the user asks for hottest or trending, say only most recent and recommended are available.
- Search keywords match titles and descriptions literally. Use one short concrete word ("cat", "cyberpunk"), not a sentence.
- `gallery-app-works` needs the app's version ID, the number in an app `page_url` (`/community/app/<version ID>`). Pass that link or number. An app asset ID also works but is slower and can match a different app with the same number; check `app.name` in `--reply-format json` output.
- `gallery-app-works` with 0 results means that app has no public works. An error saying `Resource version is not public.` means the app is private: tell the user that, not that it has 0 works.
- For works made with a known app, use `gallery-app-works`, not `--model`.
- `--model` matches exactly. Names must be equal ignoring case, spaces and punctuation, so "Qwen Image 2.1" does not match "Qwen Image 2.1 Turbo". A numeric query matches the app or model ID or version ID exactly. Take exact names from a work's related resources (`gallery-detail`, or `resource_labels` in `--model` results).
- `--model` is slow: it opens each work's details, about 1.5-3 seconds per work on the first scan. It scans `--max-scan` pages of `--page-size` works (default 2 x 20) and stops once `--limit` matches are found. Results are cached for 7 days. Add a keyword to narrow the scan. No match means none in the scanned works, not none on BizyAir; say how many were scanned.
- Unliking, deleting the user's works and changing their public status are not available.
- Publishing generated outputs as gallery works is not available here. Tell the user to publish from bizyair.ai themselves. `my-profile generated` shows which of their outputs already have a work page.
