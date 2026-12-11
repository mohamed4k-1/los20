#!/usr/bin/env python3
"""Apply LineageOS 20.0 Soong/ART debug-info size reduction patches for CI runners."""

from pathlib import Path
import sys


def replace_optional(path: Path, old: str, new: str, marker: str) -> None:
    if not path.is_file():
        print(f"[skip] {path}: file not found")
        return
    text = path.read_text(encoding="utf-8")
    if marker in text:
        print(f"[skip] {path}: already patched")
        return
    if old not in text:
        print(f"[skip] {path}: expected snippet not found, leaving untouched")
        return
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"[ok]   {path}: patched")


def patch_soong_debug_info(root: Path) -> None:
    """Use -gline-tables-only globally and in ART (keeps ARM CFI directives while saving disk)."""
    global_go = root / "build/soong/cc/config/global.go"
    old_go = '\t\t"-O2",\n\t\t"-g",\n\t\t"-fdebug-default-version=5",'
    new_go = '\t\t"-O2",\n\t\t"-gline-tables-only",'
    replace_optional(global_go, old_go, new_go, '"-gline-tables-only"')

    art_bp = root / "art/build/Android.bp"
    old_art = '        "-fno-rtti",\n        "-ggdb3",\n        "-Wall",'
    new_art = '        "-fno-rtti",\n        "-gline-tables-only",\n        "-Wall",'
    replace_optional(art_bp, old_art, new_art, '"-gline-tables-only"')


def patch_soong_memory(root: Path) -> None:
    """Bound Go heap growth and worker threads in soong_build for 16 GiB CI runners."""
    soong_go = root / "build/soong/ui/build/soong.go"
    old_env = '\t\tninjaEnv.Set("TOP", os.Getenv("TOP"))'
    new_env = (
        '\t\tninjaEnv.Set("TOP", os.Getenv("TOP"))\n'
        '\t\tninjaEnv.Set("GOGC", "25")\n'
        '\t\tninjaEnv.Set("GOMEMLIMIT", "12GiB")\n'
        '\t\tninjaEnv.Set("GOMAXPROCS", "2")'
    )
    replace_optional(soong_go, old_env, new_env, 'ninjaEnv.Set("GOGC"')


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    patch_soong_debug_info(root)
    patch_soong_memory(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
