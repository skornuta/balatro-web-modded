#!/usr/bin/env python3
"""
sanitize_fs.py -- Case-sensitivity auditor/fixer for a LÖVE (love.js) project.

Web servers and the Emscripten virtual file system are case-sensitive;
Windows/macOS development machines are not. A reference that resolves locally
("resources/shaders/crt.fs" -> CRT.fs) 404s or fails to open once deployed.

Philosophy: NEVER rename game files. Balatro derives runtime keys from
filenames (e.g. G.SHADERS['CRT'] is derived from resources/shaders/CRT.fs via
love.filesystem.getDirectoryItems), so lowercasing the tree would break
dynamic lookups. Instead this tool finds references whose case disagrees with
the file on disk and rewrites the reference.

Modes:
  scan      (default) Report every case mismatch, change nothing.
  --fix     Rewrite the offending string literals in .lua files to the exact
            case of the real file on disk.

Usage:
  python tools/sanitize_fs.py extracted
  python tools/sanitize_fs.py extracted --fix
"""

import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ASSET_EXTS = (
    ".png", ".jpg", ".jpeg", ".ogg", ".wav", ".mp3", ".fs", ".vs",
    ".ttf", ".otf", ".lua", ".txt", ".json", ".glsl", ".ogv",
)

# Modules provided by the LÖVE runtime itself (thread boot files etc.).
RUNTIME_MODULE_PREFIXES = ("love.", "love/", "bit", "luasteam", "https")

REQUIRE_RE = re.compile(r"""require\s*\(?\s*["']([A-Za-z0-9_./\-]+)["']""")
STRING_RE = re.compile(r"""["']([^"'\n]{3,200})["']""")

# Real top-level asset directories; only literals under these are checkable.
TOP_DIRS = ("resources/", "localization/", "engine/", "functions/")


def build_fs_index(root):
    """Map lowercase relpath -> actual relpath for every file; find collisions."""
    index = {}
    collisions = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            key = rel.lower()
            if key in index and index[key] != rel:
                collisions.append((index[key], rel))
            index.setdefault(key, rel)
    return index, collisions


def iter_lua_files(root):
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            if name.endswith(".lua"):
                yield os.path.join(dirpath, name)


def resolve(index, ref):
    """Return (status, actual). status: ok | case | missing."""
    ref = ref.lstrip("/")
    if os.path.isfile(ref):  # exact-case hit relative to cwd; unused, kept simple
        pass
    if ref.lower() in index:
        actual = index[ref.lower()]
        return ("ok", actual) if actual == ref else ("case", actual)
    # Concatenated path, e.g. "x/BlindChips.png" from scaling.."x/BlindChips.png":
    # suffix-match against real files and compare the tail's case.
    suffix = "/" + ref.lower()
    for key, actual in index.items():
        if key.endswith(suffix):
            tail = actual[-len(ref):]
            return ("ok", tail) if tail == ref else ("case", tail)
    return ("missing", None)


def candidates(source):
    """Yield (kind, referenced_path, is_require) from one lua source string."""
    for mod in REQUIRE_RE.findall(source):
        if mod.startswith(RUNTIME_MODULE_PREFIXES):
            continue
        path = mod.replace(".", "/") + ".lua"
        if path.startswith(TOP_DIRS) or "/" in path:
            yield "require", path
    for lit in STRING_RE.findall(source):
        low = lit.lower()
        if low.startswith(("http://", "https://", "twitch.tv")):
            continue
        if low.endswith(ASSET_EXTS) and (
            "/" in lit or lit.startswith(TOP_DIRS)
        ):
            yield "literal", lit
        elif lit.startswith(TOP_DIRS):
            yield "literal", lit  # directory prefix like "resources/textures/"


def check(root):
    index, collisions = build_fs_index(root)
    problems = {}  # (kind, ref, actual) -> set of lua files
    for lua in iter_lua_files(root):
        with open(lua, "r", encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        for kind, ref in candidates(src):
            status, actual = resolve(index, ref)
            if status == "case":
                problems.setdefault((kind, ref, actual), set()).add(lua)
    return problems, collisions


def apply_fixes(problems):
    per_file = {}
    for (kind, ref, actual), luas in problems.items():
        for lua in luas:
            per_file.setdefault(lua, set()).add((ref, actual))
    for lua, pairs in per_file.items():
        with open(lua, "r", encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        for old, new in pairs:
            if old.endswith(".lua"):
                # Also patch dotted require form: a/b/c.lua -> a.b.c
                src = src.replace(
                    old[:-4].replace("/", "."), new[:-4].replace("/", ".")
                )
            src = src.replace(old, new)
        with open(lua, "w", encoding="utf-8") as fh:
            fh.write(src)
        print("patched:", lua)
    return len(per_file)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    root = os.path.abspath(sys.argv[1].rstrip("/\\"))
    fix = "--fix" in sys.argv
    os.chdir(root)  # make resolve() paths root-relative

    problems, collisions = check(".")

    if collisions:
        print("CASE COLLISIONS (names identical except for case -- must rename):")
        for a, b in collisions:
            print("  ", a, "<->", b)

    if not problems:
        print("OK: every lua reference matches the on-disk case.")
        return

    print("Found %d case mismatch(es):" % len(problems))
    for (kind, ref, actual), luas in sorted(problems.items()):
        files = ", ".join(sorted(os.path.basename(f) for f in luas))
        print("  [%s] %r -> %r   (in %s)" % (kind, ref, actual, files))

    if fix:
        print()
        n = apply_fixes(problems)
        print("patched %d file(s)" % n)
    else:
        print("\nRe-run with --fix to rewrite these references in place.")


if __name__ == "__main__":
    main()
