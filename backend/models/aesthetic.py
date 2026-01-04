"""
Ästhetik-basierte Modelle für die Pipeline.
"""

import torch
import torch.nn as nn
from typing import Dict, Any
from .registry import BaseModel, ModelParameter, register_model


class SimpleAestheticModel(nn.Module):
    """Einfaches CNN für Ästhetik-Scoring."""
    
    def __init__(self, feat_dim: int = 256):
        super().__init__()
        self.backbone = nn.Sequential(
            nn.Conv2d(3, 32, 3, 2, 1),
            nn.ReLU(inplace=True),
            nn.Conv2d(32, 64, 3, 2, 1),
            nn.ReLU(inplace=True),
            nn.Conv2d(64, 128, 3, 2, 1),
            nn.ReLU(inplace=True),
            nn.AdaptiveAvgPool2d(1),
        )
        self.fc = nn.Sequential(
            nn.Linear(128, feat_dim),
            nn.ReLU(inplace=True),
            nn.Dropout(0.5),
            nn.Linear(feat_dim, 1),
            nn.Sigmoid()
        )

    @torch.inference_mode()
    def forward(self, x: torch.Tensor):
        features = self.backbone(x).flatten(1)
        score = self.fc(features).squeeze(1)
        return {"score": score, "feat": features}


@register_model("aesthetic", {
    "threshold": {"type": "float", "default": 0.5, "min": 0.0, "max": 1.0, "description": "Schwellwert für Ästhetik-Score"},
    "feat_dim": {"type": "int", "default": 256, "min": 64, "max": 1024, "description": "Feature-Dimension"},
    "score_scale": {"type": "float", "default": 1.0, "min": 0.1, "max": 10.0, "description": "Score-Skalierung"}
}, description="Ästhetik-Scoring - bewertet die visuelle Qualität von Frames", category="quality_assessment")
class AestheticModel(BaseModel):
    """Modell für Ästhetik-Scoring."""
    
    def _create_model(self) -> nn.Module:
        return SimpleAestheticModel(feat_dim=self.feat_dim)
    
    def _preprocess(self, batch: torch.Tensor) -> torch.Tensor:
        """Preprocessing: Normalisierung auf [0,1]."""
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
            scores = output["score"]
            features = output.get("feat", None)
        else:
            # Fallback falls Output nicht als Dict
            scores = output
            features = None
        
        # Score-Skalierung anwenden
        scaled_scores = scores / self.score_scale
        
        # Threshold anwenden
        predictions = (scaled_scores > self.threshold).float()
        
        return {
            "scores": scaled_scores,
            "predictions": predictions,
            "features": features,
            "score": scaled_scores  # Für Kompatibilität
        }
    
    @classmethod
    def get_parameter_schema(cls) -> Dict[str, ModelParameter]:
        return {
            "threshold": ModelParameter(
                name="threshold",
                type="float",
                default=0.5,
                min_value=0.0,
                max_value=1.0,
                description="Schwellwert für Ästhetik-Score"
            ),
            "feat_dim": ModelParameter(
                name="feat_dim",
                type="int",
                default=256,
                min_value=64,
                max_value=1024,
                description="Feature-Dimension"
            ),
            "score_scale": ModelParameter(
                name="score_scale",
                type="float",
                default=1.0,
                min_value=0.1,
                max_value=10.0,
                description="Score-Skalierung"
            )
        }
