"""
Sättigungs-basierte Filter für die Pipeline.
"""

import time
import numpy as np
import cv2
from typing import Dict, Any
from .registry import BaseFilter, FilterParameter, register_filter


def _now_ms(start: float) -> float:
    """Berechnet die vergangene Zeit in Millisekunden."""
    return (time.perf_counter() - start) * 1000.0


@register_filter("Saturation", {
    "min_sat": {"type": "float", "default": 15.0, "min": 0.0, "max": 255.0, "description": "Minimale Sättigung"}
}, description="Filtert Frames basierend auf der Farb-Sättigung", category="color")
class SaturationFilter(BaseFilter):
    """Filter für Farb-Sättigung."""
    
    def run(self, frame_data: np.ndarray) -> Dict[str, Any]:
        t0 = time.perf_counter()
        hsv = cv2.cvtColor(frame_data, cv2.COLOR_BGR2HSV)
        sat = hsv[..., 1].astype(np.float32)
        mean_sat = float(np.mean(sat))
        passed = mean_sat >= self.min_sat
        
        return {
            "filter": "Saturation",
            "passed": bool(passed),
            "time_ms": _now_ms(t0),
            "drop_reason": None if passed else "low_saturation",
            "diag": {"mean_sat": mean_sat, "min_sat": self.min_sat},
        }
    
    @classmethod
    def get_parameter_schema(cls) -> Dict[str, FilterParameter]:
        return {
            "min_sat": FilterParameter(
                name="min_sat",
                type="float",
                default=15.0,
                min_value=0.0,
                max_value=255.0,
                description="Minimale Sättigung"
            )
        }
