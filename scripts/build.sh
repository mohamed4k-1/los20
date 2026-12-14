#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROM_DIR="${1:?Usage: build.sh <rom_dir>}"
PRECHECK_TARGETS="${PRECHECK_TARGETS:-}"
DEVICE_CODENAME="${DEVICE_CODENAME:-karatep}"
BUILD_TARGET="${BUILD_TARGET:-bacon}"
BUILD_TYPE="${BUILD_TYPE:-userdebug}"
WITH_DEXPREOPT_FLAG="${WITH_DEXPREOPT_FLAG:-false}"

cd "$ROM_DIR"

echo "==> Capturing pinned manifest snapshot before pruning .repo..."
if [[ -f .repo/repo/repo ]]; then
    python3 .repo/repo/repo manifest -o .build-manifest-snapshot.xml -r
else
    repo manifest -o .build-manifest-snapshot.xml -r
fi

echo "==> Pruning unused directories to maximize GitHub runner disk space..."
rm -rf .repo
mkdir -p .repo/repo
cat > .repo/repo/repo << 'PY'
#!/usr/bin/env python3
from pathlib import Path
print((Path(__file__).resolve().parents[2] / ".build-manifest-snapshot.xml").read_text(), end="")
PY
chmod +x .repo/repo/repo
rm -rf prebuilts/*/darwin-x86 prebuilts/clang/host/darwin-x86 \
       prebuilts/gcc/darwin-x86 prebuilts/gdb/darwin-x86 prebuilts/python/darwin-x86 \
       prebuilts/abi-dumps/vndk/*/ \
       developers pdk
rm -rf hardware/qcom-caf/msm8953 hardware/qcom-caf/msm8996/display \
       hardware/qcom-caf/msm8998 hardware/qcom-caf/sdm660 \
       hardware/qcom-caf/sdm845 hardware/qcom-caf/sm8150 \
       hardware/qcom-caf/sm8250 hardware/qcom-caf/sm8350 \
       hardware/qcom-caf/sm8450 hardware/qcom-caf/sm8550

ACTIVE_CLANG="$(sed -nE 's/^[[:space:]]*ClangDefaultVersion[[:space:]]*=[[:space:]]*"([^"]+)".*/\1/p' build/soong/cc/config/global.go 2>/dev/null | head -n1 || true)"
if [[ -n "$ACTIVE_CLANG" ]] && [[ -d "prebuilts/clang/host/linux-x86/$ACTIVE_CLANG" ]]; then
    echo "==> Pruning unused host Clang toolchains (keeping ${ACTIVE_CLANG} and clang-stable)..."
    for d in prebuilts/clang/host/linux-x86/clang-*; do
        [[ -d "$d" ]] || continue
        base="$(basename "$d")"
        case "$base" in
            "$ACTIVE_CLANG"|clang-stable) ;;
            *) rm -rf "$d" ;;
        esac
    done
fi

