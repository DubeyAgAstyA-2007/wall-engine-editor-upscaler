# Security

## Reporting a problem

Please **do not** open a public issue for a security problem. Use GitHub's private reporting instead:
**Security** tab → **Report a vulnerability**.

Useful things to include: what is affected, steps to reproduce, and the version you used.

## What counts

- A way to make the app download or run something other than the files listed in `models.json`.
- A way for a wallpaper or model file to write outside the app's own folders.
- A change to `models.json` that would point users at an unsafe download.

## How the app protects you

- Model and tool downloads are https only and are checked against size and SHA hashes before use.
- File names from `models.json` are checked so they cannot leave the models folder.
- The app never uploads your wallpapers or files anywhere.

## Supported versions

Only the latest release gets fixes.
