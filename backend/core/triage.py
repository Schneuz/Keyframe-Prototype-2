import asyncio
from typing import Any, Dict, Optional

import numpy as np

from .interfaces import Frame
from .filters.luma import MeanLumaFilter as MeanLumaCheck, VarLumaFilter as VarLumaCheck
from .filters.saturation import SaturationFilter as SaturationCheck
from .filters.motion import FrameDiffFilter as FrameDiffCheck
from .filters.pattern import HistogramPeaksFilter as HistogramPeaksCheck
from .filters.blur import BlurVarianceFilter as BlurVarianceCheck


class TriageConfig:
    def __init__(
        self,
        luma_min: float = 5.0,
        luma_max: float = 250.0,
        var_luma_min: float = 5.0,
        sat_min: float = 15.0,
        diff_thr: float = 3.0,
        downscale_w: int = 64,
        downscale_h: int = 36,
        hist_bins: int = 8,
        hist_peak_min_fraction: float = 0.2,
        hist_max_peaks: int = 6,
        blur_thr_small: float = 1200.0,
        pause_after: int = 600,
    ) -> None:
        self.luma_min = float(luma_min)
        self.luma_max = float(luma_max)
        self.var_luma_min = float(var_luma_min)
        self.sat_min = float(sat_min)
        self.diff_thr = float(diff_thr)
        self.downscale_w = int(downscale_w)
        self.downscale_h = int(downscale_h)
        self.hist_bins = int(hist_bins)
        self.hist_peak_min_fraction = float(hist_peak_min_fraction)
        self.hist_max_peaks = int(hist_max_peaks)
        self.blur_thr_small = float(blur_thr_small)
        self.pause_after = int(pause_after)


