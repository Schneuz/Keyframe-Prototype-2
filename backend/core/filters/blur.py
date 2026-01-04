"""
Schärfe-basierte Filter für die Pipeline.
"""

import time
import numpy as np
import cv2
from typing import Dict, Any
from .registry import BaseFilter, FilterParameter, register_filter


def _now_ms(start: float) -> float:
    """Berechnet die vergangene Zeit in Millisekunden."""
    return (time.perf_counter() - start) * 1000.0


@register_filter("BlurVariance", {
    "thr_small": {"type": "float", "default": 1200.0, "min": 0.0, "max": 10000.0, "description": "Schwellwert für Schärfe"}
}, description="Filtert unscharfe Frames basierend auf der Laplacian-Varianz", category="quality")
class BlurVarianceFilter(BaseFilter):
    """Filter für Schärfe basierend auf Laplacian-Varianz."""
    
    def run(self, frame_data: np.ndarray) -> Dict[str, Any]:
        t0 = time.perf_counter()
        gray = cv2.cvtColor(frame_data, cv2.COLOR_BGR2GRAY)
        lap = cv2.Laplacian(gray, cv2.CV_32F)
        var_lap = float(np.var(lap))
        passed = var_lap >= self.thr_small
        
        return {
            "filter": "BlurVariance",
            "passed": bool(passed),
            "time_ms": _now_ms(t0),
            "drop_reason": None if passed else "too_blurry",
            "diag": {"var_lap": var_lap, "thr": self.thr_small},
        }
    
    @classmethod
    def get_parameter_schema(cls) -> Dict[str, FilterParameter]:
        return {
            "thr_small": FilterParameter(
                name="thr_small",
                type="float",
                default=1200.0,
                min_value=0.0,
                max_value=10000.0,
                description="Schwellwert für Schärfe"
            )
        }
