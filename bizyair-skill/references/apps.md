# Community AI apps

A community AI app is a ready-made form you fill in and run. It is billed by GPU run time: the card shows a per-minute rate for each GPU, and the result shows the real cost. Use apps only when the user names an app, sends a link or ID, or ModelZoo cannot do the job. Search and list commands need no API key; `info`, `prefill`, `run` and `app-md` do.

## Steps

1. Find the app.
   - The user gave a bare number, a `/community/app/<id>` link or a `/community/models/publicity/<id>` link: use it as is.
   - Otherwise run `cli.py pick-image "<keywords>"` or `cli.py pick-video "<keywords>"` once. Search matches names literally, so use short model or task words (`flux`, `qwen`, `wan`, `face swap`, `image to video`, `lip sync`, `upscale`), not descriptions. On 0 results, ask the user for another word or a link.
   - From here on, use the candidate's `id` or `page_url`.
   - To see every field of an app, run `cli.py info <link or ID>`.
2. Print the card. Write the prompt as `prompts.md` describes, then run `cli.py run <link or ID> --prompt "..." [--image ./in.png] [--param "key=value"]`. Without `--confirm-run` it prints the card and exits 3 without submitting. `cli.py prefill <link or ID>` takes the same options and prints the same card, exiting 0.
3. Check the card.
   - "Current status" says whether the app can run.
   - `[to be filled in]` and `[to provide N image(s)]` mark missing inputs. Get them from the user, then print the card again.
   - The card lists at most 8 fields and does not show `--param` values. Tell the user what you set; `info` has the full list.
4. Submit. Tell the user the app and the rate range, then run the same command with `--confirm-run` added. It waits up to 15 minutes and downloads the outputs.
5. Report from the `RESULT:` line and give the user the `OUTPUT_FILE:` paths.

## Setting fields

- `--prompt` writes the same text into every text field of the app, including a negative-prompt field. If the app has several text fields, leave `--prompt` out and set each one with `--param`.
- Copy `--param` keys from the card or from `info`. When two fields share a name, the card shows a `parameter key` such as `78:easy mathInt.a`; use it: `--param "78:easy mathInt.a=100"`. A short name that matches several fields fails with `AMBIGUOUS_PARAM`. An unknown key is not rejected and does nothing.
- Local images, audio and video go in `--image`, `--audio`, `--video` (repeatable). They fill the app's media fields in the order `info` lists them; with two image fields, the first `--image` goes to the first field. They take local paths only. For media that is at a URL, download it first, or set the field with `--param "<variable_name>=<url>"`.

## Parameters

| Command | Flag | Meaning |
|---|---|---|
| `pick-image`, `pick-video` | `--limit` | Candidates returned (default 10) |
| | `--reply-format json\|markdown` | Default json; show `reply_markdown` as is |
| | `--sort`, `--page`, `--page-size`, `--base-models`, `--remote-source community\|official` | Same as for `search` below; default sort "Most Used" |
| `search "<keyword>"` | `--modality` | Object type: `Application` or `Workflow` (`image` is read as `Application`, `video` as `Workflow`) |
| | `--compact` | Short table of `--limit` rows |
| | `--limit` | Rows for `--compact` (default 10) |
| | `--sort` | "Most Used", Recently, "Most Liked" or Auto; default Recently |
| | `--page`, `--page-size`, `--base-models`, `--remote-source community\|official` | Paging and filters; default source community |
| `browse` | same as `search` without a keyword | Lists objects with no keyword |
| `app-md` | `--save`, `--out <dir or file>` | Lists every community AI app, most used first, with execution IDs; `--save` also writes `APPS.md` |
| `info <link or ID>` | `--debug` | Adds the raw debug branch |
| `run`, `prefill` | `--prompt`, `--param "key=value"` | See Setting fields |
| | `--image`, `--audio`, `--video` | Local files |
| | `--aspect-ratio`, `--resolution`, `--duration` (seconds), `--seed` or `--random-seed`, `--steps`, `--width`, `--height`, `--model-name` | Used only when the app has that field |
| | `-o <dir or file>` | Where to save outputs |
| | `--sync` | Wait on the task instead of polling |
| | `--confirm-run` | Submit and charge (`run` only) |

Every command takes `--api-key`.

## When it goes wrong

- `run` times out or its outcome is unclear: take the `REQUEST_ID:` it printed to `tasks.md`.

## Cannot do

- Run apps that only run on bizyair.ai (`REMOTE_APP_RUN_NOT_SUPPORTED`).
- Reuse an app's demo media as input.
