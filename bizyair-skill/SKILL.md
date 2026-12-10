---
name: "bizyair-ai-skill"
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

## Where to go

| The user wants to | Open |
|---|---|
| Generate or edit an image, video or audio with a model: text to image, image editing, background or watermark removal, outpainting, image to video, text to speech; see the menus; look up a ModelZoo model or price | [references/modelzoo.md](references/modelzoo.md) |
| Find, open or run a community AI app, or anything sent as a bizyair.ai app link or ID | [references/apps.md](references/apps.md) |
| Run several generations in one go | [references/batch.md](references/batch.md) |
| Check, resume or download a task that was already submitted | [references/tasks.md](references/tasks.md) |
| Write the prompt for any generation (read together with the doc above) | [references/prompts.md](references/prompts.md) |
| Find or export a ComfyUI workflow | [references/workflows.md](references/workflows.md) |
| Browse or search the work gallery, open a work, like or favorite it | [references/gallery.md](references/gallery.md) |
| Browse the model hub: LoRA, checkpoints, VAE and other models, and their versions | [references/model-hub.md](references/model-hub.md) |
| Publish local model files | [references/model-publish.md](references/model-publish.md) |
| Repost a model from Civitai, Hugging Face or ModelScope | [references/model-repost.md](references/model-repost.md) |
| Set up or check the API key; balance, credits, membership | [references/account.md](references/account.md) |
| See what they published, forked or generated; edit their public profile; notifications | [references/profile.md](references/profile.md) |

`cli.py upload <local file>` uploads a file and prints its URL. Use it only when a value must be a URL and no command takes the local file; the generation commands take local files with `--image`, `--audio` and `--video`.

## Which way to generate

- Default to ModelZoo (`modelzoo.md`). Use an AI app only when the user names one, asks for one, or sends an app link or ID.
- When the user names no model, pick the one model that fits best yourself, a dedicated tool first, and go to the card. Show the menu or the candidate list only when the user asks to choose or asks for the menu.
- When ModelZoo has no dedicated endpoint, try a general image-edit endpoint with a clear prompt first. If that still cannot do it, tell the user why and search AI apps once. If that finds nothing, ask for another keyword or a link.

## Reading command output

- Read commands print markdown by default. Show it as it is. With `--reply-format json` they print JSON instead; when it has a `reply_markdown`, show that as it is. A block marked as instructions for the agent is for you: follow it, do not show it.
- Link items with the `page_url` the output gives. If there is none, give no link; never build one from an ID.
- Exit codes: `0` done; `1` network, server or dependency failure; `2` bad input, nothing was sent; `3` a card was printed, nothing was submitted. `prefill` and `batch-prefill` print their cards with exit `0`.
- `cli.py <command> --help` lists the command's options. An unknown option or a bad value exits `2` with the command's usage.
- Never show the full API key, and do not repeat a key the user pasted. `check` prints a safe `key_prefix`.

## Spending the user's money

- A request to generate, run, publish or change something is the user's yes. Print the card (exit 3), check it, then run the same command with the flag that proceeds (`--confirm-run`, `--confirm-publish`, `--confirm`). Do not ask again, and do not end your reply with "Shall I go ahead?": say what you are running and what it costs.
- Ask before that flag only when the user has not asked for the action (they asked what it would cost or which option to take), or when the card differs from what they asked for: another model or app than the one they named, or more runs.
- Do not resubmit because you dislike the result: show it and ask.
- If a run timed out or its outcome is unclear, check it with `modelzoo-status`, `status` or `batch-status` (`tasks.md`) instead of running it again. A timed-out task may still finish and charge.

## Cost and results

Every generation command prints a `PRICE:` line on its card and a `RESULT:` line after the run. They are facts for you, not text for the user. Tell the user in plain words, using only those numbers.

- Before the run: which model and what it will cost. `estimate` gives one number; with `usage_based: true` the final amount depends on usage, so say so. `price_table`, `runtime` (AI apps, charged per GPU minute) and `unknown` give no single number: say how it is charged and that the exact amount comes after the run.
- After the run: whether it worked, what it cost and the balance left. `balance_change_usd` is the balance after the run minus the balance before, so money spent is negative; `balance_usd` is the balance left. Say so plainly when the balance is negative (`overdrawn`), when a timed-out run may still be charged (`timeout_may_still_charge`), when the cost could not be measured (`balance_unreadable`), or when the balance had not changed yet (the charge may post later; `wallet` shows it). A batch is costed once, from `batch-status`. If another paid task ran at the same time, the measured cost may include it.

Examples:

- "This runs Seedream 5.5 image edit. BizyAir quotes $0.053 (one reference image and one 2048×2048 output)."
- "This app is charged by running time, and BizyAir does not say which GPU it uses: from about $0.008 a minute (RTX 4090) to $0.042 a minute (H200). I'll tell you the exact amount afterwards."
- "Done in 7 s with Seedream 5.5. It cost $0.003; your balance is $0.064."
- "Done in about 2 minutes. It cost $0.079 and your balance is now -$0.016, so top up before the next run."
- "It failed on BizyAir's side (Server error). You were not charged; the balance is still $0.068."