ACTIVE_RUST="$(sed -nE 's/^[[:space:]]*RustDefaultVersion[[:space:]]*=[[:space:]]*"([^"]+)".*/\1/p' build/soong/rust/config/global.go 2>/dev/null | head -n1 || true)"
if [[ -n "$ACTIVE_RUST" ]] && [[ -d "prebuilts/rust/linux-x86/$ACTIVE_RUST" ]]; then
    echo "==> Pruning unused Rust toolchains (keeping ${ACTIVE_RUST})..."
    for vd in prebuilts/rust/linux-x86/1.*; do
        [[ -d "$vd" ]] || continue
        if [[ "$(basename "$vd")" != "$ACTIVE_RUST" ]]; then
            rm -rf "$vd"
        fi
    done
fi

echo "==> Top workspace directories after pruning:"
du -h --max-depth=2 . 2>/dev/null | sort -hr | head -n 15 || true
df -h .

export BUILD_USERNAME="${BUILD_USERNAME:-mohamed4k-1}"
export BUILD_HOSTNAME="github-actions"
RAW_USE_CCACHE="${USE_CCACHE:-auto}"
if [[ "$RAW_USE_CCACHE" == "auto" ]]; then
    if [[ " ${BUILD_TARGET} ${PRECHECK_TARGETS} " == *" systemimage"* ]] || [[ " ${BUILD_TARGET} ${PRECHECK_TARGETS} " == *" bacon"* ]]; then
        export USE_CCACHE=0
    else
        export USE_CCACHE=1
    fi
elif [[ "$RAW_USE_CCACHE" == "true" ]] || [[ "$RAW_USE_CCACHE" == "1" ]]; then
    export USE_CCACHE=1
else
    export USE_CCACHE=0
fi
export CCACHE_EXEC="${CCACHE_EXEC:-$(command -v ccache || true)}"
export CCACHE_DIR="${CCACHE_DIR:-/home/runner/.ccache}"
export CCACHE_COMPILERCHECK=content
export CCACHE_SLOPPINESS=time_macros,include_file_mtime,file_macro
export CCACHE_NOHASHDIR=1
export WITHOUT_CHECK_API=true
export SKIP_ABI_CHECKS=true

if [[ "$USE_CCACHE" == "1" ]] && [[ -n "$CCACHE_EXEC" ]]; then
    mkdir -p "$CCACHE_DIR"
    "$CCACHE_EXEC" -M 3.0G >/dev/null
    "$CCACHE_EXEC" -o compression=true -o compression_level=6 >/dev/null
    "$CCACHE_EXEC" -s || true
else
    echo "==> ccache disabled (USE_CCACHE=${USE_CCACHE}) to reserve /dev/root disk headroom."
fi

if [[ "$WITH_DEXPREOPT_FLAG" == "false" ]]; then
    export WITH_DEXPREOPT=false
fi

# Use all runner cores (-j4 on 4-vCPU runners, matching los19) while GOMEMLIMIT/GOGC/zram/14G swap bound Soong/LLD RAM.
NPROC="$(nproc --all)"
JOBS="${NPROC}"
export _JAVA_OPTIONS="${_JAVA_OPTIONS:--Xmx3g}"
export GOGC="${GOGC:-25}"
export GOMEMLIMIT="${GOMEMLIMIT:-12GiB}"
export GOMAXPROCS="${GOMAXPROCS:-2}"
echo "==> Building with -j${JOBS} (nproc=${NPROC}), _JAVA_OPTIONS=${_JAVA_OPTIONS}, GOGC=${GOGC}, GOMEMLIMIT=${GOMEMLIMIT}, GOMAXPROCS=${GOMAXPROCS}"
free -h || true

set +u
source build/envsetup.sh
lunch "lineage_${DEVICE_CODENAME}-${BUILD_TYPE}"

run_mka() {
    (
        while true; do
            sleep 45
            echo "[heartbeat $(date -u +%H:%M:%SZ)] $(free -h | awk '/Mem:|Swap:/{printf "%s %s/%s ", $1,$3,$2}')| DiskAvail $(df -BG --output=avail . | tail -1 | tr -d ' ')"
        done
    ) &
    local hb_pid=$!
    trap "kill ${hb_pid} 2>/dev/null || true" RETURN
    local rc=0
    if mka -j"${JOBS}" "$@" 2>&1 | python3 -u "${SCRIPT_DIR}/filter_mka_log.py"; then
        rc=0
    else
        rc=$?
    fi
    kill "${hb_pid}" 2>/dev/null || true
    wait "${hb_pid}" 2>/dev/null || true
    return "${rc}"
}

report_disk_summary() {
    local rc=$?
    echo "==> End-of-build disk summary (exit=${rc}):"
    df -h . || true
    if [[ -d out ]]; then
        du -h --max-depth=2 out 2>/dev/null | sort -hr | head -n 15 || true
    fi
    return "${rc}"
}
trap report_disk_summary EXIT

if [[ -f /swapfile_soong ]]; then
    echo "==> Generating Soong/Kati Ninja files before reclaiming /swapfile_soong..."
    run_mka --skip-ninja
    sudo swapoff /swapfile_soong
    sudo rm -f /swapfile_soong
    echo "==> Reclaimed /swapfile_soong (maximizing disk headroom for Ninja/packaging):"
    free -h || true
    df -h .
fi

if [[ -n "$PRECHECK_TARGETS" ]]; then
    echo "==> Building precheck targets first: ${PRECHECK_TARGETS} with -j${JOBS}"
    run_mka ${PRECHECK_TARGETS}
fi

echo "==> Building target: ${BUILD_TARGET} with -j${JOBS}"
run_mka ${BUILD_TARGET}

if [[ " ${BUILD_TARGET} " == *" vendorimage"* ]]; then
    echo "==> Verifying vendor VINTF manifest via checkvintf..."
    run_mka checkvintf
    "${ANDROID_HOST_OUT}/bin/checkvintf" --check-one \
        --dirmap "/vendor:${ANDROID_PRODUCT_OUT}/vendor" \
        --property ro.boot.product.vendor.sku=
fi

echo "==> Build finished. Disk usage:"
df -h .
if [[ "$USE_CCACHE" == "1" ]] && [[ -n "$CCACHE_EXEC" ]]; then
    "$CCACHE_EXEC" -s || true
fi
ls -lh out/target/product/${DEVICE_CODENAME}/*.img out/target/product/${DEVICE_CODENAME}/lineage-*.zip 2>/dev/null || true
