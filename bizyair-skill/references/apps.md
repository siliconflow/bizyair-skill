# Community AI apps

A community AI app is a ready-made form you fill in and run. It is billed by GPU run time: the card shows a per-minute rate for each GPU, and the result shows the real cost. Use apps only when the user names an app, sends a link or ID, or ModelZoo cannot do the job. Search and list commands need no API key; `info`, `prefill`, `run` and `app-md` do.

## Steps

1. Find the app.
   - The user gave a bare number, a `/community/app/<id>` link or a `/community/models/publicity/<id>` link: use it as is.
   - Otherwise run `cli.py pick-image "<keywords>"` or `cli.py pick-video "<keywords>"` once. Search matches names literally, so use short model or task words (`flux`, `qwen`, `wan`, `face swap`, `image to video`, `lip sync`, `upscale`), not descriptions. On 0 results, ask the user for another word or a link.
   - From here on, use the candidate's app execution ID or link.
   - To see what the app does, run `cli.py info <link or ID>`.
2. Generate the quote card. Write the prompt using `image-prompts.md` for still images and editing, or `video-prompts.md` for video and audio, then run `cli.py run <link or ID> --prompt "..." [--image ./in.png] [--param "key=value"]`. It prints the card, GPU rate range, and (when runnable) a one-time `QUOTE_ID:<id>`, then exits 3 without submitting. `cli.py prefill <link or ID>` takes the same options except `-o` and `--sync`, prints the card without saving a quote, and exits 0. On `INVALID_PARAM` (exit 2), fix what `issues` lists and run again. A `SAMPLE_MEDIA_URL` issue means a media field still holds the app's demo file: ask the user for their file.
3. Check the card.
   - "Current status" says whether the app can run.
   - A field whose value is `(empty)` has no input yet. If the app needs it, get it from the user, then generate a fresh quote.
   - The card lists every input field: its `--param` key, node name, label, type, value and options. A field you set says which flag set it, and a media field shows which file went into it.
4. Decide whether to ask first or proceed using `SKILL.md` ("Execution approval and billing"), sharing the app name and GPU rate range. When ready to run, execute `cli.py submit <quote_id>`. It waits up to 15 minutes and downloads the outputs.
5. On success, show the printed run summary card (app, prompt, submitted parameters, inputs, time and cost, and saved `OUTPUT_FILE:` paths) as SKILL.md says; on failure or timeout, report from `RESULT:`.

## Input field rules

- `--prompt` fills the app's text field when it has exactly one. With several text fields (for example a positive and a negative prompt), the command exits 2 and lists them: set each with `--param`. Write a prompt that starts with `-` and has no space as `--prompt=-<text>`.
- Copy `--param` keys from the card, such as `470:LoadImage.image`. A short name such as `image` that matches several fields is an `AMBIGUOUS_PARAM` issue; a key that matches no field is an `UNKNOWN_PARAM` issue, and its message lists the valid keys.
- Local images, audio and video go in `--image`, `--audio`, `--video` (repeatable). They fill the app's media fields in the order the card lists them. They take local paths only: a missing file or a URL fails with a `FILE_NOT_FOUND` issue. For media at a URL, download it first, or set the field with `--param "<key>=<url>"`.

## Parameters

| Command | Flag | Meaning |
|---|---|---|
| `pick-image`, `pick-video` | `--limit` | Candidates returned (default 10) |
| | `--reply-format json\|markdown` | Default markdown |
| | `--sort`, `--base-models`, `--remote-source community\|official` | Same as for `search` below; default sort "Most Used" |
| `search "<keyword>"` | `--modality` | Object type, in any casing: one of the types `models --type` takes (`model-hub.md`), such as `Application` or `Workflow` |
| | `--reply-format json\|markdown` | Default markdown, a short table; `json` gives `total`, `count` and `candidates` |
| | `--limit` | Rows returned (default 10) |
| | `--sort` | "Most Used", Recently, "Most Liked" or Auto; default Recently |
| | `--base-models`, `--remote-source community\|official` | Filters; default source community |
| `browse` | same as `search` without a keyword | Lists objects with no keyword; `json` gives `results` in place of `candidates` |
| `app-md` | `--save`, `--out <dir or file>` | Export community AI apps as Markdown, most used first, with execution IDs (up to 2000 rows; truncated if the catalog exceeds the page cap); `--save` or `--out` writes the file (default `APPS.md`) |
| `info <link or ID>` | `--debug` | Adds the raw debug branch |
| `run`, `prefill` | `--prompt`, `--param "key=value"` | See Input field rules |
| | `--image`, `--audio`, `--video` | Local files |
| | `--aspect-ratio`, `--resolution`, `--duration` (seconds), `--seed` or `--random-seed`, `--steps`, `--width`, `--height`, `--model-name` | Used only when the app has that field |
| `run` | `-o <dir or file>` | Where to save outputs. A media file name such as `out.png` names the output file, and several outputs become `out-01.png`, `out-02.png`; any other path is a folder that gets a `<request_id>` folder inside. An existing named output file from another run is left untouched and reported as a download error, so use incrementing version names such as `clip-v1.mp4` and `clip-v2.mp4` for revisions; `run.json` records `source_files` for lineage. See `tasks.md` |
| `run` | `--sync` | Omit the async header on submit; still checks result status |
| `submit <quote_id>` | `--api-key` | Submit a saved quote once and charge |

Every command takes `--api-key`.

## Error handling

- `submit <quote_id>` times out or its outcome is unclear: take the `REQUEST_ID:` it printed to `tasks.md`.

## Limitations

- Run apps that only run on bizyair.ai (`REMOTE_APP_RUN_NOT_SUPPORTED`).
- Reuse an app's demo media as input.
