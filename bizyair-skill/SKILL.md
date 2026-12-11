---
name: "bizyair-skill"
description: "Generate images, video and audio on BizyAir (bizyair.ai) and use the rest of the platform from the command line. Use when the user mentions BizyAir or bizyair.ai or sends a bizyair.ai link or app ID; wants to generate or edit images or video (text to image, image editing, background or watermark removal, outpainting, image to video) or make speech; wants to find, run or export a community AI app or ComfyUI workflow; browse or search the work gallery, or like or favorite a work; browse the model hub for LoRA, checkpoints and other models; publish a local model or repost one from Civitai, Hugging Face or ModelScope; or check their BizyAir balance, credits, membership, profile, notifications, or what they published, forked or generated."
license: MIT
metadata:
  homepage: https://www.bizyair.ai
  site: bizyair.ai
  upstream: https://github.com/siliconflow/bizyair-skill
---

# BizyAir

Generate images, video and audio on BizyAir (bizyair.ai), run its community AI apps and workflows, browse the work gallery and the model hub, publish models, and look after the user's account.

Every action is `python3 scripts/cli.py <command>`, run from this skill's directory. The docs write it as `cli.py <command>`. For each request, open the one doc below that matches it and follow it.

## Reference index

| The user wants to | Open |
|---|---|
| Generate or edit images, video, or audio with a ModelZoo model (including dedicated editing tools); view menus; look up a ModelZoo model or price | [references/modelzoo.md](references/modelzoo.md) |
| Find, open or run a community AI app, or anything sent as a bizyair.ai app link or ID | [references/apps.md](references/apps.md) |
| Run several generations in one go | [references/batch.md](references/batch.md) |
| Check, resume or download a task that was already submitted | [references/tasks.md](references/tasks.md) |
| Recommend or compare models when the request leaves model choice open, or when the user asks for options | [references/model-selection.md](references/model-selection.md) |
| Write the prompt for any generation (read together with the doc above) | [references/prompts.md](references/prompts.md) |
| Find or export a ComfyUI workflow | [references/workflows.md](references/workflows.md) |
| Browse or search the work gallery, open a work, like or favorite it | [references/gallery.md](references/gallery.md) |
| Browse the model hub: LoRA, checkpoints, VAE and other models, and their versions | [references/model-hub.md](references/model-hub.md) |
| Publish local model files | [references/model-publish.md](references/model-publish.md) |
| Repost a model from Civitai, Hugging Face or ModelScope | [references/model-repost.md](references/model-repost.md) |
| Set up or check the API key; balance, top-up records, membership | [references/account.md](references/account.md) |
| See what they published, forked or generated; edit their public profile; notifications | [references/profile.md](references/profile.md) |

`cli.py upload <local file>` uploads a file and prints its URL. Use it only when a value must be a URL and no command takes the local file; the generation commands take local files with `--image`, `--audio` and `--video`.

## Generation paths and routing

BizyAir provides two execution paths for media generation, plus a batch runner that works on both:

- **ModelZoo (`modelzoo.md`)**: pay-per-run model APIs for images, video, audio, and dedicated editing tools, with explicit parameters and predictable per-run pricing.
- **Community AI apps (`apps.md`)**: ready-made ComfyUI-based apps published by BizyAir or the community, billed per GPU minute. Suited to specialized multi-step effects or apps the user names directly.
- **Batch runs (`batch.md`)**: parallel multi-task execution on a ModelZoo endpoint or an AI app when the user wants several independent outputs in one request.

Routing rules:

- Default to ModelZoo (`modelzoo.md`) for single-item generation and editing. Use an AI app (`apps.md`) only when the user names one, asks for an AI app, or sends a bizyair.ai app link or ID.
- ModelZoo endpoints span wide differences in cost, style, speed, and specialized capabilities, so judge how complete the user's intent is before spending. When key choices are still open (model, budget tier, style, or key output parameters), do not guess and submit: use your judgment on how to surface the decision in one turn (such as recommending 3 to 5 live models via `model-selection.md`, showing parameter cards, or both). When the user's intent is already clear (target is fixed, a single dedicated utility fits, or they asked you to pick and run directly), skip showing choices and proceed straight to execution.
- When ModelZoo has no dedicated endpoint, try a general image-edit endpoint with a clear prompt first. If ModelZoo still cannot do the job, tell the user why and search AI apps once (`apps.md`). If that finds nothing, ask for another keyword or a link.
- When the user wants multiple independent results in one go, use a batch (`batch.md`) instead of calling `modelzoo-run` or `run` in a loop.

