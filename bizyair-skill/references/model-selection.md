# Model selection guide

BizyAir hosts hundreds of pay-per-run models that change frequently and differ sharply in price, output quality, speed, and specialized capabilities. Ground every model recommendation in live catalog data and the user's real tradeoffs, never in memorized model lists or guessed prices.

## Recommendation boundary

BizyAir charges per run, and endpoints for the same modality can differ by orders of magnitude in cost while producing very different visual styles or feature sets. Silently guessing on an open-ended request spends the user's money on tradeoffs they never chose; conversely, pausing to show options when the user already stated everything clearly adds friction.

- **Pause and surface choices when user intent is still open**: the user asks to generate or transform media without fixing key decisions (model, budget tier, style, or core output specs such as ratio, resolution, or duration). Use your judgment on how to present the choices (a 3 to 5 live model recommendation, parameter cards with quote and options, or a combination) so the user can decide before spending.
- **Skip model recommendations when the target is already clear**: the user already named a model or app, picked an option from your recommendations, asked you to pick a model for them, or requested a single-purpose utility where one dedicated endpoint clearly fits. Skip the model list and generate the quote card directly, then follow `SKILL.md` ("Execution approval and billing") to decide whether to show the price first or submit right away.

## Core selection dimensions

Evaluate live candidates across the dimensions that matter most to the user's goal:

1. **Task fit**: match the exact capability category first. Dedicated utilities beat general models for single-purpose operations, and specialized video or editing modes beat generic ones when the input matches them.
2. **Cost and iteration budget**: check live starting prices in US dollars (`min_price_usd` from `modelzoo-list --reply-format json` or picker output, or `modelzoo-price`). Treat `min_price_usd` in list output as a coarse filter only, since it can reflect optional add-ons or minimum billing units; always run `cli.py modelzoo-price <endpoint>` on shortlisted models before quoting or comparing prices to the user. Always report prices to the user in US dollars (`$`), never in internal `credits`. Factor in iteration cost when exploring drafts or running batches, because fast low-cost tiers and flagship tiers sit far apart in price.
3. **Specialized capabilities**: verify concrete capabilities in the endpoint's live `description` and category instead of inferring them from model names. Key dividers include text rendering accuracy, transparent RGBA or layered output, native synchronized audio, multi-reference character consistency, multi-shot control, and LoRA support.
4. **Output specifications**: verify hard parameter constraints in `modelzoo-detail` (`input_params`), such as resolution ceiling, aspect ratios, clip duration range, and reproducibility controls.
5. **Speed and iteration stage**: separate fast exploratory tiers from slower flagship delivery tiers when a model family offers both.
6. **Vendor or family preference**: when the user favors a specific ecosystem or visual lineage, filter live endpoints within that family and compare the newest official releases by capability and price.

## Live lookup workflow

1. Identify the 1 or 2 dimensions that drive the user's decision.
2. Query live endpoints with `cli.py modelzoo-list --reply-format json`, `cli.py pick-modelzoo-image "<keyword>"`, or `cli.py pick-modelzoo-video "<keyword>"`. Use `cli.py image-menu` or `cli.py video-menu` when the user asks for the curated menu.
3. Shortlist 3 to 5 genuinely distinct live candidates. Filter out older generations when a newer official release covers the same family at equal or lower cost, and skip near-duplicate variants.
4. Run `cli.py modelzoo-detail <endpoint>` or `cli.py modelzoo-price <endpoint>` on shortlisted candidates whenever exact parameters or pricing tiers affect the choice.

## Presentation format

Keep the recommendation concise so the user can decide in one reply:

- Present 3 to 5 options with clear positioning differences across cost, speed, quality, or specialized capability.
- For each option, state only the decision-critical facts: model name and endpoint, live starting price, core strengths or relevant parameter limits, and the tradeoff that makes it the right fit.
- When the creative direction is also open, state the default visual approach you plan to use in one short line so the user can either pick an option as-is or adjust style and format before you submit.
