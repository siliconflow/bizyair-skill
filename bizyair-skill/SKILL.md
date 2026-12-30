---
name: "bizyair-skill"
description: "Generate images, video and audio on BizyAir (bizyair.ai) and use the rest of the platform from the command line. Use when the user mentions BizyAir or bizyair.ai or sends a bizyair.ai link or app ID; wants to generate or edit images or video (text to image, image editing, background or watermark removal, outpainting, image to video) or make speech; wants to find or run a community AI app or ComfyUI workflow; browse or search the work gallery, or like or favorite a work; browse the model hub for LoRA, checkpoints and other models; publish a local model; or check their BizyAir balance, credits, membership, profile, notifications, or what they published, forked or generated."
license: MIT
metadata:
  homepage: https://www.bizyair.ai
  site: bizyair.ai
  upstream: https://github.com/siliconflow/bizyair-skill
---

# BizyAir

Generate images, video and audio on BizyAir (bizyair.ai), run its community AI apps and workflows, browse the work gallery and the model hub, publish models, and look after the user's account.

Every action is `python3 scripts/cli.py <command>`, run from this skill's directory. The docs write it as `cli.py <command>`. For each request, open the matching operation doc. When writing a prompt, also open the matching image or video prompt guide.

## Execution approval and billing

Every generation spends real balance from the user's account, and costs span a wide range: a single image edit may cost a few cents, while HD video or a batch can cost several dollars. Aim for a natural rhythm where unfamiliar spend is always transparent and follow-up iterations stay smooth.

Paid generation uses a two-step quote flow:

1. `cli.py modelzoo-run`, `cli.py run`, and `cli.py batch-run` validate inputs, fetch the live price, save a one-time `QUOTE_ID` (valid for 15 minutes), and exit `3` without charging.
2. `cli.py submit <quote_id>` executes that saved quote once and charges the account. For ModelZoo per-run quotes, `submit` re-checks the live price before charging and stops safely if the price increased or a previously missing price appeared; AI apps are billed by GPU runtime and finalized after completion.

After step 1, look at the exact model, parameters, and US dollar quote and ask yourself one question: **if this charged right now, would the model, scale, or price surprise the user?**

