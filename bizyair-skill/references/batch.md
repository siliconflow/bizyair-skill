# Batch runs

Use a batch when the user wants several results and no task needs another task's output. Do not loop `modelzoo-run` or `run`. Pick the target first with `modelzoo.md` or `apps.md`: one ModelZoo model or endpoint, or one AI app, with different prompts, inputs or settings per task. A single task does not need a batch.

## Steps

1. Write the tasks to a UTF-8 JSON file. For two or three short tasks, `--batch-json '<json>'` works too.
   ```json
   {"concurrency": 2, "tasks": [
     {"label": "Cat", "prompt": "a white cat on a sofa"},
     {"label": "Dog", "prompt": "a black dog in snow", "aspect_ratio": "16:9"},
     {"label": "Edit", "prompt": "make the sky purple", "image": "./photo.png"}
   ]}
   ```
   A plain array of tasks also works, and a bare string is a task with only a prompt. Task fields:
   - `label`: name shown on the cards and in the status.
   - `model`: overrides `--model` for this task.
   - `prompt`.
   - `image`, `audio`, `video`: a local file path or a list of paths.
   - `image_urls`: a list of `https://` image URLs; ModelZoo targets only.
   - `aspect_ratio`, `resolution`, `duration`, `seed`, `width`, `height`, `steps`: set the target's field of the same name.
   - `param`: a list of `"key=value"` strings for any other field. Take field names from `modelzoo-detail <endpoint>` or the app's `prefill` card.
   - `output`: optional. A workspace directory, or a media file name such as `cat.png`, as for `-o` (`tasks.md`); each task needs its own, and it must not be inside the skill directory. Without it, the batch saves each task's results in its own folder.
2. Check the limits. More than 5 tasks, or concurrency above 3, needs the user's OK; asking for that many tasks or that concurrency is the OK. Then add `--batch-task-count-approved` or `--batch-concurrency-approved` to both commands. The hard caps are 10 tasks and concurrency 5. Split bigger jobs into batches and start each after the previous one has ended.
3. Print the cards: `cli.py batch-prefill --model <target> --batch-json-file batch.json` (exits 0). Each entry of `tasks[]` has a `card_markdown` with the real values and its `PRICE:` line. Give the user each task's price and the total.
4. Submit: `cli.py batch-run --model <target> --batch-json-file batch.json --confirm-run`. It checks every task before submitting; any error stops it and names the `task_index`. Fix that task and run again. On success it returns at once with `batch_dir`, `batch_output_dir`, and each task's `log_path` and `output_path`, and the tasks keep running.
5. Follow up: `cli.py batch-status <batch_dir>`. Repeat while it says the batch is still in progress. It lists each task's status: `queued`, `running`, `completed` or `failed`. Start no other paid run meanwhile, because the batch cost is a balance difference and would include it.
6. Report. When every task has ended, `batch-status` says the batch has ended and prints one `RESULT:` line for the whole batch. Give the user the files it lists as saved.

## Parameters

| Flag | Applies to | Meaning |
|---|---|---|
| `--model <target>` | prefill, run | A menu model's `id` such as `bpro-t2i` (from `image-menu --reply-format json`), a ModelZoo endpoint ID, or an AI app ID or link; not a model name such as `qwen`. Used for every task unless a task has its own `model` |
| `--scene <1-5 or v1-v5>` | prefill, run | A menu number, instead of `--model` |
| `--batch-json '<json>'`, `--batch-json @<file>` | prefill, run | Inline tasks or a file; give exactly one of this and `--batch-json-file` |
| `--batch-json-file <file>` | prefill, run | Read the tasks from a UTF-8 file |
| `--batch-task-count-approved` | prefill, run | Allow more than 5 tasks, once the user asked for that many |
| `--batch-concurrency <n>` | prefill, run | Concurrency, 1-5 (default 3); overrides `concurrency` in the file |
| `--batch-concurrency-approved` | prefill, run | Allow concurrency above 3 |
| `--confirm-run` | run | Submit and charge; without it `batch-run` only prints the cards and exits 3 |
| `[<batch_dir or batch-status.json>]` | status | The `batch_dir` from `batch-run`; omit to use the newest batch on this machine |
| `--reply-format json` | status | The status as JSON, with `scheduler_status` and each task's `request_id` and `saved_files` |

Every command takes `--api-key`. Give the user the paths the commands print.

## When it goes wrong

- `batch-run` checks every task before it submits any: the fields, the local image, audio and video files, example media left in a required media field, and whether an app can run. A failed check stops the batch with `INVALID_PARAM` (`REMOTE_APP_RUN_NOT_SUPPORTED` for an app that cannot run) and names the `task_index`, `label` and `phase`. Nothing is submitted. A task can still fail on BizyAir; its log has the error.
- A failed task may have reached BizyAir. If `batch-status --reply-format json` shows a `request_id` for it, check it with `modelzoo-status` or `status` (`tasks.md`) before paying again. Resubmit only the failed tasks, as a new batch or a single run.
