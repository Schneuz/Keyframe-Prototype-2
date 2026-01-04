"""
Bewegungs-basierte Filter für die Pipeline.
"""

import time
import numpy as np
import cv2
from typing import Dict, Any, Optional, Tuple
from .registry import BaseFilter, FilterParameter, register_filter


def _now_ms(start: float) -> float:
    """Berechnet die vergangene Zeit in Millisekunden."""
    return (time.perf_counter() - start) * 1000.0


@register_filter("FrameDiff", {
    "diff_thr": {"type": "float", "default": 3.0, "min": 0.0, "max": 255.0, "description": "Schwellwert für Frame-Unterschied"},
    "downscale": {"type": "list", "default": [64, 36], "description": "Downscale-Auflösung [width, height]"}
}, description="Filtert Frames basierend auf Änderungen zwischen aufeinanderfolgenden Frames", category="motion")
class FrameDiffFilter(BaseFilter):
    """Filter für Frame-Unterschiede (Bewegung)."""
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._prev_small_gray: Optional[np.ndarray] = None
    
    def run(self, frame_data: np.ndarray) -> Dict[str, Any]:
        t0 = time.perf_counter()
        
        # Downscale + Gray
        gray = cv2.cvtColor(frame_data, cv2.COLOR_BGR2GRAY)
        downscale = tuple(self.downscale)
        
        if gray.shape == (downscale[1], downscale[0]):
            small = gray.astype(np.float32)
        else:
            small = cv2.resize(gray, downscale, interpolation=cv2.INTER_AREA)
        
        if self._prev_small_gray is None:
            self._prev_small_gray = small
            mad = float(255.0)  # erster Frame: immer "genug anders"
            passed = True
        else:
            diff = np.abs(small.astype(np.float32) - self._prev_small_gray.astype(np.float32))
            mad = float(np.mean(diff))
            passed = mad >= self.diff_thr
            self._prev_small_gray = small
        
        return {
            "filter": "FrameDiff",
            "passed": bool(passed),
            "time_ms": _now_ms(t0),
            "drop_reason": None if passed else "too_similar",
            "diag": {"mad": mad, "thr": self.diff_thr, "downscale": list(downscale)},
        }
    
    @classmethod
    def get_parameter_schema(cls) -> Dict[str, FilterParameter]:
        return {
            "diff_thr": FilterParameter(
                name="diff_thr",
                type="float",
                default=3.0,
                min_value=0.0,
                max_value=255.0,
                description="Schwellwert für Frame-Unterschied"
            ),
            "downscale": FilterParameter(
                name="downscale",
                type="list",
                default=[64, 36],
                description="Downscale-Auflösung [width, height]"
            )
        }
