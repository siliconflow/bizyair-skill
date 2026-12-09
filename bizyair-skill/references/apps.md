# Community AI apps

A community AI app is a ready-made form you fill in and run. It is billed by GPU run time: the card shows a per-minute rate for each GPU, and the result shows the real cost. Use apps only when the user names an app, sends a link or ID, or ModelZoo cannot do the job. Search and list commands need no API key; `info`, `prefill`, `run` and `app-md` do.

## Steps

1. Find the app.
   - The user gave a bare number, a `/community/app/<id>` link or a `/community/models/publicity/<id>` link: use it as is.
   - Otherwise run `cli.py pick-image "<keywords>"` or `cli.py pick-video "<keywords>"` once. Search matches names literally, so use short model or task words (`flux`, `qwen`, `wan`, `face swap`, `image to video`, `lip sync`, `upscale`), not descriptions. On 0 results, ask the user for another word or a link.
   - From here on, use the candidate's `id` or `page_url`.
   - To see what the app does, run `cli.py info <link or ID>`.
2. Print the card. Write the prompt as `prompts.md` describes, then run `cli.py run <link or ID> --prompt "..." [--image ./in.png] [--param "key=value"]`. Without `--confirm-run` it prints the card and exits 3 without submitting. `cli.py prefill <link or ID>` takes the same options and prints the same card, exiting 0.
3. Check the card.
   - "Current status" says whether the app can run.
   - `[to be filled in]` and `[to provide N image(s)]` mark missing inputs. Get them from the user, then print the card again.
   - The card lists every input field: its `--param` key, node name, label, type, value and options. A field you set says which flag set it, and a media field shows which file went into it.
4. Submit. Tell the user the app and the rate range, then run the same command with `--confirm-run` added. It waits up to 15 minutes and downloads the outputs.
5. Report from the `RESULT:` line and give the user the `OUTPUT_FILE:` paths.

## Setting fields

- `--prompt` fills the app's text field when it has exactly one. With several text fields (for example a positive and a negative prompt), the command exits 2 and lists them: set each with `--param`.
- Copy `--param` keys from the card. A short name that matches several fields fails with `AMBIGUOUS_PARAM`; a key that matches no field fails with `UNKNOWN_PARAM` and the error lists the valid keys.
- Local images, audio and video go in `--image`, `--audio`, `--video` (repeatable). They fill the app's media fields in the order the card lists them. They take local paths only: a missing file or a URL fails with `FILE_NOT_FOUND`. For media at a URL, download it first, or set the field with `--param "<key>=<url>"`.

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
| | `-o <dir or file>` | Where to save outputs; a directory gets a `<request_id>` folder inside |
| | `--sync` | Wait on the task instead of polling |
| | `--confirm-run` | Submit and charge (`run` only) |

Every command takes `--api-key`.

## When it goes wrong

- `run` times out or its outcome is unclear: take the `REQUEST_ID:` it printed to `tasks.md`.

## Cannot do

- Run apps that only run on bizyair.ai (`REMOTE_APP_RUN_NOT_SUPPORTED`).
- Reuse an app's demo media as input.