class AsyncTriageWorker:
    def __init__(self, **params: Any) -> None:
        self.cfg = TriageConfig(**params)
        # Stufe 1
        self._f_mean = MeanLumaCheck(min_y=self.cfg.luma_min, max_y=self.cfg.luma_max)
        self._f_var = VarLumaCheck(min_var=self.cfg.var_luma_min)
        self._f_sat = SaturationCheck(min_sat=self.cfg.sat_min)
        # Stufe 2
        self._f_diff = FrameDiffCheck(diff_thr=self.cfg.diff_thr, downscale=[self.cfg.downscale_w, self.cfg.downscale_h])
        self._f_hist = HistogramPeaksCheck(bins=self.cfg.hist_bins, peak_min_fraction=self.cfg.hist_peak_min_fraction, max_peaks=self.cfg.hist_max_peaks)
        # Stufe 3
        self._f_blur = BlurVarianceCheck(thr_small=self.cfg.blur_thr_small)
        # Exporter wird zur Laufzeit gesetzt (RESTExporter kompatibel)
        self._exporter = None
        # Pausensteuerung
        self._decisions = 0
        self._pause_event: asyncio.Event | None = None

    async def _inc_and_maybe_pause(self) -> None:
        self._decisions += 1
        if self.cfg.pause_after and self.cfg.pause_after > 0 and self._decisions >= self.cfg.pause_after:
            if self._pause_event is None:
                self._pause_event = asyncio.Event()
            try:
                from ..services.exporter import app as exporter_app
                exporter_app.state.run_paused = True
                from main import app as main_app
                main_app.state.run_status = "PAUSED"
            except Exception:
                pass
            await self._pause_event.wait()
            self._decisions = 0

    def set_exporter(self, exporter: Any) -> None:
        self._exporter = exporter

    def resume(self) -> None:
        if self._pause_event is not None:
            try:
                from ..services.exporter import reset_pipeline, app as exporter_app
                reset_pipeline()
                exporter_app.state.run_paused = False
                from main import app as main_app
                main_app.state.run_status = "RUNNING"
            except Exception:
                pass
            self._pause_event.set()
            self._pause_event = None

    def _eval_stage1(self, bgr: np.ndarray) -> tuple[bool, Dict[str, Any], list[Dict[str, Any]]]:
        """Evaluiert Stage 1 Filter und gibt (passed, summary_diag, filter_list) zurück."""
        filters = []
        r1 = self._f_mean.run(bgr)
        filters.append(r1)
        if not r1["passed"]:
            return False, r1["diag"], filters
        r2 = self._f_var.run(bgr)
        filters.append(r2)
        if not r2["passed"]:
            return False, r2["diag"], filters
        r3 = self._f_sat.run(bgr)
        filters.append(r3)
        if not r3["passed"]:
            return False, r3["diag"], filters
        diag = {
            "mean_y": r1["diag"]["mean_y"],
            "var_y": r2["diag"]["var_y"],
            "mean_sat": r3["diag"]["mean_sat"],
        }
        return True, diag, filters

    def _eval_stage2(self, bgr: np.ndarray) -> tuple[bool, Dict[str, Any], list[Dict[str, Any]]]:
        """Evaluiert Stage 2 Filter und gibt (passed, summary_diag, filter_list) zurück."""
        filters = []
        r1 = self._f_diff.run(bgr)
        filters.append(r1)
        if not r1["passed"]:
            return False, r1["diag"], filters
        r2 = self._f_hist.run(bgr)
        filters.append(r2)
        if not r2["passed"]:
            return False, r2["diag"], filters
        diag = {
            "mad": r1["diag"]["mad"],
            "peaks": r2["diag"]["peaks_total"],
        }
        return True, diag, filters

    def _eval_stage3(self, bgr: np.ndarray) -> tuple[bool, Dict[str, Any], list[Dict[str, Any]]]:
        """Evaluiert Stage 3 Filter und gibt (passed, summary_diag, filter_list) zurück."""
        filters = []
        r = self._f_blur.run(bgr)
        filters.append(r)
        if not r["passed"]:
            return False, r["diag"], filters
        return True, {"var_lap": r["diag"]["var_lap"]}, filters

    async def run(
        self,
        input_q: "asyncio.Queue[Frame]",
        output_q: "asyncio.Queue[Frame]",
        log_q: "asyncio.Queue[Dict[str, Any]]",
    ) -> None:
        """Endlos-Worker: zieht Frames, prüft Stufe1→2→3, tappt triage_keep/drop und gibt kept Frames weiter.

        Abbruch erfolgt durch Task-Cancel von außen (Pipeline-Stop).
        """
        while True:
            f = await input_q.get()
            # Bilddaten: erwarten BGR uint8 in Frame.data
            bgr = f.data
            all_filters = []
            diag_summary = {}
            # Stage 1
            ok, diag, filters = self._eval_stage1(bgr)
            all_filters.extend(filters)
            if not ok:
                reason = next((flt["drop_reason"] for flt in filters if not flt["passed"]), "stage1")
                meta = {"stage": "triage_drop", "ts_ms": f.ts_ms, "frame_id": f.meta.get("frame_id", 0), "triage_diag": diag, "triage_filters": all_filters}
                try:
                    import cv2
                    src_idx = f.meta.get("src_index")
                    ok_j, buf = cv2.imencode('.jpg', bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                    if ok_j:
                        meta["orig_jpeg"] = buf.tobytes()
                    if f.meta.get("src_path") is not None and src_idx is not None:
                        meta["orig_ref"] = {"path": f.meta.get("src_path"), "index": int(src_idx)}
                except Exception:
                    pass
                try:
                    if self._exporter is not None:
                        await self._exporter.tap("triage_drop", f, meta)
                except Exception:
                    pass
                await log_q.put({"frame_id": meta["frame_id"], "stage": 1, "passed": False, "reason": reason, "diag": diag})
                await self._inc_and_maybe_pause()
                continue
            diag_summary.update(diag)
            # Stage 2
            ok, diag, filters = self._eval_stage2(bgr)
            all_filters.extend(filters)
            if not ok:
                reason = next((flt["drop_reason"] for flt in filters if not flt["passed"]), "stage2")
                meta = {"stage": "triage_drop", "ts_ms": f.ts_ms, "frame_id": f.meta.get("frame_id", 0), "triage_diag": diag, "triage_filters": all_filters}
                try:
                    import cv2
                    src_idx = f.meta.get("src_index")
                    ok_j, buf = cv2.imencode('.jpg', bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                    if ok_j:
                        meta["orig_jpeg"] = buf.tobytes()
                    if f.meta.get("src_path") is not None and src_idx is not None:
                        meta["orig_ref"] = {"path": f.meta.get("src_path"), "index": int(src_idx)}
                except Exception:
                    pass
                try:
                    if self._exporter is not None:
                        await self._exporter.tap("triage_drop", f, meta)
                except Exception:
                    pass
                await log_q.put({"frame_id": meta["frame_id"], "stage": 2, "passed": False, "reason": reason, "diag": diag})
                await self._inc_and_maybe_pause()
                continue
            diag_summary.update(diag)
            # Stage 3
            ok, diag, filters = self._eval_stage3(bgr)
            all_filters.extend(filters)
            if not ok:
                reason = next((flt["drop_reason"] for flt in filters if not flt["passed"]), "stage3")
                meta = {"stage": "triage_drop", "ts_ms": f.ts_ms, "frame_id": f.meta.get("frame_id", 0), "triage_diag": diag, "triage_filters": all_filters}
                try:
                    import cv2
                    src_idx = f.meta.get("src_index")
                    ok_j, buf = cv2.imencode('.jpg', bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                    if ok_j:
                        meta["orig_jpeg"] = buf.tobytes()
                    if f.meta.get("src_path") is not None and src_idx is not None:
                        meta["orig_ref"] = {"path": f.meta.get("src_path"), "index": int(src_idx)}
                except Exception:
                    pass
                try:
                    if self._exporter is not None:
                        await self._exporter.tap("triage_drop", f, meta)
                except Exception:
                    pass
                await log_q.put({"frame_id": meta["frame_id"], "stage": 3, "passed": False, "reason": reason, "diag": diag})
                await self._inc_and_maybe_pause()
                continue
            diag_summary.update(diag)

            # Kept: tap triage_keep und durchreichen
            meta = {"stage": "triage_keep", "ts_ms": f.ts_ms, "frame_id": f.meta.get("frame_id", 0), "triage_diag": diag_summary, "triage_filters": all_filters}
            # Original als JPEG für spätere Vollauflösung nur in Pause verfügbar machen (sparsam, wird im Ringpuffer verworfen)
            try:
                import cv2
                # Original wiederherstellen: Wenn Quelle downscaled hat, haben wir hier nur klein.
                # Wir speichern daher das bestmögliche JPEG (klein oder original, falls Quelle meta mitgab).
                src_idx = f.meta.get("src_index")
                ok, buf = cv2.imencode('.jpg', bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                if ok:
                    meta["orig_jpeg"] = buf.tobytes()
                # Falls Quelle Pfad+Index hat, referenz ablegen (für spätere Rekonstruktion möglich)
                if f.meta.get("src_path") is not None and src_idx is not None:
                    meta["orig_ref"] = {"path": f.meta.get("src_path"), "index": int(src_idx)}
            except Exception:
                pass
            try:
                if self._exporter is not None:
                    await self._exporter.tap("triage_keep", f, meta)
            except Exception:
                pass
            await log_q.put({"frame_id": meta["frame_id"], "stage": 3, "passed": True, "reason": None, "diag": diag_summary})
            await output_q.put(f)
            await self._inc_and_maybe_pause()



    # Neu: Einzel-Frame-Evaluierung ohne Queues (für BlockPipeline in Reihenfolge)
    def process_one(self, frame: Frame) -> tuple[bool, Dict[str, Any], list[Dict[str, Any]]]:
        """Evaluiert alle Stufen synchron für einen Frame und gibt zurück:
        (passed, diag_summary, all_filters)
        """
        import cv2  # lokal um Importkosten zu reduzieren
        bgr = frame.data
        all_filters: list[Dict[str, Any]] = []
        diag_summary: Dict[str, Any] = {}

        ok, diag, filters = self._eval_stage1(bgr)
        all_filters.extend(filters)
        if not ok:
            return False, diag, all_filters
        diag_summary.update(diag)

        ok, diag, filters = self._eval_stage2(bgr)
        all_filters.extend(filters)
        if not ok:
            return False, diag, all_filters
        diag_summary.update(diag)

        ok, diag, filters = self._eval_stage3(bgr)
        all_filters.extend(filters)
        if not ok:
            return False, diag, all_filters
        diag_summary.update(diag)

        # Optional: Orig-Referenz vorbereiten (wie im Async-Run)
        try:
            src_idx = frame.meta.get("src_index")
            ok_j, buf = cv2.imencode('.jpg', bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            if ok_j:
                frame.meta["orig_jpeg"] = buf.tobytes()
            if frame.meta.get("src_path") is not None and src_idx is not None:
                frame.meta["orig_ref"] = {"path": frame.meta.get("src_path"), "index": int(src_idx)}
        except Exception:
            pass

        # Debug-Informationen für nachgelagerte Stufen
        frame.meta["triage_filters"] = all_filters
        frame.meta["triage_diag"] = diag_summary
        frame.meta["stage"] = "triage_keep"
        return True, diag_summary, all_filters
