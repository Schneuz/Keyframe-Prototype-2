"""
Shot Boundary Detection Modelle für die Pipeline.
"""

import torch
import torch.nn as nn
from typing import Dict, Any
from .registry import BaseModel, ModelParameter, register_model


class TinySBD(nn.Module):
    """Kleines CNN für Shot Boundary Detection."""
    
    def __init__(self, feat_dim: int = 128):
        super().__init__()
        self.backbone = nn.Sequential(
            nn.Conv2d(3, 16, 3, 2, 1),
            nn.ReLU(inplace=True),
            nn.Conv2d(16, 32, 3, 2, 1),
            nn.ReLU(inplace=True),
            nn.AdaptiveAvgPool2d(1),
        )
        self.fc = nn.Linear(32, feat_dim)
        self.cls = nn.Linear(feat_dim, 1)

    @torch.inference_mode()
    def forward(self, x: torch.Tensor):
        y = self.backbone(x).flatten(1)
        feat = self.fc(y)
        is_cut_score = torch.sigmoid(self.cls(feat)).squeeze(1)
        return {"is_cut": is_cut_score, "feat": feat}


@register_model("shot_boundary", {
    "threshold": {"type": "float", "default": 0.7, "min": 0.0, "max": 1.0, "description": "Schwellwert für Cut-Erkennung"},
    "feat_dim": {"type": "int", "default": 128, "min": 32, "max": 512, "description": "Feature-Dimension"}
}, description="Shot Boundary Detection - erkennt Szenenwechsel in Videos", category="video_analysis")
class ShotBoundaryModel(BaseModel):
    """Modell für Shot Boundary Detection."""
    
    def _create_model(self) -> nn.Module:
        return TinySBD(feat_dim=self.feat_dim)
    
    def _preprocess(self, batch: torch.Tensor) -> torch.Tensor:
        """Preprocessing: Normalisierung auf [0,1] und Resize."""
        # Batch sollte bereits als Float-Tensor vorliegen
        if batch.dtype != torch.float32:
            batch = batch.float()
        
        # Normalisierung falls nötig
        if batch.max() > 1.0:
            batch = batch / 255.0
        
        return batch
    
    def _postprocess(self, output: torch.Tensor) -> Dict[str, Any]:
        """Postprocessing: Extrahiert Scores und Features."""
        if isinstance(output, dict):
            is_cut_scores = output["is_cut"]
            features = output.get("feat", None)
        else:
            # Fallback falls Output nicht als Dict
            is_cut_scores = output
            features = None
        
        # Threshold anwenden
        predictions = (is_cut_scores > self.threshold).float()
        
        return {
            "scores": is_cut_scores,
            "predictions": predictions,
            "features": features,
            "is_cut": is_cut_scores  # Für Kompatibilität
        }
    
    @classmethod
    def get_parameter_schema(cls) -> Dict[str, ModelParameter]:
        return {
            "threshold": ModelParameter(
                name="threshold",
                type="float",
                default=0.7,
                min_value=0.0,
                max_value=1.0,
                description="Schwellwert für Cut-Erkennung"
            ),
            "feat_dim": ModelParameter(
                name="feat_dim",
                type="int",
                default=128,
                min_value=32,
                max_value=512,
                description="Feature-Dimension"
            )
        }
