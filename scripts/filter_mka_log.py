#!/usr/bin/env python3
"""Filter repetitive Ninja and compiler warning spam from stdout while preserving errors and progress."""

from collections import deque
import os
import re
import sys

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[mK]")
LIC_ITEM_RE = re.compile(r"^\[lic-dbg\] s[1-4]:")
NINJA_RE = re.compile(r"^\s*\[\s*(\d+)%\s+(\d+)/(\d+)\]\s*(.*)$")
ERROR_RE = re.compile(
    r"(^FAILED:|fatal error:|:\s*error:|error:\s|ninja: build stopped|"
    r"soong .*failed|^\*\*\*\s|Killed|Out of memory|No space left on device|Traceback )"
)
WARNING_RE = re.compile(r":\s*warning:")


def resource_snapshot() -> str:
    """Return compact Mem/Swap/Disk summary from /proc/meminfo and statvfs."""
    mem_total = mem_avail = swap_total = swap_free = 0
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                k, _, rest = line.partition(":")
                val = int(rest.strip().split()[0])
                if k == "MemTotal":
                    mem_total = val
                elif k == "MemAvailable":
                    mem_avail = val
                elif k == "SwapTotal":
                    swap_total = val
                elif k == "SwapFree":
                    swap_free = val
        st = os.statvfs(".")
        disk_avail_gb = (st.f_bavail * st.f_frsize) / (1024 ** 3)
        mem_used_gb = (mem_total - mem_avail) / (1024 ** 2)
        mem_tot_gb = mem_total / (1024 ** 2)
        swap_used_gb = (swap_total - swap_free) / (1024 ** 2)
        swap_tot_gb = swap_total / (1024 ** 2)
        return (
            f"[res] Mem {mem_used_gb:.1f}/{mem_tot_gb:.1f}GiB | "
            f"Swap {swap_used_gb:.1f}/{swap_tot_gb:.1f}GiB | "
            f"DiskAvail {disk_avail_gb:.1f}GiB\n"
        )
    except OSError:
        return ""


def filter_stream(in_stream, out_stream, step: int = 250) -> None:
    """Stream filtered build output from in_stream to out_stream without dropping errors."""
    last_pct = -1
    in_warning = False
    passthrough = False
    error_context = 0
    lic_ring: deque[str] = deque(maxlen=15)

    def flush_lic_ring() -> None:
        if lic_ring:
            out_stream.write("--- Last [lic-dbg] items before event ---\n")
            for item in lic_ring:
                out_stream.write(item)
            lic_ring.clear()

    for raw_line in in_stream:
        clean = ANSI_RE.sub("", raw_line)

        if LIC_ITEM_RE.match(clean):
            lic_ring.append(raw_line)
            continue

        if passthrough:
            out_stream.write(raw_line)
            out_stream.flush()
            continue

        if not WARNING_RE.search(clean) and ERROR_RE.search(clean):
            flush_lic_ring()
            in_warning = False
            error_context = 60
            if clean.startswith("FAILED:") or "ninja: build stopped" in clean or ("soong" in clean and "failed" in clean):
                passthrough = True
            out_stream.write(raw_line)
            out_stream.flush()
            continue

        m = NINJA_RE.match(clean)
        if m:
            in_warning = False
            pct = int(m.group(1))
            cur = int(m.group(2))
            total = int(m.group(3))
            if error_context > 0 or pct != last_pct or cur == 1 or cur == total or cur % step == 0:
                last_pct = pct
                out_stream.write(raw_line)
                if cur % 1000 == 0 or cur == total:
                    snap = resource_snapshot()
                    if snap:
                        out_stream.write(snap)
                out_stream.flush()
                if error_context > 0:
                    error_context -= 1
            continue

        if clean.startswith(("====", "####", "Package Complete:", "==> ")):
            in_warning = False

        if error_context > 0:
            error_context -= 1
            out_stream.write(raw_line)
            out_stream.flush()
            continue

        if WARNING_RE.search(clean):
            in_warning = True
            continue

        if in_warning:
            continue

        out_stream.write(raw_line)
        out_stream.flush()


def main() -> int:
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    filter_stream(sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
