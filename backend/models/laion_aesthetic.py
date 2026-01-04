"""
LAION Aesthetic Predictor Wrapper.

Dieser Wrapper verwendet CLIP-Embeddings (open_clip oder clip) und einen
linearen Regressor (v1) für einen Ästhetik-Score 0..1.
"""

from typing import Dict, Any, List, Optional
from .registry import BaseModel, ModelParameter, register_model
import torch
import torch.nn as nn
import time

try:
    import open_clip  # type: ignore
except Exception:  # pragma: no cover
    open_clip = None


class _LinearRegressor(nn.Module):
    def __init__(self, dim: int = 768):
        super().__init__()
        self.fc = nn.Linear(dim, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return torch.sigmoid(self.fc(x)).squeeze(1)


@register_model(
    "laion_aesthetic",
    {
        "clip_model": {"type": "str", "default": "ViT-L-14", "description": "CLIP Modellname (open_clip)"},
        "clip_pretrained": {"type": "str", "default": "laion2b_s32b_b82k", "description": "open_clip Pretrained Key"},
        "regressor_dim": {"type": "int", "default": 768, "min": 256, "max": 1024, "description": "Embedding-Dimension"},
        "threshold": {"type": "float", "default": 0.4, "min": 0.0, "max": 1.0, "description": "Schwellwert für Akzeptanz"}
    },
    description="LAION Aesthetic Predictor (CLIP-Embedding + linear)",
    category="quality_assessment",
)
class LaionAestheticModel(BaseModel):
    def _create_model(self) -> nn.Module:  # type: ignore[override]
        if open_clip is None:
            raise RuntimeError("open_clip ist nicht installiert. Bitte 'pip install open_clip_torch' ausführen.")
        # CLIP Encoder
        self._clip_model, _, self._clip_preprocess = open_clip.create_model_and_transforms(
            self.clip_model, pretrained=self.clip_pretrained, device=self.device
        )
        self._clip_model.eval()
        # Linear Regressor (ungelernte Gewichte als Platzhalter)
        return _LinearRegressor(dim=int(self.regressor_dim)).to(self.device)

    def _preprocess(self, batch: torch.Tensor) -> torch.Tensor:
        # Wir berechnen die Embeddings manuell in infer()
        return batch

    def _postprocess(self, output: torch.Tensor) -> Dict[str, Any]:
        # Nicht genutzt – wir implementieren infer()
        return {"scores": output}

    def infer(self, batch):  # type: ignore[override]
        if not self._initialized:
            self.initialize()
        start = time.perf_counter()
        if isinstance(batch, list):
            batch = torch.stack(batch)
        # Erwartet NCHW Float 0..1, -> [0..255] PIL/Preprocess
        imgs = []
        for t in batch:
            img = (t.clamp(0, 1) * 255.0).byte().permute(1, 2, 0).cpu().numpy()
            # open_clip transform arbeitet mit PIL; wir nutzen den Preprocess auf PIL-Basis
            from PIL import Image
            imgs.append(self._clip_preprocess(Image.fromarray(img)).to(self.device))
        clip_in = torch.stack(imgs, dim=0)
        with torch.inference_mode():
            feats = self._clip_model.encode_image(clip_in)
            feats = feats / feats.norm(dim=1, keepdim=True)
            scores = self._model(feats)
        preds = (scores >= float(self.threshold)).float()
        return {
            "scores": scores.detach().cpu(),
            "predictions": preds.detach().cpu(),
            "time_ms": (time.perf_counter() - start) * 1000.0,
        }



    @classmethod
    def get_parameter_schema(cls) -> Dict[str, ModelParameter]:
        """Basisschema für Parameter – wird vom Registry-Decorator ergänzt/überschrieben."""
        return {
            "clip_model": ModelParameter(
                name="clip_model",
                type="str",
                default="ViT-L-14",
                description="CLIP Modellname (open_clip)"
            ),
            "clip_pretrained": ModelParameter(
                name="clip_pretrained",
                type="str",
                default="laion2b_s32b_b82k",
                description="open_clip Pretrained Key"
            ),
            "regressor_dim": ModelParameter(
                name="regressor_dim",
                type="int",
                default=768,
                min_value=256,
                max_value=1024,
                description="Embedding-Dimension"
            ),
            "threshold": ModelParameter(
                name="threshold",
                type="float",
                default=0.4,
                min_value=0.0,
                max_value=1.0,
                description="Schwellwert für Akzeptanz"
            ),
        }
