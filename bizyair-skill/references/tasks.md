# Task status and output downloads

Use this when a task was already submitted and its result is missing: `submit` timed out, was interrupted, lost its output, or the user asks whether a task is done. Everything here only reads: nothing is submitted and nothing is charged. Needs an API Key.

## Command lookup

| Situation | Command |
|---|---|
| ModelZoo task | `cli.py modelzoo-status <request_id> [-o <dir>]` |
| AI app task | `cli.py status <request_id>`, then `cli.py outputs <request_id> [-o <dir>]` |
| Not sure which kind | Run `modelzoo-status` first; if the ID is not found, run `status` |
| Batch | `batch-status` (see `batch.md`) |
| No request ID | Do not run again: the task may exist and be charging. Ask the user for the ID, or to look at their BizyAir task page |

Where to find the ID: `cli.py submit <quote_id>` prints `REQUEST_ID:` right after submitting and repeats it in the `RESULT:` line.

## Task status reference

`status` and `modelzoo-status` check once and do not wait. `status` exits 0 whenever the lookup works, also for a `Failed` task, so read the status it reports.

| Status or result | What to do |
|---|---|
| `Queuing`, `Preparing`, `Running` | Tell the user it is still going. Check again when the user asks or after at least 30 seconds. Do not poll in a tight loop |
| `Success` | Download with `-o <directory>` and give the user the printed paths |
| `Failed` or `Canceled` | The task carries no error code. An AI app failure has no message at all; a ModelZoo failure has an `error_code` with no useful text. Tell the user it failed on BizyAir's side and check `RESULT:` to say whether it was charged. Do not submit again on your own: a new run is a new charge, so offer it and run it only after the user says yes to the cost |
| Submission rejected: platform busy, queue full or rate limited (`30039`, `30040`, `30015`, `30016`, `30018`, `50600`-`50604`, HTTP 429) | The task never started. Generate a fresh quote and submit later; `30040` means wait for a running task to finish |
| Submission rejected: insufficient balance (`20049`, `20050`, `20051`, HTTP 402) | The task never started. The user tops up or uses a key with balance first, then generate a fresh quote |
| Submission rejected: bad input (`20015`, `20251`, `40025`) | The task never started. The same request fails again: fix the input with the user first |

## Output download rules

- Download only with `-o` (`outputs -o` or `modelzoo-status -o`). Do not fetch the URLs yourself: the storage host refuses some plain clients.
- `-o` takes a folder or a file name. A path that ends in a media extension (`.png .jpg .jpeg .webp .gif .mp4 .mov .webm .mkv .m4v .mp3 .wav .flac .m4a .ogg .txt .json`), has no trailing slash and is not an existing folder, is a file name: one output saves to it, several save as `<stem>-01<ext>`, `<stem>-02<ext>`, and `<file>.run.json` sits beside them. Any other path is a folder: outputs go into `<folder>/<request_id>/` with `run.json`, and the folder is created if needed. Re-running `outputs` or `modelzoo-status` for the same `request_id` retries cleanly; an existing named output file from another run is left untouched and reported as a download error.
- Give the user the saved paths: `outputs` prints them after `Downloaded:`, and `modelzoo-status` lists them in `saved_files`. A file that fails to download is reported and the command exits 1; the other files are still saved.

## Limitations

- Cancel a submitted task. Stopping the `submit` process does not stop the task; tell the user so.
