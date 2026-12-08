# Publishing models

Puts a new model on the user's own BizyAir account: uploading local model files, or reposting a model from Civitai, Hugging Face or ModelScope. To browse existing models, use the model hub module; to list the user's published models, use `my-profile published --kind model` from the account module.

## Commands

| Command | What it does | Key options | Effect |
|---|---|---|---|
| `cli.py model-publish -n <name> -t <type> -p <file> -b <base model>` | Uploads local model files and creates one model with one version per file. | `-n`/`--name` (required, at most 60 characters); `-t`/`--type` (required: `Checkpoint`, `VAE`, `UNet`, `LoRA`, `Controlnet`, `CLIP`, `Upscaler`, `Detection`, `Other`); `-p`/`--file` (required, repeatable, local `.safetensors` `.ckpt` `.pt` `.pth` `.bin` `.sft`, at most 200 GB); `-b`/`--base-model` (required, a platform dictionary value such as `FLUX.1 D` or `SDXL`); `-v`/`--version` (default `v1.0`); `-cover`/`--cover` (local jpg, jpeg, png, gif, webp, mp4, webm or mov, video at most 100 MB, or an http(s) URL; omitted: placeholder cover); `-i`/`--intro` (at most 5000 characters) or `--intro-path <text file>`; `--public` / `--private` (default private, applies to all versions); `--dry-run`; `--confirm-publish`; `--upload-concurrency` (1-8, default 6); `--restart-upload`; `--reply-format` (`markdown`, `json`) | writes account; free |
| `cli.py model-repost --source-url <url>` | Reposts an external model through the official `bizyair-community` tool, which downloads the source files and uploads them. | `--source-url` (required, a civitai.com, huggingface.co, modelscope.cn or modelscope.ai link); `--source` (`civitai`, `huggingface`, `modelscope`; inferred from the host); `-n`/`--name`; `-t`/`--type` (same values as model-publish); `-b`/`--base-model`; `--public` (default private); `--generate-covers` (text-to-image covers when the source has none); `--cover-model <model[,model]>` (needs `--generate-covers`); `--allow-nsfw-covers` (keep Mature cover images from the source); `--max-description-length` (default 5000); `--source-api-key` (for a private Civitai or Hugging Face source); `--work-dir`; `--concurrency`; `--fail-fast`; `--confirm-publish`; `--reply-format` (`markdown`, `json`) | writes account; charges only with `--generate-covers` |

## Publishing local model files

1. Get from the user: the file path(s), model name, type, and base model for each file. Optional: version names, cover, intro, public. If the type or base model is not stated, ask; do not guess from the file name.
2. Print the card: run the command without `--confirm-publish`. It exits 3 with `status: pending_confirmation` and lists name, type, and per version the file, size, base model, cover, intro length and visibility. Show it to the user.
3. If the base model value or name availability is uncertain, run the same command with `--dry-run`. It uploads nothing and adds `name_exists` and, if the base model is unknown, `base_model_warning` with the allowed values. It reads each whole file first, so it is slow on large files.
4. After the user confirms, run the same command with `--confirm-publish`.
5. Relay the model name, versions and `page_url` from the output, and say the model is under review.

Several versions in one model: repeat `-p`. `-b`, `-v`, `-cover` and `-i` then take one value shared by all versions, or exactly one value per `-p` in the same order.

```bash
python3 scripts/cli.py model-publish -n mymodel -t Checkpoint \
  -p a.safetensors -b SDXL -v v1 -cover c1.jpg -i "First version" \
  -p b.safetensors -b "SD 1.5" -v v2 -cover c2.jpg -i "Second version"
```

## Reposting from Civitai, Hugging Face or ModelScope

1. Use the page link the user gave. A Civitai link may carry `?modelVersionId=<id>` to take one version. A Hugging Face repo link takes each top-level weight file as a version; a `/tree/<rev>/<folder>` link takes a folder; a `/blob/<rev>/<file>` link takes one file.
2. Print the card: run without `--confirm-publish` (exit 3). Show it to the user. Pass `-t` and `-b` when the user knows them.
3. After the user confirms, run the same command with `--confirm-publish`. It takes minutes for large files.
4. If the output has `error: BINARY_NOT_FOUND`, `bizyair-community` is not installed. Give the user the install command and wait for them to run it; never run it yourself. It works on macOS and Linux:
   `curl -fsSL https://storage.bizyair.ai/cli-community/install.sh | sh`
   An installed copy is updated with `bizyair-community upgrade`.
5. Read `status`:
   - `published`: relay `model.page_url` and say the model is under review.
   - `skipped`: a model with the same name and type already exists; nothing was published.
   - `failed`: read `hints` and `log_tail`, fix the options, and show a new card.

Common failures:
- `cannot infer base model`: add `-b` with a dictionary value.
- `no cover images`: the source has no usable images. Adding `--generate-covers` spends credits; ask the user first.
- `invalid --type`: use the exact spelling, for example `Controlnet`, not `ControlNet`.
- `Api key is invalid`: the key is wrong or lacks publish permission.

## Good to know

- Route by input: a local file goes to `model-publish`, a site link to `model-repost`. Each rejects the other's input with exit 2. Links on other hosts are not supported; if the user has the file locally, use `model-publish`.
- This skill cannot rename, edit, delete, add versions to, or change the visibility of a published model. Get name, type and visibility right on the card. The user makes later changes on bizyair.ai.
- After publishing, the model goes through platform review. Until approved it shows only on the user's own model page (`page_url`), not in community lists.
- Publishing costs no credits. Only `--generate-covers` spends credits: the card prints `PRICE:` with basis `unknown` and the confirmed run prints `RESULT:` with the measured cost, both on stderr.
- A model with the same name and type: `model-publish` refuses with exit 1, `model-repost` skips. Pick another `--name`, or the user deletes the old model on bizyair.ai.
- A base model not in the platform dictionary: `model-publish` refuses with exit 2 and lists the allowed values.
- Without a cover, `model-publish` makes a 1024x1024 placeholder showing type, base model, and the name only if it is ASCII. Suggest a real cover if the user cares how the page looks.
- Large uploads: progress prints to stderr. If an upload is interrupted, rerun the same command with `--confirm-publish` to resume. Add `--restart-upload` if resuming keeps failing; lower `--upload-concurrency` on a slow or unstable connection.
