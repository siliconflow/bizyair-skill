<p align="center">
  <img src="bizyair-skill/assets/hero.webp" alt="BizyAir Skill — Make it. Just ask." width="100%">
</p>

<h1 align="center">BizyAir Skill</h1>

<p align="center"><strong>Create images, videos, and audio with your agent in natural language.</strong></p>
<p align="center">One prompt in. Transparent pricing. Finished files saved locally.</p>

---

BizyAir turns your agent into a creative studio. Describe what you want in natural language. It selects a suitable
model, fills in the parameters, shows transparent pricing in US dollars, waits for the result, and saves the finished
file locally with a full run summary.

No model shopping. No prompt engineering. No surprise reruns.

## Core capabilities

| Area | What you can do |
|---|---|
| Image generation | Text-to-image, image-to-image, editing, background removal, canvas expansion, watermark removal |
| Video generation | Text-to-video, image-to-video, first/last frame, audio-driven and multi-shot video |
| Audio generation | Natural voiceovers, voice cloning, sound effects, and music |
| Models, AI apps & workflows | Direct access to 300+ live models, community AI apps, ComfyUI workflows, and batch runs |

Also supports balance and billing checks, browsing the works gallery, and publishing models. The catalog updates live,
and the agent picks from what is online.

## Example prompts

| You say | You get |
|---|---|
| “Remove the background. Keep only the sofa.” | A clean cutout, ready for a listing or a deck. |
| “Expand this photo to 16:9 without changing the room.” | A wider shot with matched edges. |
| “Give this product photo a clean studio look.” | A brighter, retouched e-commerce image. |
| “Turn this still into a five-second cinematic clip.” | A short video. |
| “Read this script in a warm, natural voice.” | A voiceover file. |
| “Make a cyberpunk cat poster.” | An image from scratch. |
| “What can I use for image style transfer?” | Live model options first, with an offer to check AI apps and workflows. |

You can name a specific model, or simply describe the outcome and let the agent choose across 300+ live models,
community AI apps, and ComfyUI workflows.

## Many models, one skill

<p align="center">
  <img src="bizyair-skill/assets/model-shelf.svg" alt="Seedream 5.5, FLUX 3, Nano Banana 3, Qwen Image 3.0, Midjourney V8.2, GPT Image 2.6, Kling 4.0, Veo 3.1, Wan 2.7, Seedance 2.0, Vidu Q4, PixVerse V6, MiniMax Voice, Tripo 3D, plus 300+ more models, AI apps, and workflows." width="100%">
</p>

Choose from 300+ live models — including **Seedream 5.5**, **FLUX 3**, **Nano Banana 3**, **Qwen Image 3.0**,
**Midjourney V8.2**, **GPT Image 2.6**, **Kling 4.0**, **Veo 3.1**, **Wan 2.7**, **Seedance 2.0**, **Vidu Q4**,
**PixVerse V6**, **MiniMax Voice**, and **Tripo 3D** — alongside community AI apps and ComfyUI workflows.

## Workflow

<p align="center">
  <img src="bizyair-skill/assets/how-it-works.svg" alt="How BizyAir works: ask in natural language, see model and price, run in cloud, receive saved file." width="100%">
</p>

Clear pricing before money is spent, and one confirmation per run.

## Key highlights

**Natural language in, full parameters out.**  
Describe your goal in natural language. The agent selects a matching model or app, crafts the prompt, and fills in
the parameters. You can steer the direction or iterate across versions at any time.

**Intent-aware confirmation and transparent US dollar pricing.**  
When your request is already clear and ready to execute, the agent states the chosen model and price and runs right
away. When choices remain open (model, budget, style, or parameters) or you only ask for options and quotes, the agent
shows a parameter card and waits for your confirmation before spending.

**One confirmation, one run.**  
The agent never silently reruns a paid task on its own. Each new revision saves as a separate versioned file so
earlier results are preserved.

**Automatic download, run summary, and resumable tasks.**  
The agent waits for completion, downloads outputs locally, and reports the model, prompt, parameters, elapsed time,
and cost. If a session disconnects, the task can be resumed by request ID without paying twice.

## Batch generation

Need a full set of variations? Provide one brief and a list of prompts or input images using the same model or app.

- **Parallel execution** — submits multiple tasks together across models or AI apps, with higher concurrency for
  BizyAir members.
- **Isolated per-task results** — each task gets its own status and output folder; a single failure leaves completed
  results intact, and inspecting or resuming a batch never re-charges finished tasks.
- **Single approval card** — review one combined confirmation card before the batch starts, then check progress
  whenever convenient.

## Quick install

Copy this to your agent:

> Install the BizyAir skill in this folder into my agent's skills directory, then run `scripts/cli.py check`
> to verify that `BIZYAIR_API_KEY` is configured.

