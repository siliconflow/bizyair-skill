# Local model publishing

Use this to upload local weight files and create a new model on the user's own account. It is private by default and free. Needs an API key.

## Steps

1. Get from the user: the file path(s), the model name, the type, and the base model of each file. If the type or a base model is not stated, ask. Do not guess from the file name. Version name, cover, intro and public are optional.
2. Run `cli.py model-publish -n <name> -t <type> -p <file> -b <base model>` without `--confirm-publish`. It prints the card and exits 3. Check name, type, base model and visibility on the card: this CLI cannot edit them after publishing (post-publish edits happen on bizyair.ai).
3. If you are unsure the base model is valid or the name is free, run the same command with `--dry-run` first. It uploads nothing, reports `name_exists`, and lists the allowed values in `base_model_warning` when the base model is unknown. If either check cannot get an answer from BizyAir, the command exits 1 with `REMOTE_REQUEST_FAILED`. It reads each whole file, so it is slow on large files.
4. Add `--confirm-publish` to the same command. Progress prints while uploading.
5. Give the user the model name and the `page_url` the output prints. Newly published models still under review appear in `cli.py my-profile published --kind model` before showing in public `models` search.

Several versions in one model: repeat `-p`. `-b`, `-v`, `-cover` and `-i` then take either one value shared by all versions, or exactly one value per `-p` in the same order.

```bash
cli.py model-publish -n mymodel -t Checkpoint \
  -p a.safetensors -b SDXL -v v1 -cover c1.jpg -i "First version" \
  -p b.safetensors -b "SD 1.5" -v v2 -cover c2.jpg -i "Second version"
```

## Key parameters

| Flag | Meaning |
|---|---|
| `-n`, `--name` | Required. At most 60 characters. |
| `-t`, `--type` | Required. One of `Checkpoint`, `VAE`, `UNet`, `LoRA`, `Controlnet`, `CLIP`, `Upscaler`, `Detection`, `Other`, in any casing. |
| `-p`, `--file` | Required, repeatable. Local `.safetensors`, `.ckpt`, `.pt`, `.pth`, `.bin` or `.sft`, at most 200 GB. |
| `-b`, `--base-model` | Required for each file. A platform value such as `FLUX.1 D` or `SDXL`. |
| `-v`, `--version` | Version name. Default `v1.0`. |
| `-cover`, `--cover` | Local jpg, jpeg, png, gif, webp, mp4, webm or mov (video at most 100 MB), or an http(s) URL. Omitted: a placeholder cover is made. |
| `-i`, `--intro` / `--intro-path` | Intro text, or a UTF-8 text file that holds it; at most 5000 characters either way. |
| `--public` / `--private` | Visibility for all versions. Default private. |
| `--dry-run` | Check only, as in step 3. |
| `--upload-concurrency` | 1 to 8, default 6. Lower it on a slow connection. |
| `--restart-upload` | Start the upload over instead of resuming. |
| `--confirm-publish` | Submit. |
| `--api-key`, `--reply-format` | Key for this call; `markdown` (default) or `json`. |

## Limitations

Rename, edit, delete, add versions to, or change the visibility of a published model. The user does that on bizyair.ai.
