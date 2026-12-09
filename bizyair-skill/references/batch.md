# Batch runs

Running several generation tasks in one go, usually on one ModelZoo model or endpoint or one AI app, with different prompts, inputs or settings. Open this module when the user wants several results made separately or in parallel; for a single task use the ModelZoo or AI app module.

## Commands

| Command | What it does | Key options | Effect |
|---|---|---|---|
| `cli.py batch-prefill --model <target> --batch-json-file <file>` | Checks ModelZoo task parameters and prints one parameter card per task, each with its own `PRICE:` line. | `--model` (fixed model slug, ModelZoo endpoint ID, or AI app ID or link; applies to every task), `--scene` (menu number `1`-`5` or `v1`-`v5`, instead of `--model`), `--batch-json '<json>'` or `--batch-json @<file>`, `--batch-json-file <file>` (use one of the two), `--batch-task-count-approved` | read |
| `cli.py batch-run --model <target> --batch-json-file <file> --confirm-run` | Validates every task, submits the batch and returns at once; the tasks keep running in the background. | Same input options as `batch-prefill`; `--confirm-run` (required to submit; without it only the cards are printed), `--batch-concurrency <n>` (1-5, default `batch.max_concurrency`), `--batch-concurrency-approved`, `--batch-task-count-approved` | charges |
| `cli.py batch-status [<batch_dir or batch-status.json>]` | Summarises one batch: scheduler state, per-task status, request IDs and saved files. Once every task has ended it also prints the batch `RESULT:` line. | Path optional; omitted means the newest batch on this machine. | read |

## Running a batch

1. Use a batch whenever the user wants more than one task and no task needs another task's output. Do not loop `modelzoo-run` or `run`. Choose the target first with the ModelZoo or AI app module.
2. Write the tasks to a UTF-8 JSON file. Inline `--batch-json` is fine for two or three short tasks.
   ```json
   {"concurrency": 2, "tasks": [
     {"label": "Cat", "prompt": "a white cat on a sofa"},
     {"label": "Dog", "prompt": "a black dog in snow", "aspect_ratio": "16:9"},
     {"label": "Edit", "prompt": "make the sky purple", "image": "./photo.png"}
   ]}
   ```
   A plain array of tasks also works; a bare string is read as a task with only a prompt. `concurrency` is optional, and `--batch-concurrency` overrides it. Task fields:
   - `label`: name shown on the cards and in the status.
   - `model`: overrides `--model` for this task.
   - `prompt`.
   - `image`, `audio`, `video`: a local file path or a list of paths.
   - `image_urls`: a list of `https://` image URLs; ModelZoo targets only.
   - `aspect_ratio`, `resolution`, `duration`, `seed`, `width`, `height`, `steps`: set the target's field of the same name.
   - `param`: a list of `"key=value"` strings for any other field. Take field names from `modelzoo-detail <endpoint>` or the AI app's `prefill` card.
   - `output`: a workspace directory, or a file path with an extension. Each task needs its own, and it must not be inside the skill directory.

   Any other field is rejected (exit 2) and nothing is submitted.
3. More than `batch.max_tasks` tasks (default 5) or concurrency above `batch.max_concurrency` (default 3) needs the user's OK; asking for that many tasks, or that concurrency, is the OK. Then add `--batch-task-count-approved` to both commands, or `--batch-concurrency-approved` to `batch-run`. The limits are in the skill's `config.json`. The hard caps are 10 tasks and concurrency 5; split bigger jobs into batches and start each one after the previous one has ended.
4. Show the cards: `python3 scripts/cli.py batch-prefill --model <target> --batch-json-file batch.json`. Each entry of `tasks[]` has a `card_markdown` with the actual values. Give the user each task's price and the total. Do not paste `reply_markdown` as is: it contains the `PRICE:` lines.
5. Run it: `python3 scripts/cli.py batch-run --model <target> --batch-json-file batch.json --confirm-run`. It checks every ModelZoo task again, this time requiring all required fields, and checks the `output` paths. Any error stops it before anything is submitted and names the `task_index`; fix that task and run it again. On success it prints `batch_dir`, `batch_output_dir`, and each task's `log_path` and `output_path`.
6. Follow progress: `python3 scripts/cli.py batch-status <batch_dir>`. Repeat until `scheduler_status` is `completed` or `failed`. Each task's `status` is `queued`, `running`, `completed` or `failed`.
7. Report: when every task has ended, `batch-status` prints one `RESULT:` line with `status` `BatchDone`, `tasks`, `succeeded`, `charged_usd`, `balance_usd` and `notes`. That is the cost of the whole batch. Give the user each completed task's `saved_files`.

## Good to know

- Never rerun `batch-run` to check on or retry a batch: it submits and charges every task again. Use `batch-status`.
- The batch cost is the balance drop between `batch-run` and the `batch-status` call that prints `RESULT:`. Read it as soon as the batch ends and start no other paid run meanwhile; a later call includes later spending (`other_tasks_may_overlap`). Do not add up per-task costs: task logs carry none.
- Pass the `batch_dir` from `batch-run` to `batch-status` whenever more than one batch may exist.
- Outputs default to `batch_output_dir/task-NN-output/`, each with its own `run.json`. Logs are at `batch_dir/task-NN.log`.
- `batch-run` does not check AI app task inputs before submission. A bad input shows up as a failed task; its log has the error.
- Before resubmitting a failed task, read its log. A task can fail after it reached BizyAir: `failure_reason` `run_manifest_missing` or `run_manifest_invalid` (no usable result file), `worker_process_lost` or `worker_crashed` (the batch process died; the batch shows `worker_error`), or a timeout. If the log shows a `request_id`, check it with `modelzoo-status` or `status` instead of paying again. Resubmit only the failed tasks, as a new batch or a single run.
