# Authored By Certified Coders © 2025
import asyncio
import contextlib
import os


def _read_effective_cpus() -> float:
    """Detect cgroup v2/v1 CPU quota on PaaS (e.g. Koyeb 0.1 vCPU) before falling back to host CPU count."""
    host_cpus = float(os.cpu_count() or 1)
    try:
        if os.path.isfile("/sys/fs/cgroup/cpu.max"):
            with open("/sys/fs/cgroup/cpu.max", encoding="utf-8") as fp:
                raw = fp.read().strip().split()
            if len(raw) == 2 and raw[0].isdigit() and raw[1].isdigit() and int(raw[1]) > 0:
                return max(0.1, int(raw[0]) / int(raw[1]))
    except OSError:
        pass
    try:
        qp = "/sys/fs/cgroup/cpu/cpu.cfs_quota_us"
        pp = "/sys/fs/cgroup/cpu/cpu.cfs_period_us"
        if os.path.isfile(qp) and os.path.isfile(pp):
            with open(qp, encoding="utf-8") as fq, open(pp, encoding="utf-8") as fp:
                q = int(fq.read().strip())
                p = int(fp.read().strip())
            if q > 0 and p > 0:
                return max(0.1, q / p)
    except (OSError, ValueError):
        pass
    return host_cpus


def _is_low_ram_container() -> bool:
    with contextlib.suppress(OSError, ValueError):
        for p in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
            if os.path.isfile(p):
                with open(p, encoding="utf-8") as fp:
                    raw = fp.read().strip()
                if raw.isdigit() and 0 < int(raw) <= (600 * 1024 * 1024):
                    return True
    return False


CPU = os.cpu_count() or 1
EFFECTIVE_CPUS = _read_effective_cpus()
LOW_RESOURCE_HOST = EFFECTIVE_CPUS < 1.5 or _is_low_ram_container()
MAX_CONCURRENT = 2 if LOW_RESOURCE_HOST else min(4, max(2, int(EFFECTIVE_CPUS)))
FFMPEG_THREADS = "1" if LOW_RESOURCE_HOST else "2"
CHUNK_SIZE = 128 * 1024
YTDLP_TIMEOUT = 30
YOUTUBE_META_TTL = 600
YOUTUBE_META_MAX = 128
SEM = asyncio.Semaphore(MAX_CONCURRENT)
