"""
Luminanz-basierte Filter für die Pipeline.
"""

import time
import numpy as np
import cv2
from typing import Dict, Any, Tuple
from .registry import BaseFilter, FilterParameter, register_filter


def _to_rgb_and_gray(frame_bgr: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Konvertiert BGR zu RGB und Graustufen."""
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    return rgb, gray


def _now_ms(start: float) -> float:
    """Berechnet die vergangene Zeit in Millisekunden."""
    return (time.perf_counter() - start) * 1000.0


@register_filter("MeanLuma", {
    "min_y": {"type": "float", "default": 10.0, "min": 0.0, "max": 255.0, "description": "Minimale Luminanz"},
    "max_y": {"type": "float", "default": 250.0, "min": 0.0, "max": 255.0, "description": "Maximale Luminanz"}
}, description="Filtert Frames basierend auf der mittleren Luminanz (Helligkeit)", category="luminance")
class MeanLumaFilter(BaseFilter):
    """Filter für mittlere Luminanz (Helligkeit)."""
    
    def run(self, frame_data: np.ndarray) -> Dict[str, Any]:
        t0 = time.perf_counter()
        _, gray = _to_rgb_and_gray(frame_data)
        mean_y = float(np.mean(gray))
        passed = (mean_y >= self.min_y) and (mean_y <= self.max_y)
        
        return {
            "filter": "MeanLuma",
            "passed": bool(passed),
            "time_ms": _now_ms(t0),
            "drop_reason": None if passed else ("too_dark" if mean_y < self.min_y else "too_bright"),
            "diag": {"mean_y": mean_y, "min_y": self.min_y, "max_y": self.max_y},
        }
    
    @classmethod
    def get_parameter_schema(cls) -> Dict[str, FilterParameter]:
        return {
            "min_y": FilterParameter(
                name="min_y",
                type="float",
                default=10.0,
                min_value=0.0,
                max_value=255.0,
                description="Minimale Luminanz"
            ),
            "max_y": FilterParameter(
                name="max_y",
                type="float",
                default=250.0,
                min_value=0.0,
                max_value=255.0,
                description="Maximale Luminanz"
            )
        }


@register_filter("VarLuma", {
    "min_var": {"type": "float", "default": 5.0, "min": 0.0, "max": 10000.0, "description": "Minimale Luminanz-Varianz"}
}, description="Filtert Frames basierend auf der Luminanz-Varianz (Kontrast)", category="luminance")
class VarLumaFilter(BaseFilter):
    """Filter für Luminanz-Varianz (Kontrast)."""
    
    def run(self, frame_data: np.ndarray) -> Dict[str, Any]:
        t0 = time.perf_counter()
        _, gray = _to_rgb_and_gray(frame_data)
        var_y = float(np.var(gray))
        passed = var_y >= self.min_var
        
        return {
            "filter": "VarLuma",
            "passed": bool(passed),
            "time_ms": _now_ms(t0),
            "drop_reason": None if passed else "low_luma_variance",
            "diag": {"var_y": var_y, "min_var": self.min_var},
        }
    
    @classmethod
    def get_parameter_schema(cls) -> Dict[str, FilterParameter]:
        return {
            "min_var": FilterParameter(
                name="min_var",
                type="float",
                default=5.0,
                min_value=0.0,
                max_value=10000.0,
                description="Minimale Luminanz-Varianz"
            )
        }
