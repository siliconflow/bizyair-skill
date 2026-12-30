# Personal center and notifications

Use this for the user's own profile, what they published, favorited, forked or generated, and their notifications. Everything is read-only except `my-profile edit --confirm`, which changes the public profile at once. Needs an API key. For other people's works or public models, go to `gallery.md` or `model-hub.md`.

## Command lookup

| The user wants | Command | Note |
|---|---|---|
| Their profile | `cli.py my-profile` (same as `my-profile show`) | Nickname, email, level, description, homepage links, avatar, profile page link. |
| What they published | `cli.py my-profile published` | Gallery works, AI apps, workflows and models. Models still under review show here, not in `models`. |
| What they favorited or forked | `cli.py my-profile forked` | Works they favorited, and apps, workflows and models they forked. |
| Their generated outputs | `cli.py my-profile generated` | Outputs of AI app and web Playground runs (`WEBAPP`, `API`, or `PLAYGROUND`), each marked `published` (already has a work page, `work_url`), `unpublished`, or `unknown`. |
| Their profile page link | `cli.py my-profile share` | |
| Notifications | `cli.py notifications` | The list, with the unread count per type. |

## Parameters

| Command | Flags |
|---|---|
| `my-profile published`, `forked` | `--kind` (`creation`, `app`, `workflow`, `model`, `all`; comma-separated; default `all`), `--keyword`, `--sort`, `--limit` (default 10, counted separately for works and for apps, workflows and models together). |
| `my-profile generated` | `--status` (`all` default, `published`, `unpublished`), `--type` (comma-separated `WEBAPP`, `API`, `PLAYGROUND`; default `WEBAPP,API`), `--limit` (outputs to return, default 20). |
| `notifications` | `--limit` (notifications to return, default 20). |
| all of the above | `--api-key`, `--reply-format` (`markdown` default, `json`). |

## Profile editing

1. Run `cli.py my-profile edit` with only the fields to change. Fields you leave out keep their value. Without `--confirm` it prints a before and after preview and changes nothing.
2. Add `--confirm` to the same command. The change is public at once. A local avatar file is uploaded only now.

| Flag | Meaning |
|---|---|
| `--nickname` | 1 to 40 characters. |
| `--description` | Up to 2000 characters. `""` clears it. |
| `--avatar` | An http(s) image URL, or a local jpg, png or webp up to 10 MB. |
| `--homepage platform=url` | Repeatable. Sets that platform's link and keeps the others. `platform=` with no URL removes it. Platforms: `discord`, `github`, `x`, `youtube`, `tiktok`, `other`. Use an https link on that platform's domain. Each platform once per command. |
| `--clear-homepages` | Remove every link first. |
| `--confirm` | Submit. |

## Limitations

- List CLI/API ModelZoo runs. `my-profile generated` shows web Playground ModelZoo outputs when passed `--type PLAYGROUND`, not CLI/API ModelZoo runs; to look up a CLI/API run, use its `request_id` with `tasks.md`.
- Publish a generated output as a gallery work (only web-run `WEBAPP` and `PLAYGROUND` outputs appear in bizyair.ai's publish list; CLI `API` outputs do not).
- Change the email, third-party bindings or API key.
