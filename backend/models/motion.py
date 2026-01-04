"""
Bewegungs-Score via TV-L1 Optical Flow (OpenCV) als Registry-Modell.
Eignet sich für schnelle Vorauswahl dynamischer Frames.
"""

from typing import Dict, Any, List, Optional, Union
from .registry import BaseModel, ModelParameter, register_model
import torch
import torch.nn as nn
import numpy as np

try:
    import cv2
    have_tvl1 = hasattr(cv2, 'optflow') and hasattr(cv2.optflow, 'DualTVL1OpticalFlow_create')
except Exception:
    cv2 = None
    have_tvl1 = False


@register_model(
    "tvl1_motion",
    {
        "threshold": {"type": "float", "default": 0.08, "min": 0.0, "max": 1.0, "description": "Schwelle für Bewegungs-Akzeptanz (normierter Flow)"},
        "lambda_": {"type": "float", "default": 0.15, "min": 0.01, "max": 1.0, "description": "TV-L1 Glättungsparameter"},
        "nscales": {"type": "int", "default": 5, "min": 1, "max": 10, "description": "Pyramidenstufen"},
        "warps": {"type": "int", "default": 5, "min": 1, "max": 20, "description": "Warp-Iterationen"}
    },
    description="TV-L1 Bewegungs-Score",
    category="motion",
)
class TVL1MotionModel(BaseModel):
    def _create_model(self):  # type: ignore[override]
        if not have_tvl1:
            raise RuntimeError("OpenCV TV-L1 ist nicht verfügbar. Installiere 'opencv-contrib-python'.")
        algo = cv2.optflow.DualTVL1OpticalFlow_create()
        algo.setLambda(float(self.lambda_))
        algo.setScalesNumber(int(self.nscales))
        algo.setWarpingsNumber(int(self.warps))
        return algo

    def _preprocess(self, batch: torch.Tensor) -> torch.Tensor:
        return batch

    def _postprocess(self, output) -> Dict[str, Any]:
        return output

    def infer(self, batch: Union[torch.Tensor, List[torch.Tensor]]):  # type: ignore[override]
        import time as _time
        t0 = _time.perf_counter()
        # Frames als Liste (NCHW Tensor -> Liste Tensors)
        if isinstance(batch, list):
            frames = batch
        else:
            frames = [t for t in (batch if batch.ndim == 4 else batch.unsqueeze(0))]

        # Hilfsfunktion: NCHW Float -> Gray uint8
        def to_gray(t: torch.Tensor) -> np.ndarray:
            x = t
            if x.dtype != torch.float32:
                x = x.float()
            if x.max() <= 1.0:
                x = x * 255.0
            arr = x.detach().cpu().numpy()
            arr = np.transpose(arr, (1, 2, 0)).astype(np.uint8)
            gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
            return gray

        # Zustands-Cache für vorheriges Grayframe
        prev_gray: Optional[np.ndarray] = getattr(self, "_prev_gray", None)
        mags: List[float] = []

        for idx, f in enumerate(frames):
            g = to_gray(f)
            if prev_gray is None:
                # Erstes Frame: kein Flow möglich
                mags.append(0.0)
            else:
                flow = self._model.calc(prev_gray, g, None)
                mag = np.linalg.norm(flow, axis=2)
                # Heuristische Normierung und Clamp in [0,1]
                m = float(np.clip(mag.mean() / 10.0, 0.0, 1.0))
                mags.append(m)
            prev_gray = g

        # Update Cache für nächste infer()-Aufrufe
        self._prev_gray = prev_gray

        scores = torch.tensor(mags, dtype=torch.float32)
        preds = (scores >= float(self.threshold)).float()
        return {
            "scores": scores,
            "predictions": preds,
            "time_ms": (_time.perf_counter() - t0) * 1000.0,
        }



    @classmethod
    def get_parameter_schema(cls) -> Dict[str, ModelParameter]:
        return {
            "threshold": ModelParameter(
                name="threshold",
                type="float",
                default=0.08,
                min_value=0.0,
                max_value=1.0,
                description="Schwelle für Bewegungs-Akzeptanz (normierter Flow)"
            ),
            "lambda_": ModelParameter(
                name="lambda_",
                type="float",
                default=0.15,
                min_value=0.01,
                max_value=1.0,
                description="TV-L1 Glättungsparameter"
            ),
            "nscales": ModelParameter(
                name="nscales",
                type="int",
                default=5,
                min_value=1,
                max_value=10,
                description="Pyramidenstufen"
            ),
            "warps": ModelParameter(
                name="warps",
                type="int",
                default=5,
                min_value=1,
                max_value=20,
                description="Warp-Iterationen"
            ),
        }
