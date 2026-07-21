#!/usr/bin/env python3
"""
build.py -- one-command web build pipeline for the Balatro love.js port.

Steps:
  1. Case-sensitivity audit   (tools/sanitize_fs.py)
  2. Strict Lua 5.1 syntax check (tools/luacheck)
  3. Repack extracted/ -> game.love
  4. love.js build -> web-build/
  5. Post-build patches:
     - inject Module["FS"] = FS into the love.js glue so index.html can
       flush IDBFS saves on an interval (stock glue only flushes on
       beforeunload, which browsers may cut short)
     - delete the unused stock theme/ folder
     - install our canvas-scaler index.html
     - drop a .nojekyll marker for GitHub Pages

Usage:  python tools/build.py
Run from the project root. Idempotent.
"""

import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTRACTED = os.path.join(ROOT, "extracted")
GAME_LOVE = os.path.join(ROOT, "game.love")
OUT = os.path.join(ROOT, "web-build")
GLUE = os.path.join(OUT, "love.js")

LOVEJS_CLI = os.path.join(ROOT, "tools", "lovejs", "node_modules", "love.js", "index.js")
TITLE = "Balatro"
MEMORY = "536870912"  # 512 MiB; keep in sync with INITIAL_MEMORY in web/index.html

FS_EXPORT_ANCHOR = "return Love.ready"
FS_EXPORT_SNIPPET = 'Module["FS"]=FS;'


def run(cmd, **kw):
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True, **kw)


def step_checks():
    run([sys.executable, os.path.join("tools", "sanitize_fs.py"), "extracted"])
    run(["node", os.path.join("tools", "luacheck", "check.js"), "extracted"])


def step_pack():
    print("+ packing game.love")
    with zipfile.ZipFile(GAME_LOVE, "w", zipfile.ZIP_DEFLATED) as z:
        for dp, _dn, fn in os.walk(EXTRACTED):
            for f in fn:
                p = os.path.join(dp, f)
                z.write(p, os.path.relpath(p, EXTRACTED))


def step_lovejs():
    run(["node", LOVEJS_CLI, "-t", TITLE, "-m", MEMORY, "game.love", "web-build"])


def step_patch_glue():
    with open(GLUE, "r", encoding="utf-8") as fh:
        src = fh.read()
    if FS_EXPORT_SNIPPET in src:
        print("= glue already exports FS, skipping patch")
        return
    if src.count(FS_EXPORT_ANCHOR) != 1:
        raise SystemExit(
            "glue anchor %r found %d time(s); love.js update changed the "
            "factory tail -- re-inspect web-build/love.js and update build.py"
            % (FS_EXPORT_ANCHOR, src.count(FS_EXPORT_ANCHOR))
        )
    src = src.replace(FS_EXPORT_ANCHOR, FS_EXPORT_SNIPPET + FS_EXPORT_ANCHOR)
    with open(GLUE, "w", encoding="utf-8") as fh:
        fh.write(src)
    print("+ injected", FS_EXPORT_SNIPPET, "into glue")


def step_cleanup_and_shell():
    theme = os.path.join(OUT, "theme")
    if os.path.isdir(theme):
        shutil.rmtree(theme)
        print("+ removed stock theme/")
    shutil.copyfile(os.path.join(ROOT, "web", "index.html"),
                    os.path.join(OUT, "index.html"))
    print("+ installed canvas-scaler index.html")
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    print("+ wrote .nojekyll")


def main():
    step_checks()
    step_pack()
    step_lovejs()
    step_patch_glue()
    step_cleanup_and_shell()
    print("BUILD_OK ->", OUT)


if __name__ == "__main__":
    main()
