# External model reposting (Civitai, Hugging Face, ModelScope)

Use this to copy a model from one of those sites to the user's own account through the official `bizyair-community` tool. It is private by default. Reposting is free; only `--generate-covers` charges your balance. Needs an API key. For local files, go to `model-publish.md`.

## Steps

1. Use the page link the user gave. Civitai: a link with `?modelVersionId=<id>` takes that version only. Hugging Face: a repo link takes each top-level weight file as a version, a `/tree/<rev>/<folder>` link takes a folder, a `/blob/<rev>/<file>` link takes one file. ModelScope: the model page link.
2. Run `cli.py model-repost --source-url <link>` without `--confirm-publish`. It prints the card and exits 3. Add `-t` and `-b` if the user knows them. If you add `--generate-covers`, tell the user it charges their balance.
3. Add `--confirm-publish` to the same command. Large files take minutes.
4. If the output is `BINARY_NOT_FOUND`, `bizyair-community` is not installed. Give the user the install command from the output and let them run it. Never run it yourself. Rerun after they say it is installed.
5. Read `status` (`published`, `skipped` or `failed`) and relay the output. On `failed`, fix the flags from `hints` and print a new card.

## Key parameters

| Flag | Meaning |
|---|---|
| `--source-url` | Required. A civitai.com, huggingface.co, modelscope.cn or modelscope.ai link. |
| `--source` | `civitai`, `huggingface` or `modelscope`. Taken from the link if omitted. |
| `-n`, `--name` | Model name. |
| `-t`, `--type` | One of `Checkpoint`, `VAE`, `UNet`, `LoRA`, `Controlnet`, `CLIP`, `Upscaler`, `Detection`, `Other`, in any casing. |
| `-b`, `--base-model` | A platform base-model value such as `FLUX.1 D` or `SDXL`. |
| `--public` | Make it public. Default private. |
| `--generate-covers` | Make covers with a text-to-image model when the source has none. The only flag that charges your balance. |
| `--cover-model` | Cover model, one or comma-separated. Needs `--generate-covers`. |
| `--allow-nsfw-covers` | Keep Mature cover images from the source. |
| `--max-description-length` | Default 5000. |
| `--source-api-key` | Key for a private Civitai or Hugging Face source. |
| `--work-dir` | Working folder for the download. |
| `--concurrency` | Parallel transfers. |
| `--fail-fast` | Stop at the first failed version. |
| `--confirm-publish` | Run the repost. |
| `--api-key`, `--reply-format` | Key for this call; `markdown` (default) or `json`. |

## Error handling

- `cannot infer base model`: add `-b` with a platform value; ask the user if unsure.
- `no cover images`: the source has no usable image. Adding `--generate-covers` charges your balance, so ask the user first.

## Limitations

Rename, edit, delete, add versions to, or change the visibility of a published model. The user does that on bizyair.ai.