## Command output rules

- Read commands print markdown by default. Show it as it is. With `--reply-format json` they print JSON instead; when it has a `reply_markdown`, show that as it is. A block marked as instructions for the agent is for you: follow it, do not show it.
- Link items with the `page_url` the output gives. If there is none, give no link; never build one from an ID.
- Exit codes: `0` done; `1` network, server or dependency failure; `2` bad input, nothing was sent; `3` a card was printed, nothing was submitted. `prefill` and `batch-prefill` print their cards with exit `0`.
- `cli.py <command> --help` lists the command's options. An unknown option or a bad value exits `2` with the command's usage.
- Never show the full API key, and do not repeat a key the user pasted. `check` prints a safe `key_prefix`.

## Execution approval and billing

- Decide whether to show the parameter card and pause based on user intent, rather than following a mechanical script. When the user's intent is already complete (the model, app, or dedicated utility is clear, parameters are clear or safely defaultable, and they asked to execute, publish, or edit their profile), print the card internally (exit 3) to verify parameters and cost, skip displaying the raw card, and run the same command with the confirmation flag (`--confirm-run`, `--confirm-publish`, or `--confirm`). Do not pause to ask "Shall I go ahead?": state in plain words what is running and what it costs.
- Show the decision to the user and wait before adding the confirmation flag when key choices remain open (model, budget, style, or parameters such as aspect ratio, resolution, or prompt), when the user only asked for quotes or options without asking to execute, or when the card differs from their request (a different model or app than named, or more runs).
- Do not resubmit because you dislike the result: show it and ask.
- If a run timed out or its outcome is unclear, check it with `modelzoo-status`, `status` or `batch-status` (`tasks.md`) instead of running it again. A timed-out task may still finish and charge.

## Cost and result reporting

Every generation command prints a `PRICE:` line on its card and a `RESULT:` line after the run. They are facts for you, not text for the user. Tell the user in plain words, using only those numbers. Always report prices, charges, and balances to the user in US dollars (`$`), never in internal `credits`.

- Before the run: which model and what it will cost. `estimate` gives one number; with `usage_based: true` the final amount depends on usage, so say so. `price_table`, `runtime` (AI apps, charged per GPU minute) and `unknown` give no single number: say how it is charged and that the exact amount comes after the run.
- After the run: on success, present the printed run summary card to the user (model or app name, endpoint or ID, prompt, submitted parameters, input files, elapsed time, cost and remaining balance in US dollars, and saved output files or links). Leave internal `request_id` and link expiry timestamps out of the completion card; mention `request_id` only when a run failed, timed out, or needs follow-up via `tasks.md`. `balance_change_usd` is the balance after the run minus the balance before, so money spent is negative; `balance_usd` is the balance left. Say so plainly when the balance is negative (`overdrawn`), when a timed-out run may still be charged (`timeout_may_still_charge`), when the cost could not be measured (`balance_unreadable`), or when the balance had not changed yet (the charge may post later; `wallet` shows it). A batch is costed once, from `batch-status`. If another paid task ran at the same time and `balance_change_usd` differs from the pre-run `PRICE:` quote, do not present the whole window change as this run's charge: state both the pre-run quote and the account balance change plainly.

Examples:

- "This runs Seedream 5.5 image edit. BizyAir quotes $0.053 (one reference image and one 2048×2048 output)."
- "This app is charged by running time, and BizyAir does not say which GPU it uses: from about $0.008 a minute (RTX 4090) to $0.042 a minute (H200). I'll tell you the exact amount afterwards."
- "Done in 7 s with Seedream 5.5. It cost $0.003; your balance is $0.064."
- "Done in about 2 minutes. It cost $0.079 and your balance is now -$0.016, so top up before the next run."
- "It failed on BizyAir's side (Server error). You were not charged; the balance is still $0.068."
