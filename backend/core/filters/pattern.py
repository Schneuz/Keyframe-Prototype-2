"""
Muster-basierte Filter für die Pipeline.
"""

import time
import numpy as np
import cv2
from typing import Dict, Any
from .registry import BaseFilter, FilterParameter, register_filter


def _now_ms(start: float) -> float:
    """Berechnet die vergangene Zeit in Millisekunden."""
    return (time.perf_counter() - start) * 1000.0


@register_filter("HistogramPeaks", {
    "bins": {"type": "int", "default": 8, "min": 2, "max": 64, "description": "Anzahl Histogramm-Bins"},
    "peak_min_fraction": {"type": "float", "default": 0.2, "min": 0.0, "max": 1.0, "description": "Minimale Peak-Fraktion"},
    "max_peaks": {"type": "int", "default": 6, "min": 1, "max": 20, "description": "Maximale Anzahl Peaks"}
}, description="Filtert Testmuster-ähnliche Frames basierend auf Histogramm-Peaks", category="pattern")
class HistogramPeaksFilter(BaseFilter):
    """Filter für Histogramm-Peaks (Testmuster-Erkennung)."""
    
    def run(self, frame_data: np.ndarray) -> Dict[str, Any]:
        t0 = time.perf_counter()
        
        # 3-Kanal-Histogramme, normiert auf 1.0
        chans = cv2.split(frame_data) if cv2 is not None else [frame_data[..., i] for i in range(3)]
        peaks_total = 0
        per_channel = []
        
        for ch in chans:
            hist, _ = np.histogram(ch, bins=self.bins, range=(0, 256))
            hist = hist.astype(np.float32)
            s = float(hist.sum()) if float(hist.sum()) > 0 else 1.0
            pdf = hist / s
            peaks = int(np.sum(pdf >= self.peak_min_fraction))
            peaks_total += peaks
            per_channel.append({"peaks": peaks, "pdf_max": float(pdf.max(initial=0.0))})
        
        passed = peaks_total < self.max_peaks
        
        return {
            "filter": "HistogramPeaks",
            "passed": bool(passed),
            "time_ms": _now_ms(t0),
            "drop_reason": None if passed else "testpattern_like",
            "diag": {
                "peaks_total": int(peaks_total), 
                "max_peaks": self.max_peaks, 
                "bins": self.bins, 
                "per_channel": per_channel
            },
        }
    
    @classmethod
    def get_parameter_schema(cls) -> Dict[str, FilterParameter]:
        return {
            "bins": FilterParameter(
                name="bins",
                type="int",
                default=8,
                min_value=2,
                max_value=64,
                description="Anzahl Histogramm-Bins"
            ),
            "peak_min_fraction": FilterParameter(
                name="peak_min_fraction",
                type="float",
                default=0.2,
                min_value=0.0,
                max_value=1.0,
                description="Minimale Peak-Fraktion"
            ),
            "max_peaks": FilterParameter(
                name="max_peaks",
                type="int",
                default=6,
                min_value=1,
                max_value=20,
                description="Maximale Anzahl Peaks"
            )
        }
