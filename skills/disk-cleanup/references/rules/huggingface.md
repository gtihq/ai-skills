# Hugging Face cache

Models and datasets from the Hugging Face Hub are listed one by one, so the user can keep the ones they run.

| Finding | Level | Action |
|---------|-------|--------|
| Transfer cache (`xet`) | safe | Emptied; the next download rebuilds it |
| Unfinished downloads older than 2 days | safe | The `.incomplete` files are deleted |
| Old revisions, and shared files no model uses | aggressive, never automatic | `hf cache prune` |
| Each cached model, dataset, or space | yolo | `hf cache rm <type>/<name>` |
| Processed datasets (`datasets`) and library assets (`assets`) | yolo | Emptied |

## Where it is

`HF_HUB_CACHE` (or the older `HUGGINGFACE_HUB_CACHE`), else `hub` inside `HF_HOME`, else `~/.cache/huggingface/hub`. On Windows that is `%USERPROFILE%\.cache\huggingface\hub`.

## Rules

- **The login stays.** `token` and `stored_tokens` live in the same folder. They are credentials: never deleted, and the cleaner refuses to empty any folder that holds them.
- **Never delete a model folder by hand.** Since version 2 of `huggingface_hub`, large files are stored once in `hub/blobs` and the model folders only link to them, so deleting the folder frees almost nothing. `hf cache rm` also removes the shared files nobody else uses.
- **Sizes are what each model really frees.** A file two models share is not counted for either; it goes with the last one.
- **Without the `hf` command** (`huggingface_hub` 1.0 or newer), models with shared files are only reported. Offer `pip install -U huggingface_hub`; do not install it without the user's yes.
- **Ask which models are in use.** The scan knows when each was downloaded, not when it was last used.
- **A model may not come back.** Repositories are removed, made private, or gated. For one the user trained or cannot find on the Hub, copy it elsewhere first.
- Never prune while something is downloading.
