<p align="center">
  <img src="bizyair-skill/assets/hero.webp" alt="BizyAir Skill: Make it. Just ask." width="100%">
</p>

<h1 align="center">BizyAir Skill</h1>

<p align="center"><strong>Create images, videos, and audio with your agent in natural language.</strong></p>
<p align="center">One prompt in. Transparent pricing. Finished files saved locally.</p>

## Capabilities

| Area | What you can do |
|---|---|
| Image generation | Text-to-image, image-to-image, editing, background removal, canvas expansion, watermark removal |
| Video generation | Text-to-video, image-to-video, first/last frame, audio-driven and multi-shot video |
| Audio generation | Natural voiceovers, voice cloning, sound effects, and music |
| Models, AI apps & workflows | 300+ live models, community AI apps, and ComfyUI workflows |
| Batch generation | Run multiple prompts or inputs in parallel across models or AI apps, each saved to its own folder |

Also supports balance and billing checks, browsing the works gallery, and publishing models. The catalog updates live,
and the agent picks from what is online.

## Many models, one skill

<p align="center">
  <img src="bizyair-skill/assets/model-shelf.svg" alt="Seedream 5.5, FLUX 3, Nano Banana 3, Qwen Image 3.0, Midjourney V8.2, GPT Image 2.6, Kling 4.0, Veo 3.1, Wan 2.7, Seedance 2.0, Vidu Q4, PixVerse V6, MiniMax Voice, Tripo 3D, plus 300+ more models, AI apps, and workflows." width="100%">
</p>

Choose from 300+ live models, including **Seedream 5.5**, **FLUX 3**, **Nano Banana 3**, **Qwen Image 3.0**,
**Midjourney V8.2**, **GPT Image 2.6**, **Kling 4.0**, **Veo 3.1**, **Wan 2.7**, **Seedance 2.0**, **Vidu Q4**,
**PixVerse V6**, **MiniMax Voice**, and **Tripo 3D**, alongside community AI apps and ComfyUI workflows.

## Workflow

<p align="center">
  <img src="bizyair-skill/assets/how-it-works.svg" alt="How BizyAir works: ask in natural language, see model and price, run in cloud, receive saved file." width="100%">
</p>

## Quick install

Copy this to your agent:

> Install the BizyAir skill from https://github.com/siliconflow/bizyair-skill into my agent's skills directory,
> then run `scripts/cli.py check` to verify that `BIZYAIR_API_KEY` is configured.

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

- A [bizyair.ai](https://www.bizyair.ai) account and API key (billed in USD)
- Python 3.9+ (standard library only, no `pip install`)
- Any AI agent that can load skills and run local shell commands

## Developer reference

<details>
<summary>Commands, configuration, key scope, and execution rules</summary>

### Common commands

```bash
# Validate the install and BIZYAIR_API_KEY
python3 scripts/cli.py check

# Show featured image models
python3 scripts/cli.py image-menu

# Find an endpoint, generate a one-time quote card, then submit by QUOTE_ID
python3 scripts/cli.py pick-modelzoo-image "remove background"
python3 scripts/cli.py modelzoo-run <endpoint> --param image_urls="https://..."
python3 scripts/cli.py submit <quote_id>

# Inspect and run an AI app (quote card first, then submit by QUOTE_ID)
python3 scripts/cli.py info <id-or-url>
python3 scripts/cli.py run <id-or-url> --image ./input.jpg
python3 scripts/cli.py submit <quote_id>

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
- **Key required:** task runs (`run`, `prefill`, `modelzoo-run`, `batch-run`, `submit`), account reads/writes, `upload`,
  `status` / `outputs`.
- **Public but skill-gated:** `gallery*` reads, `modelzoo-list/detail/price`, `pick-modelzoo-*`, `info`,
  `model-detail`, `app-md`, `modelzoo-md` (the skill requires a key by default as a safety guard).
- Every paid run uses a one-time `QUOTE_ID` submitted via `cli.py submit <quote_id>`; paid submissions are never retried automatically.
- If a response is missing, check `status`, `modelzoo-status`, or `batch-status` before resubmitting.
- Workflow search uses one exact keyword. AI-app picking may try a few bounded keyword variants before it stops.
- Command output, menus, and reports default to English while the agent replies in the user's language.

For the module map read [`bizyair-skill/SKILL.md`](bizyair-skill/SKILL.md); every command is in the
[`references/`](bizyair-skill/references/) folder.

</details>

## License

MIT
