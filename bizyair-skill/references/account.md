# Account, profile and membership

This module covers the user's own account: the API key and wallet balance, the personal center (`my-profile`: what the user published, forked or generated, and the profile itself), notifications, membership level and the credits ledger. Open the gallery or model hub module instead to browse other people's works or public models.

## Commands

| Command | What it does | Key options | Effect |
|---|---|---|---|
| `cli.py check` | Checks that a key is configured, valid and has a positive balance. Prints JSON with `status`, `key_prefix` and `source` (`cli`, `env`, `skill_config`). | `--api-key` | read |
| `cli.py wallet` | Shows the balance: total, top-up (charge) and gift, in credits and USD. Relay its `summary` line. | `--api-key` | read |
| `cli.py my-profile [subcommand]` | Personal center: `show` (default), `published`, `forked`, `generated`, `share`, `edit`. See "Personal center". | per subcommand | read; `edit --confirm` writes account |
| `cli.py notifications` | Lists notifications and the unread count per type. | `--page`, `--page-size` (1-100, default 20), `--limit` (1-100, default 20), `--reply-format` (`markdown` default, `json`) | read |
| `cli.py plan` | Shows membership level, balance, gift-credit expiry and the top-up still needed for the next tier. | `--with-tiers` (adds the tier comparison), `--reply-format` | read |
| `cli.py plan-tiers` | Lists every membership tier with its top-up threshold in USD and marks the current one. | `--reply-format` | read |
| `cli.py credits` | Lists credit top-up and gift records with amount, date and expiry. | `--page`, `--page-size` (1-100, default 20), `--limit` (1-100, default 20), `--reply-format` | read |

Every command accepts `--api-key <KEY>` to use a key for that call only.

## Setting up and checking the API key

1. Run `cli.py check` before the user's first task in a session.
2. Act on `status`:
   - `ok`: continue.
   - `no_key`: ask the user for their BizyAir API key. Save it in `config.json` at the skill root under `credentials.api_key`, or have the user set `BIZYAIR_API_KEY`. Run `check` again.
   - `invalid_key`: the key is wrong or expired. Ask for a new one; do not retry the same key.
   - `no_balance`: the key works but the total balance (`balance_usd`) is zero or negative. Negative means the account is overdrawn. Tell the user to top up on bizyair.ai before running anything.
   - `request_failed`: a network or server error, not a key problem. Retry later; do not ask for a new key.
3. For the numbers, run `cli.py wallet` and report its `summary` (USD with credits, 1,000 credits = $1).

The key is taken from `--api-key` first, then `BIZYAIR_API_KEY`, then `config.json`. `source` in the `check` output says which one was used.

## Personal center

| Subcommand | Shows | Options |
|---|---|---|
| `my-profile show` | Nickname, email, level, description, homepage links, avatar, profile page link. Same as plain `my-profile`. | `--reply-format` |
| `my-profile published` | What the user published: gallery works, AI apps, workflows, models. | `--kind` (`creation`, `app`, `workflow`, `model`, `all`; comma-separated; default `all`), `--keyword`, `--sort`, `--page`, `--limit` (items per group, 1-100, default 10), `--reply-format` |
| `my-profile forked` | Works the user favorited, and AI apps, workflows and models the user forked. | same as `published` |
| `my-profile generated` | The user's task outputs, each marked `published`, `unpublished`, `unknown` or `not_publishable`. | `--status` (`all` default, `published`, `unpublished`), `--type` (comma-separated `WEBAPP`, `API`, `PLAYGROUND`; default `WEBAPP,API`), `--page`, `--page-size` (1-50, default 20), `--limit` (1-100, default 20), `--reply-format` |
| `my-profile share` | The public profile page link. | `--reply-format` |
| `my-profile edit` | Changes nickname, description, avatar or homepage links. | `--nickname` (1-40 characters), `--description` (up to 2000 characters; `""` clears it), `--avatar` (http(s) image URL, or local jpg/png/webp up to 10 MB), `--homepage platform=url` (repeatable; platform `discord`, `github`, `x`, `youtube`, `tiktok` or `other`; https link on that platform's domain; each platform once), `--clear-homepages`, `--confirm` |

To edit the profile:

1. If the change touches homepage links, run `cli.py my-profile show` first: any `--homepage` replaces the whole list, so pass the links to keep as well.
2. Run `cli.py my-profile edit` with only the fields to change. Without `--confirm` it prints a from/to preview and changes nothing. Fields not passed keep their current values.
3. Show the preview and ask the user to confirm.
4. After a yes, run the same command with `--confirm` added. The change is public at once. A local avatar file is uploaded only at this step.

## Good to know

- "Generated" and "published" are different lists. `generated` is what the user's runs produced; `published` is what the user posted as gallery works, plus the models, apps and workflows they published. In `generated`, `published` means the output already has a work page (`work_url`). The skill cannot publish outputs.
- `generated` leaves out ModelZoo runs by default. Add `--type WEBAPP,API,PLAYGROUND` to include them; they show as `not_publishable`.
- `unknown` in `generated` means not all works could be checked. Do not report those outputs as unpublished.
- `published` and `forked` read two sources, works and models/apps/workflows, each with its own total. Group counts cover the current page only; use `--page` for more. If one source fails, the other is still shown with `error: PARTIAL_REMOTE_FAILURE`; tell the user that part is missing.
- `--kind` takes one comma-separated value (`--kind app,workflow`). Repeating the flag keeps only the last one.
- Works accept `--sort Recently` or `Recommend`; models, apps and workflows accept `Most Used`, `Recently` or `Auto`. When both sources are listed, pass only `Recently` or leave `--sort` out.
- Link each item with its `page_url`; do not build links from IDs.
- The profile edit cannot change email, third-party bindings or API keys. Membership purchases and top-ups are done by the user on bizyair.ai.
- Never show the full API key. Show only `key_prefix` from `check` (for example `sk-a****`), and do not repeat a key the user pasted.
- `credentials.api_keys` in `config.json` may hold several keys; only the first real one is used. To switch, pass `--api-key` or reorder the list.
- `BIZYAIR_API_KEY` overrides `config.json`. If `check` reports `invalid_key` with `source: env`, the environment variable holds the stale key.
- In `wallet`, a top-up balance shown as `—` is missing from the account data, not zero. Its `verdict` is a canned remark; for a negative total, say the account is overdrawn.
- `credits` is the top-up and gift ledger, not spending history. No command lists per-call spending; a run's cost comes from that run's own output.
- Credits expire. When reporting the balance from `plan` or `credits`, give the expiry too.
- `--limit` on `notifications` and `credits` trims within one page. For more than 20 rows, raise `--page-size` as well.
- `notifications` is read-only; the skill cannot mark notifications as read.
