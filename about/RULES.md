# Rules for every change

## UI rules

- **No hard-coded colours.** Use the theme tokens (`theme.tokens()`), never `#ffffff` or `QColor("red")` in a widget.
- **No fixed pixel sizes** for buttons, labels, cards or inputs. Size from the font metrics plus padding, so it works at 100% to 200% Windows display scaling.
- **Rows must wrap.** Use `FlowLayout` for rows of buttons or chips. Buttons never overflow or get cut off.
- **Text must wrap** and the window must stay usable at its minimum size, with a scroll bar if the content is tall.
- **Contrast:** body text at least 4.5:1, large or accent text at least 3:1, in all four looks (Cyberpunk and One UI, each dark and light).
- **Menus and pop-ups** stay inside the screen.
- Every setting that changes the look must update live and be saved.

## Safety rules

- **Never delete or overwrite the user's wallpapers** unless they turned on that option, and always ask first for anything that cannot be undone (for example "Delete all models" shows a confirmation).
- **Downloads:** https only, check size and hash, and write to a temporary file before moving it into place.
- **File names from the internet** (for example in `models.json`) must be validated so they cannot leave the models folder.
- **No telemetry** and no uploading of user files. The only network use is downloading models, FFmpeg and the model list.
- **Tests never download** models or FFmpeg and never touch real settings (use the environment variables in [ARCHITECTURE.md](ARCHITECTURE.md)).
- **No secrets or personal data** in the repository: no tokens, no e-mail addresses, no Windows user name in a path.

## Core pipeline rules

- `we_tex.py`, `we_unpack.py` and `we_convert.py` are protected. Change them only to fix a real bug you can reproduce, and say so in the pull request.
- The core (`source/core`) must not import anything from `weq`.
- Keep the UI thread free: use `run_in_pool` or a runner for anything slow.

## Code style

- Plain, readable Python 3.11. Short functions and clear names.
- Comment the **why**, not the what.
- Prefer the standard library and the packages already in `source/requirements.txt`. Adding a dependency needs a good reason.
- One change per pull request.

## Licensing rules

- The project is PolyForm Noncommercial 1.0.0. Do not add code that has an incompatible license.
- AI models are **never** added to the repository. Add a link, author and license to `models.json` and `MODELS.md` instead.
- Keep credits for third-party work in `MODELS.md`.
