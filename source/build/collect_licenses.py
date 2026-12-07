"""Copy the licence files of everything PyInstaller bundled into <app>/licenses.

Usage (build.ps1 runs this): python collect_licenses.py <pyinstaller work dir> <app dir>
"""
import ast
import pathlib
import re
import shutil
import sys
from importlib import metadata

work, app = map(pathlib.Path, sys.argv[1:3])
out = app / "licenses"
shutil.rmtree(out, ignore_errors=True)
shutil.copytree(pathlib.Path(__file__).parent / "licenses", out)  # Qt: its wheels carry no LGPL/GPL text
shutil.copy(pathlib.Path(sys.base_prefix) / "LICENSE.txt", out / "Python-LICENSE.txt")  # also OpenSSL, libffi, bzip2


def names(node):
    """Module / file names from a PyInstaller .toc (nested lists and tuples)."""
    if isinstance(node, tuple) and len(node) == 3 and all(isinstance(x, str) for x in node):
        yield node[0]
    elif isinstance(node, (list, tuple)):
        for item in node:
            yield from names(item)


tops = set()
for toc in work.rglob("*.toc"):
    for name in names(ast.literal_eval(toc.read_text(encoding="utf-8"))):
        tops.add(re.split(r"[\\/.]", name)[0])
owners = metadata.packages_distributions()
dists = {d for top in tops for d in owners.get(top, [])} | {"pyinstaller"}  # its bootloader is in the exe
if "win32" in tops:
    dists.add("pywin32")  # ships no top_level.txt, so packages_distributions() misses it
assert {"numpy", "onnxruntime", "psutil"} <= {d.lower() for d in dists}, f"toc parsing found only {sorted(dists)}"

for dist in sorted(dists, key=str.lower):
    copied = 0
    for f in metadata.files(dist) or []:
        if re.match(r"(?i)(licen[cs]e|copying|notice|thirdpartynotices)[^/]*(?<!\.py)(?<!\.pyc)$", f.name):
            target = out / dist / "_".join(p for p in f.parts if p not in ("..", "licenses"))
            target.parent.mkdir(exist_ok=True)
            shutil.copy(f.locate(), target)
            copied += 1
    info = metadata.metadata(dist)
    print(f"licence files: {dist} {info['Version']}: {copied}  ({info.get('License-Expression') or (info.get('License') or '?')[:60]})")