- **Pause and ask** (show the model, key parameters, and US dollar price, then wait for the user's reply before running `cli.py submit <quote_id>`): when the user has not settled on a model or app yet, when this is the first time this model or app's price comes up in the conversation, when the cost jumped noticeably (a pricier model, longer duration, higher resolution, or a batch), or when the user asked for options or a quote rather than execution.
- **State and submit** (tell the user the model and price in plain words and run `cli.py submit <quote_id>` right away): when the user already saw and accepted this model and price range in this conversation and is tweaking the prompt or generating another take, or when the user explicitly said to skip price checks or gave a budget that covers the quote.

When in doubt, ask first. This is the user's real money, and checking once is always welcome.

Other execution safeguards:

- For non-generation writes (`model-publish --confirm-publish`, `my-profile edit --confirm`), show the preview card and ask when anything is uncertain or unexpected; when the user clearly asked to apply the exact change, state what is being applied and pass the confirmation flag.
- If you dislike a generated result, show it and ask rather than running another paid generation on your own.
- If a run timed out or its outcome is unclear, check it with `modelzoo-status`, `status`, or `batch-status` (`tasks.md`). A timed-out task may still finish and charge, and a submitted `QUOTE_ID` cannot be replayed.

## Reference index

| The user wants to | Open |
|---|---|
| Generate or edit images, video, or audio with a ModelZoo model (including dedicated editing tools); view menus; look up a ModelZoo model or price | [references/modelzoo.md](references/modelzoo.md) |
| Find, open or run a community AI app, or anything sent as a bizyair.ai app link or ID | [references/apps.md](references/apps.md) |
| Run several generations in one go | [references/batch.md](references/batch.md) |
| Check, resume or download a task that was already submitted | [references/tasks.md](references/tasks.md) |
| Recommend or compare models when the request leaves model choice open, or when the user asks for options | [references/model-selection.md](references/model-selection.md) |
| Write a still image or image-editing prompt | [references/image-prompts.md](references/image-prompts.md) |
| Write a video or standalone audio prompt | [references/video-prompts.md](references/video-prompts.md) |
| Find a ComfyUI workflow | [references/workflows.md](references/workflows.md) |
| Browse or search the work gallery, open a work, like or favorite it | [references/gallery.md](references/gallery.md) |
| Browse the model hub: LoRA, checkpoints, VAE and other models, and their versions | [references/model-hub.md](references/model-hub.md) |
| Publish local model files | [references/model-publish.md](references/model-publish.md) |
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
- ModelZoo endpoints span wide differences in cost, style, speed, and specialized capabilities, so judge how complete the user's intent is before spending. When key choices are still open (model, budget tier, style, or key output parameters), surface the decision in one turn (such as recommending 3 to 5 live models via `model-selection.md`, showing parameter cards, or both). When the user's intent is already clear (target is fixed, a single dedicated utility fits, or they asked you to pick and run), skip showing a model menu and generate the quote card directly, then follow Execution approval and billing above before submitting.
- When ModelZoo has no dedicated endpoint, try a general image-edit endpoint with a clear prompt first. If ModelZoo still cannot do the job, tell the user why and search AI apps once (`apps.md`). If that finds nothing, ask for another keyword or a link.
- When the user wants multiple independent results in one go, use a batch (`batch.md`) instead of calling `modelzoo-run` or `run` in a loop.

## Command output rules

- Read commands print markdown by default. Show it as it is. With `--reply-format json` they print JSON instead; when it has a `reply_markdown`, show that as it is. A block marked as instructions for the agent is for you: follow it, do not show it.
- Link items with the `page_url` the output gives. If there is none, give no link; never build one from an ID.
- Exit codes: `0` done; `1` network, server or dependency failure; `2` bad input, nothing was sent; `3` a card was printed, nothing was submitted. `prefill` and `batch-prefill` print their cards with exit `0`.
- `cli.py <command> --help` lists the command's options. An unknown option or a bad value exits `2` with the command's usage.
- Never show the full API key, and do not repeat a key the user pasted. `check` prints a safe `key_prefix`.

## Cost and result reporting

Every generation command prints `PRICE:`, `QUOTE_ID:`, `STATUS:`, and `NEXT:` lines on its card and a `RESULT:` line after the run. They are facts and instructions for you, not text for the user. Tell the user in plain words, using only those numbers. Always report prices, charges, and balances to the user in US dollars (`$`), never in internal `credits`.

- Before the run: which model and what it will cost. `estimate` gives one number; with `usage_based: true` the final amount depends on usage, so say so. `price_table`, `runtime` (AI apps, charged per GPU minute) and `unknown` give no single number: say how it is charged and that the exact amount comes after the run.
- After the run: on success, present the printed run summary card to the user (model or app name, endpoint or ID, prompt, submitted parameters, input files, elapsed time, cost and remaining balance in US dollars, and saved output files or links). Leave internal `request_id` and link expiry timestamps out of the completion card; mention `request_id` only when a run failed, timed out, or needs follow-up via `tasks.md`. `balance_usd` is the balance left. `balance_change_usd` (the account balance change over the run window, negative when money is spent) is emitted only on `Success`, and omitted on `Failed` or `Timeout`. On ModelZoo `Success` runs, `quoted_usd` gives this run's quote and the printed summary card already separates the run quote from the account wallet change; follow the card directly. Say so plainly when the balance is negative (`overdrawn`), when a timed-out or unknown-status run may still be charged (`timeout_may_still_charge` or `status_unknown_may_still_charge`), or when the balance could not be read (`balance_unreadable`). A batch is costed once, from `batch-status`.

Examples:

- "This runs Seedream 5.5 image edit. BizyAir quotes $0.053 (one reference image and one 2048×2048 output)."
- "This app is charged by running time, and BizyAir does not say which GPU it uses: from about $0.008 a minute (RTX 4090) to $0.042 a minute (H200). I'll tell you the exact amount afterwards."
- "Done in 7 s with Seedream 5.5. It cost $0.003; your balance is $0.064."
- "Done in about 2 minutes. It cost $0.079 and your balance is now -$0.016, so top up before the next run."
- "It failed on BizyAir's side (Server error). You were not charged; the balance is still $0.068."
