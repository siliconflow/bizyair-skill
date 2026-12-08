# Task status, outputs and uploads

Checks an AI app task that `run` already submitted and fetches or downloads its results without submitting again, and turns a local file into a URL. `status` and `outputs` know only AI app tasks: for a ModelZoo task use `modelzoo-status` (ModelZoo module), for a batch use `batch-status` (batch module).

## Commands

| Command | What it does | Key options | Effect |
|---|---|---|---|
| `cli.py status <request_id>` | Checks an AI app task once and returns its state: `Queuing`, `Preparing`, `Running`, `Success`, `Failed` or `Canceled`. Does not wait. | `--reply-format` (`json` default, `markdown`) | read |
| `cli.py outputs <request_id>` | Lists the output URLs of an AI app task; with `-o` also downloads them. | `-o` / `--output` (existing directory to download into; without it nothing is downloaded), `--reply-format` (`json` default, `markdown` gives ready-to-forward lines) | read; writes local files with `-o` |
| `cli.py upload <local file>` | Uploads any local file and returns its URL in `access_url`. | `--reply-format` (`json` default, `markdown`) | uploads the file; creates no task, no charge |

## Resuming a submitted task

Use this when `run` ended with status `Timeout`, was interrupted, the conversation lost its result, or the user asks whether a task is done. Never submit again to find out.

1. Find the request ID. `run` prints `REQUEST_ID:<id>` right after submitting and repeats it as `request_id` in its `RESULT:` line; a successful run also stores it in its `run.json` manifest beside the outputs. Otherwise ask the user for it.
2. No request ID at all means the submit result is unknown: the task may exist and be charging. Do not run again. Ask the user for the task ID or to check their BizyAir task page. `credits` lists top-ups and gifts, not task charges, so it cannot tell you.
3. Check once: `python3 scripts/cli.py status <request_id>`, then read `status`.
4. `Queuing`, `Preparing` or `Running`: tell the user it is still going. Check again when the user asks, or after at least 30 seconds; do not loop tightly.
5. `Success`: `mkdir -p <dir> && python3 scripts/cli.py outputs <request_id> -o <dir>`. Give the user the paths in `saved_files`; the URLs are in `outputs[].object_url`.
6. `Failed` or `Canceled`: tell the user the reason from `data.message`. Do not submit again on your own. A new run is a new charge: offer it only when it can succeed, and run it only after the user confirms it and its cost again.
   - Worth a new run later: platform-side failures (busy, timeout, upstream or internal error), queue full `30039`, too many running tasks `30040` (wait for one to finish), no free nodes `30015` `30016` `30018` (wait or pick another model), rate limited `50600`-`50604` or HTTP 429.
   - Worth a new run after a top-up or a key with balance: insufficient balance `20049` `20050` `20051` or HTTP 402.
   - Not worth repeating as is: invalid parameter `20015`, third-party API node not found `20251`, empty input values `40025`, and failures about the inputs (format, size, missing media, prompt). The same request fails again; fix the inputs with the user first.

## Good to know

- `Timeout` from `run` means only the local wait stopped (after 15 minutes). The task may still finish and charge. Resume with `status`.
- Stopping a `run` process does not stop the task. There is no way to cancel a submitted task; tell the user so.
- A failed download is not a failed task. `outputs -o` exits 1 with `download_error` but still lists the URLs, and `run` warns `DOWNLOAD_ERRORS`. Run `outputs <request_id> -o <dir>` again; never rerun the task.
- Output links of AI app tasks expire about 15 days after the run (`expired_at` on each output), and some sit on third-party temporary storage. Download with `-o` soon and give the user local files; never promise a link stays reachable.
- Download with `outputs -o`, not your own HTTP fetch: the storage host refuses some plain clients.
- `-o` must name an existing directory. A path that does not exist is used as a file name (`<path>.png`, or `<path>-01.png`, `<path>-02.png` for several outputs).
- Files are saved as `result.<ext>` or `result-01.<ext>`, ... Use a separate directory per task, or a second download overwrites the first.
- `outputs` lists every output, including intermediate preview images (URLs containing `_temp_` or `rgthree.compare`). Do not show those to the user.
- `status` exits 0 whenever the lookup works, also for a `Failed` task. `ok: false` with `REMOTE_REQUEST_FAILED` usually means a wrong ID or a ModelZoo ID; try `modelzoo-status <request_id>`.
- `--reply-format markdown` on `status` shows only the state. Use the default JSON to see the failure reason.
- Pass the bare request ID, not a link.
- These commands read the key from `BIZYAIR_API_KEY` or the skill config; they do not accept `--api-key`.
- Use `upload` only when a value must be a URL and no command takes the local file, for example ModelZoo `image_urls` in batch JSON or a `--param` that expects a URL. `run` and `modelzoo-run` take local files with `--image`, `--audio` and `--video` and upload them themselves. Model files go through `model-publish`, not `upload`.
- Put the file first: `cli.py upload ./photo.png --reply-format markdown`. Placed after `--reply-format`, the format value is read as the file name.
