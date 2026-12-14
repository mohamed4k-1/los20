#!/usr/bin/env python3
"""Apply LineageOS 20.0 Soong/ART/Rust debug-info (-g0) and CI memory limit patches."""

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
    """Strip DWARF debug info (-g0 / debuginfo=0) across C/C++, ART, and Rust to save CI disk."""
    global_go = root / "build/soong/cc/config/global.go"
    old_go = '\t\t"-O2",\n\t\t"-g",\n\t\t"-fdebug-default-version=5",'
    new_go = '\t\t"-O2",\n\t\t"-g0",'
    replace_optional(global_go, old_go, new_go, new_go)

    old_cc_prof = (
        '\t\t"-nostdlibinc",\n\n'
        "\t\t// Emit additional debug info for AutoFDO\n"
        '\t\t"-fdebug-info-for-profiling",'
    )
    new_cc_prof = (
        '\t\t"-nostdlibinc",\n\n'
        "\t\t// Profiling debug info disabled for CI disk space"
    )
    replace_optional(
        global_go,
        old_cc_prof,
        new_cc_prof,
        "// Profiling debug info disabled for CI disk space",
    )

    art_bp = root / "art/build/Android.bp"
    old_art = '        "-fno-rtti",\n        "-ggdb3",\n        "-Wall",'
    new_art = '        "-fno-rtti",\n        "-g0",\n        "-Wall",'
    replace_optional(art_bp, old_art, new_art, '        "-fno-rtti",\n        "-g0",')

    rust_go = root / "build/soong/rust/config/global.go"
    old_rust_dbg = '\t\t"-C debuginfo=2",'
    new_rust_dbg = '\t\t"-C debuginfo=0",'
    replace_optional(rust_go, old_rust_dbg, new_rust_dbg, new_rust_dbg)

    old_rust_prof = (
        '\t\t"-Z link-native-libraries=no",\n'
        "\t\t// Generate additional debug info for AutoFDO\n"
        '\t\t"-Z debug-info-for-profiling",'
    )
    new_rust_prof = (
        '\t\t"-Z link-native-libraries=no",\n'
        "\t\t// Profiling debug info disabled for CI disk space"
    )
    replace_optional(
        rust_go,
        old_rust_prof,
        new_rust_prof,
        "// Profiling debug info disabled for CI disk space",
    )

    ndk_lib_go = root / "build/soong/cc/ndk_library.go"
    old_ndk = "func canDumpAbi(config android.Config) bool {\n\tif runtime.GOOS == \"darwin\" {"
    new_ndk = (
        "func canDumpAbi(config android.Config) bool {\n"
        '\tif config.IsEnvTrue("SKIP_ABI_CHECKS") {\n'
        "\t\treturn false\n"
        "\t}\n"
        '\tif runtime.GOOS == "darwin" {'
    )
    replace_optional(ndk_lib_go, old_ndk, new_ndk, 'IsEnvTrue("SKIP_ABI_CHECKS")')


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


def patch_license_debug(root: Path) -> None:
    """Instrument build-license-metadata so any ckati error pinpoints the exact target/module."""
    defs_mk = root / "build/make/core/definitions.mk"
    old_def = (
        "define build-license-metadata\n"
        "$(strip \\\n"
        "  $(strip $(eval _dir := $(call license-metadata-dir))) \\\n"
        "  $(foreach t,$(sort $(ALL_0P_TARGETS)), \\\n"
        "    $(eval ALL_TARGETS.$(t).META_LIC := 0p) \\\n"
        "  ) \\\n"
        "  $(foreach t,$(sort $(ALL_NON_MODULES)), \\\n"
        "    $(eval ALL_TARGETS.$(t).META_LIC := $(call append-path,$(_dir),$(patsubst $(OUT_DIR)%,out%,$(t).meta_lic))) \\\n"
        "  ) \\\n"
        "  $(foreach t,$(sort $(ALL_NON_MODULES)),$(eval $(call non-module-license-metadata-rule,$(t)))) \\\n"
        "  $(foreach m,$(sort $(ALL_MODULES)),$(eval $(call license-metadata-rule,$(m)))) \\\n"
        "  $(eval $(call report-missing-licenses-rule)) \\\n"
        "  $(eval $(call report-all-notice-library-names-rule)) \\\n"
        "  $(eval $(call build-all-license-metadata-rule)))\n"
        "endef"
    )
    new_def = (
        "define build-license-metadata\n"
        "$(strip \\\n"
        "  $(info [lic-dbg] counts 0p=$(words $(ALL_0P_TARGETS)) nonmod=$(words $(ALL_NON_MODULES)) mods=$(words $(ALL_MODULES))) \\\n"
        "  $(strip $(eval _dir := $(call license-metadata-dir))) \\\n"
        "  $(foreach t,$(sort $(ALL_0P_TARGETS)), \\\n"
        "    $(info [lic-dbg] s1:$(t))$(eval ALL_TARGETS.$(t).META_LIC := 0p) \\\n"
        "  ) \\\n"
        "  $(info [lic-dbg] s1-done) \\\n"
        "  $(foreach t,$(sort $(ALL_NON_MODULES)), \\\n"
        "    $(info [lic-dbg] s2:$(t))$(eval ALL_TARGETS.$(t).META_LIC := $(call append-path,$(_dir),$(patsubst $(OUT_DIR)%,out%,$(t).meta_lic))) \\\n"
        "  ) \\\n"
        "  $(info [lic-dbg] s2-done) \\\n"
        "  $(foreach t,$(sort $(ALL_NON_MODULES)),$(info [lic-dbg] s3:$(t))$(eval $(call non-module-license-metadata-rule,$(t)))) \\\n"
        "  $(info [lic-dbg] s3-done) \\\n"
        "  $(foreach m,$(sort $(ALL_MODULES)),$(info [lic-dbg] s4:$(m))$(eval $(call license-metadata-rule,$(m)))) \\\n"
        "  $(info [lic-dbg] s4-done) \\\n"
        "  $(info [lic-dbg] s5:report-missing)$(eval $(call report-missing-licenses-rule)) \\\n"
        "  $(info [lic-dbg] s5:report-all)$(eval $(call report-all-notice-library-names-rule)) \\\n"
        "  $(info [lic-dbg] s5:build-all)$(eval $(call build-all-license-metadata-rule)) \\\n"
        "  $(info [lic-dbg] s5-done))\n"
        "endef"
    )
    replace_optional(defs_mk, old_def, new_def, "[lic-dbg]")


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    patch_soong_debug_info(root)
    patch_soong_memory(root)
    patch_license_debug(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
