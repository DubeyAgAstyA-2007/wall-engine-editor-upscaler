# The model list (`models.json`)

The app does not bundle AI models. `models.json` in the repository root tells it which models exist and where to download them. The app reads the file from GitHub at start-up, so a change here reaches users without a new release.

**Order the app uses:** 1) the file from GitHub, 2) the last good copy it saved (`models_cache.json`), 3) the list built into the app.

## Fields

| Field | Meaning |
|---|---|
| `version` | Format number. Keep `1` |
| `engine` | `url` and `sha256` of the Real-ESRGAN ncnn Vulkan engine zip |
| `ffmpeg` | `url` and `sha256` of our FFmpeg zip; backups: `gyan_url` with `sha256_url` (its checksum file), then `mirror` with `mirror_sha256` |
| `urls` | Download address templates per source. `{filename}` is replaced by the file name |
| `mirrors` | Backup address templates per source |
| `hashes` | File name → `[size in bytes, git blob sha1]`, used to verify downloads |
| `catalog` | The models shown in Settings → Upscaler |

### One catalogue entry

| Key | Meaning |
|---|---|
| `id` | Unique, no spaces. Used as the folder and setting name |
| `label` | Name shown in the app |
| `use` | One short sentence about when to use it |
| `weight` | `Light`, `Medium` or `Heavy` |
| `mb` | Approximate download size |
| `scales` | Sizes the model supports, for example `[4]` or `[2, 3, 4]` |
| `files` | File names, or `[name, https link, sha256, size in bytes, parts]` for a file with its own link; `parts` (optional) means the file is stored as `name.001`, `name.002`, ... and joined after download |
| `source` | Which entry of `urls` to use (`engine zip`, `upscayl`, `custom`, or your own) |
| `author` | Who made the model (credit) |
| `license` | The license as stated on the official page |
| `page` | Link to the official page |

## Rules the app enforces

- Links must be `https`.
- File names must be plain names (no `..` or folders).
- Entries missing required keys are skipped; a bad entry cannot break the others.

## Checklist for a new model

1. The model is an image super-resolution model in **ncnn** format (`.param` + `.bin`).
2. Read the official page and copy the **author** and **license** exactly. If you cannot confirm the license, write "Not verified".
3. Do **not** upload the model to this repository. Link to the official download.
4. Add the file size and hash to `hashes`.
5. Add a row to [MODELS.md](../MODELS.md).
6. Run `python source/tests/test_catalogue.py`.
