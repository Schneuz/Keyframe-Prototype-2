import os
import json
import asyncio
import argparse
from typing import List
from pathlib import Path
import sys

# Sicherstellen, dass das Projekt-Root importierbar ist, egal von wo aus gestartet wird
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Wir verwenden die in-process FastAPI-Logik (keine HTTP-Calls nötig)
from backend.api.dto.pipeline import PipelineConfigRequest
from backend.api.pipeline import (
    set_pipeline_configuration,
    start_pipeline,
    export_session_csv,
    get_pipeline_status,
    reset_pipeline,
)


def _next_run_dir(base_dir: str) -> str:
    os.makedirs(base_dir, exist_ok=True)
    n = 1
    while True:
        candidate = os.path.join(base_dir, f"run_{n}")
        if not os.path.exists(candidate):
            os.makedirs(candidate, exist_ok=True)
            return candidate
        n += 1


async def _wait_until_finished(poll_interval: float = 0.5, start_timeout_s: float = 10.0, total_timeout_s: float | None = None) -> bool:
    """Wartet robust, bis die Pipeline gestartet UND anschließend beendet ist.

    Hintergrund: /start setzt den Status asynchron in einem Task. Damit wir nicht
    vorzeitig auf "running=False" treffen (Race), warten wir zuerst auf das erste
    "running=True" oder bis start_timeout_s verstrichen ist. Danach warten wir auf
    das Beenden (running=False).
    """
    # Phase 1: Warten bis running=True (oder Timeout)
    waited = 0.0
    while waited < start_timeout_s:
        status = await get_pipeline_status()
        if status.get("running", False):
            break
        await asyncio.sleep(poll_interval)
        waited += poll_interval

    # Phase 2: Warten bis running=False
    elapsed = 0.0
    while True:
        status = await get_pipeline_status()
        if not status.get("running", False):
            return True
        if total_timeout_s is not None and elapsed >= total_timeout_s:
            return False
        await asyncio.sleep(poll_interval)
        elapsed += poll_interval


async def run_one_config(cfg_path: str, run_dir: str, *, use_original_frame: bool, max_frames_ai: int, max_frames_triage: int, timeout_s: float | None) -> str:
    # Config laden
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    # Export-Block Pfad auf run_dir setzen (damit Bilder/Session dort landen)
    for blk in cfg.get("blocks", []):
        if blk.get("type") == "export":
            blk.setdefault("config", {})["local_directory"] = run_dir

    # Optional: AI schneller machen (kein Originalbild) und max_frames je nach Typ anpassen
    has_ai = any(b.get("type") == "ai" and b.get("enabled", True) for b in cfg.get("blocks", []))
    for blk in cfg.get("blocks", []):
        if blk.get("type") == "ai":
            blk.setdefault("config", {})["use_original_frame"] = bool(use_original_frame)
        if blk.get("type") == "analysis_limit":
            if has_ai and max_frames_ai > 0:
                blk.setdefault("config", {})["max_frames"] = int(max_frames_ai)
            elif (not has_ai) and max_frames_triage > 0:
                blk.setdefault("config", {})["max_frames"] = int(max_frames_triage)

    req = PipelineConfigRequest(blocks=cfg.get("blocks", []), metadata=cfg.get("metadata", {}))
    await set_pipeline_configuration(req)

    # Starten
    start = await start_pipeline()
    session_id = start.get("session_id")
    if not session_id:
        raise RuntimeError(f"Keine session_id für {cfg_path}")

    # Warten bis fertig
    finished = await _wait_until_finished(total_timeout_s=timeout_s)
    if not finished and timeout_s is not None:
        # Timeout: Pipeline stoppen, damit wir zum nächsten Test übergehen können
        try:
            await reset_pipeline()
        except Exception:
            pass

    # CSV exportieren
    resp = await export_session_csv(session_id)
    csv_bytes = getattr(resp, "body", None) or getattr(resp, "content", None)
    if isinstance(csv_bytes, str):
        csv_bytes = csv_bytes.encode("utf-8")
    base = os.path.splitext(os.path.basename(cfg_path))[0]
    csv_path = os.path.join(run_dir, f"{base}.csv")
    with open(csv_path, "wb") as f:
        f.write(csv_bytes or b"")
    return csv_path


async def run_all(
    cfg_dir: str,
    out_base: str,
    *,
    use_original_frame: bool,
    max_frames_ai: int,
    max_frames_triage: int,
    timeout_s: float | None,
    pause_between: bool,
) -> List[str]:
    files = [os.path.join(cfg_dir, f) for f in os.listdir(cfg_dir) if f.endswith(".json")]
    files.sort()
    run_dir = _next_run_dir(out_base)
    results: List[str] = []
    for fp in files:
        try:
            print(f"[RUN] {os.path.basename(fp)}")
            csv_path = await run_one_config(
                fp,
                run_dir,
                use_original_frame=use_original_frame,
                max_frames_ai=max_frames_ai,
                max_frames_triage=max_frames_triage,
                timeout_s=timeout_s,
            )
            print(f"[OK ] -> {csv_path}")
            results.append(csv_path)
        except Exception as e:
            print(f"[ERR] {os.path.basename(fp)}: {e}")
        finally:
            try:
                await reset_pipeline()
            except Exception:
                pass
        if pause_between:
            try:
                # Warten auf Enter, ohne die Event-Loop zu blockieren
                await asyncio.to_thread(input, f"Weiter mit nächster Config? [Enter] – abgeschlossen: {os.path.basename(fp)} ")
            except Exception:
                pass
    print(f"Ergebnisse in: {run_dir}")
    return results


def main() -> None:
    ap = argparse.ArgumentParser(description="Batch-Runner für 1-Filter-Configs")
    ap.add_argument("--cfg-dir", default=os.path.join("tests", "configs"))
    ap.add_argument("--out", default=os.path.join("tests", "exports"))
    ap.add_argument("--frames", type=int, default=10, help="Globales Frame-Limit für alle Configs (überschreibt Einzelwerte)")
    ap.add_argument("--max-frames-ai", type=int, default=None, help="Optional: Max Frames nur für AI-Configs (überschreibt --frames)")
    ap.add_argument("--max-frames-triage", type=int, default=None, help="Optional: Max Frames nur für Triage-Configs (überschreibt --frames)")
    ap.add_argument("--use-original-frame", action="store_true", help="AI auf Originalframe ausführen (langsamer). Standard: downscaled/real_frame")
    ap.add_argument("--timeout-per-config", type=float, default=None, help="Abbruchzeit pro Config in Sekunden (optional)")
    ap.add_argument("--no-pause", action="store_true", help="Ohne Pause zwischen Configs laufen lassen")
    args = ap.parse_args()
    # Resolve Frames
    max_frames_ai = args.max_frames_ai if args.max_frames_ai is not None else args.frames
    max_frames_triage = args.max_frames_triage if args.max_frames_triage is not None else args.frames
    asyncio.run(
        run_all(
            args.cfg_dir,
            args.out,
            use_original_frame=args.use_original_frame,
            max_frames_ai=max_frames_ai,
            max_frames_triage=max_frames_triage,
            timeout_s=args.timeout_per_config,
            pause_between=not args.no_pause,
        )
    )


if __name__ == "__main__":
    main()


