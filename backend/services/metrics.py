import os
import time
from collections import defaultdict
from typing import Dict, List, Any, Tuple

# Optional: CPU/RAM
try:
    import psutil  # type: ignore
    _PROC = psutil.Process(os.getpid())
    try:
        # Prime CPU% so nachfolgende Snapshots nicht 0 liefern
        _ = _PROC.cpu_percent(interval=None)
    except Exception:
        pass
    try:
        _CPU_COUNT = os.cpu_count() or 1
    except Exception:
        _CPU_COUNT = 1
    _LAST_TS = time.perf_counter()
    try:
        ct = _PROC.cpu_times()
        _LAST_CPU = float(getattr(ct, "user", 0.0) + getattr(ct, "system", 0.0))
    except Exception:
        _LAST_CPU = 0.0
except Exception:
    psutil = None  # type: ignore[assignment]
    _PROC = None
    _CPU_COUNT = 1
    _LAST_TS = time.perf_counter()
    _LAST_CPU = 0.0

# Optional: GPU
try:
    import pynvml  # type: ignore
    pynvml.nvmlInit()
    _GPU = pynvml.nvmlDeviceGetHandleByIndex(0)
except Exception:
    pynvml = None  # type: ignore[assignment]
    _GPU = None

# Store: group -> name -> list of samples
# sample: {"ms":float, "cpu":float|None, "ram_mb":float|None, "gpu":float|None, "gpu_mem_mb":float|None, "ts":float}
_STORE: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))


def _res_snapshot() -> Tuple[Any, Any, Any, Any]:
    # Exakte Prozess-CPU% aus CPU-Zeiten ableiten
    if _PROC is not None:
        try:
            now = time.perf_counter()
            ct = _PROC.cpu_times()
            total_proc = float(getattr(ct, "user", 0.0) + getattr(ct, "system", 0.0))
            dt_cpu = max(0.0, total_proc - _res_snapshot._last_cpu)
            dt = max(1e-6, now - _res_snapshot._last_ts)
            cpu = (dt_cpu / dt) * 100.0 / max(1, _CPU_COUNT)
            _res_snapshot._last_cpu = total_proc
            _res_snapshot._last_ts = now
        except Exception:
            cpu = None
        try:
            mem = (_PROC.memory_info().rss / (1024 * 1024))
        except Exception:
            mem = None
    else:
        cpu = None
        mem = None
    gpu = gpum = None
    if pynvml and _GPU:
        try:
            util = pynvml.nvmlDeviceGetUtilizationRates(_GPU)
            meminfo = pynvml.nvmlDeviceGetMemoryInfo(_GPU)
            gpu = float(util.gpu)
            gpum = float(meminfo.used / (1024 * 1024))
        except Exception:
            gpu = gpum = None
    return cpu, mem, gpu, gpum

# Init static attributes for snapshot function
_res_snapshot._last_ts = globals().get("_LAST_TS", time.perf_counter())  # type: ignore[attr-defined]
_res_snapshot._last_cpu = globals().get("_LAST_CPU", 0.0)  # type: ignore[attr-defined]


def record(group: str, name: str, t_ms: float) -> None:
    cpu, mem, gpu, gpum = _res_snapshot()
    _STORE[group][name].append(
        {
            "ms": float(t_ms),
            "cpu": None if cpu is None else float(cpu),
            "ram_mb": None if mem is None else float(mem),
            "gpu": None if gpu is None else float(gpu),
            "gpu_mem_mb": None if gpum is None else float(gpum),
            "ts": time.time(),
        }
    )


def _agg(vals: List[float]) -> Dict[str, Any]:
    if not vals:
        return {"mean": None, "max": None, "n": 0, "last": None}
    return {
        "mean": sum(vals) / len(vals),
        "max": max(vals),
        "n": len(vals),
        "last": vals[-1],
    }


def summary() -> Dict[str, Dict[str, Dict[str, Any]]]:
    out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for g, names in _STORE.items():
        out[g] = {}
        for n, arr in names.items():
            ms = [a.get("ms") for a in arr if a.get("ms") is not None]
            cpu = [a.get("cpu") for a in arr if a.get("cpu") is not None]
            ram = [a.get("ram_mb") for a in arr if a.get("ram_mb") is not None]
            gpu = [a.get("gpu") for a in arr if a.get("gpu") is not None]
            gpum = [a.get("gpu_mem_mb") for a in arr if a.get("gpu_mem_mb") is not None]
            out[g][n] = {
                "time_ms": _agg(ms),
                "cpu_pct": _agg(cpu),
                "ram_mb": _agg(ram),
                "gpu_pct": _agg(gpu),
                "gpu_mem_mb": _agg(gpum),
                "samples": len(arr),
            }
    return out


def reset() -> None:
    _STORE.clear()

import time
from collections import defaultdict
from typing import Dict


_t0: Dict[str, float] = {}
_dur: Dict[str, list[float]] = defaultdict(list)


def tick(name: str) -> None:
    _t0[name] = time.perf_counter()


def tock(name: str) -> float:
    dt = time.perf_counter() - _t0.get(name, time.perf_counter())
    _dur[name].append(dt)
    if len(_dur[name]) > 1000:
        _dur[name] = _dur[name][-500:]
    return dt


def avg(name: str) -> float:
    xs = _dur.get(name, [])
    return sum(xs) / len(xs) if xs else 0.0