Set `BIZYAIR_API_KEY` in your own shell or system environment (`export BIZYAIR_API_KEY="sk-..."` on
macOS/Linux; `setx BIZYAIR_API_KEY "sk-..."` on Windows), or save the key to `~/.config/bizyair/api_key`
(`chmod 600`; `%APPDATA%\bizyair\api_key` on Windows) if your agent tool strips environment variables. Never
store your API key inside the skill folder or paste it into a public chat.

### First prompt

Attach a photo and say:

> Make the background a warm beige studio, keep the product exactly as it is.

Or start from scratch:

> Make a quiet editorial photo of a ceramic cup on a linen table, morning light, no text.

## Requirements

- **BizyAir account and API key:** requires an account at [bizyair.ai](https://www.bizyair.ai) with `BIZYAIR_API_KEY`
  set in your environment or saved in `~/.config/bizyair/api_key`; usage is billed in US dollars (`$`).
- **Python runtime:** Python 3.9+ (3.10+ recommended), standard library only with zero `pip install` dependencies.
- **Compatible agent:** any AI agent capable of loading a skill folder and running local shell commands.
- **Local storage:** outputs are saved locally; remote download URLs expire, so keep your downloaded files.
- **No remote cancel:** the public API has no cancel endpoint; if a submit response is unclear, the agent checks task
  status before retrying to prevent duplicate charges.

## Developer reference

<details>
<summary>Commands, configuration, key scope, and execution rules</summary>

### Common commands

```bash
# Validate the install and BIZYAIR_API_KEY
python3 scripts/cli.py check

# Show featured image models
python3 scripts/cli.py image-menu

# Find an endpoint, preview the card, then run after confirmation
python3 scripts/cli.py pick-modelzoo-image "remove background"
python3 scripts/cli.py modelzoo-run <endpoint> --param image_urls="https://..."
python3 scripts/cli.py modelzoo-run <endpoint> --param image_urls="https://..." --confirm-run

# Inspect and run an AI app (card first, then --confirm-run)
python3 scripts/cli.py info <id-or-url>
python3 scripts/cli.py run <id-or-url> --image ./input.jpg
python3 scripts/cli.py run <id-or-url> --image ./input.jpg --confirm-run

# Resume or download a task
python3 scripts/cli.py status <request_id>
python3 scripts/cli.py outputs <request_id> -o ./results
```

### Configuration

Set your BizyAir API key via `BIZYAIR_API_KEY`, or store it in a private per-user key file (API keys are never read from `config.json`):

```bash
# macOS / Linux: environment variable (add to ~/.zshrc or ~/.bashrc to persist)
export BIZYAIR_API_KEY="sk-..."

# macOS / Linux: private key file (works even in agent tools that strip *_API_KEY env vars)
mkdir -p ~/.config/bizyair && chmod 700 ~/.config/bizyair
printf '%s\n' 'sk-...' > ~/.config/bizyair/api_key && chmod 600 ~/.config/bizyair/api_key

# Windows PowerShell (environment variable or %APPDATA%\bizyair\api_key)
$env:BIZYAIR_API_KEY="sk-..."
setx BIZYAIR_API_KEY "sk-..."
```

Optional non-secret settings (such as `batch` limits or `client.lang`) can live in `config.json` in the skill root:

```json
{
  "client": {
    "lang": "en"
  }
}
```

Other environment overrides include `BIZYAIR_OUTPUT_DIR` and `BIZYAIR_STATE_DIR`.
Point requests at a staging or proxy host with `BIZYAIR_API_HOST`, `BIZYAIR_META_HOST`, `BIZYAIR_PRICING_HOST` and
`BIZYAIR_FINANCE_HOST` (or `client.api_host`, `meta_host`, `pricing_host`, `finance_host`); `BIZYAIR_LANG` sets the
request language. Long batch lists can be passed via `--batch-json-file` with atomic status writes and worker watchdog
monitoring; see [`references/batch.md`](bizyair-skill/references/batch.md).

### Execution rules and key scope

- **No key:** menus, `browse`, `models`, `model-types`, `search`, `search-workflows`, `pick-image` / `pick-video`,
  `batch-status`.
- **Key required:** task runs (`run`, `prefill`, `modelzoo-run`, batch), account reads/writes, `upload`,
  `status` / `outputs`, `download-workflow`.
- **Public but skill-gated:** `gallery*` reads, `modelzoo-list/detail/price`, `pick-modelzoo-*`, `info`,
  `model-detail`, `app-md`, `modelzoo-md` (the skill requires a key by default as a safety guard).
- One confirmation authorizes one submission; automatic app-submit retry is disabled (`WEBAPP_RETRY_LIMIT=0`).
- If a response is missing, check `status`, `modelzoo-status`, or `batch-status` before resubmitting.
- AI-app search and workflow search are capped at one round per source.
- Command output, menus, and reports default to English while the agent replies in the user's language.

For the module map read [`bizyair-skill/SKILL.md`](bizyair-skill/SKILL.md); every command is in the
[`references/`](bizyair-skill/references/) folder.

</details>

## License

MIT
