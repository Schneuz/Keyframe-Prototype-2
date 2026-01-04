"""
YOLO-Modelle (Ultralytics) als Registry-Modelle.

Hinweis:
- Unterstützt .pt (PyTorch) und .onnx Modelle über Ultralytics-API.
- Für AMD/DirectML kann onnxruntime-directml verwendet werden; Ultralytics
  nutzt onnxruntime automatisch für .onnx Dateien. Die konkrete Providerwahl
  erfolgt in onnxruntime; hier geben wir nur device weiter, wo möglich.
"""

from typing import Dict, Any, List, Optional, Union
from .registry import BaseModel, ModelParameter, register_model

import logging
import time

logger = logging.getLogger(__name__)

try:
    # Ultralytics >=8
    from ultralytics import YOLO as UltralyticsYOLO  # type: ignore
    try:
        # Verhindere GitHub-Checks und Downloads (wenn verfügbar)
        from ultralytics import settings as ultralytics_settings
        ultralytics_settings.update({'sync': False, 'checks': False})
    except Exception as cfg_err:  # pragma: no cover
        logger.warning("Ultralytics Settings konnten nicht aktualisiert werden: %s", cfg_err)
except Exception as import_err:  # pragma: no cover
    logger.error("Ultralytics konnte nicht importiert werden: %s", import_err)
    UltralyticsYOLO = None

import torch
import numpy as np


def _to_numpy_images(batch: Union[torch.Tensor, List[torch.Tensor]]) -> List[np.ndarray]:
    if isinstance(batch, list):
        tensors = batch
    else:
        # Erwartet NCHW Float [0..1] oder [0..255]
        if batch.ndim == 3:
            batch = batch.unsqueeze(0)
        tensors = [t for t in batch]
    imgs: List[np.ndarray] = []
    for t in tensors:
        if t.dtype != torch.float32:
            t = t.float()
        if t.max() <= 1.0:
            t = t * 255.0
        arr = t.detach().cpu().numpy()
        # NCHW -> HWC (RGB)
        arr = np.transpose(arr, (1, 2, 0)).astype(np.uint8)
        imgs.append(arr)
    return imgs


@register_model(
    "yolo_detect",
    {
        "model_path": {
            "type": "str",
            "default": "yolov8n.pt",
            "description": "Pfad oder Alias zu Ultralytics YOLO Modell (.pt oder .onnx)"
        },
        "conf": {"type": "float", "default": 0.25, "min": 0.0, "max": 1.0, "description": "Konfidenz-Schwelle"},
        "iou": {"type": "float", "default": 0.45, "min": 0.0, "max": 1.0, "description": "IoU-Schwelle für NMS"},
        "threshold": {"type": "float", "default": 0.3, "min": 0.0, "max": 1.0, "description": "Score-Schwelle für Akzeptanz"},
        "imgsz": {"type": "int", "default": 640, "min": 160, "max": 1280, "description": "Eingangsgröße für YOLO"}
    },
    description="YOLO Objekterkennung (Ultralytics)",
    category="detection",
)
class YOLODetectorModel(BaseModel):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._class_names: Dict[int, str] = {}

    def _create_model(self):  # type: ignore[override]
        if UltralyticsYOLO is None:
            raise RuntimeError("Ultralytics ist nicht installiert. Bitte 'pip install ultralytics' ausführen.")
        
        # Pfad auflösen: Wenn Datei lokal existiert, nimm absoluten Pfad
        # Wenn relativer Pfad nicht existiert, versuche relativ zum Project-Root
        import os
        final_path = self.model_path
        
        # 1. Prüfe relativen/absoluten Pfad direkt
        if not os.path.exists(final_path):
            # 2. Prüfe relativ zum Projekt-Root (zwei Ebenen hoch von backend/models)
            # backend/models/yolo.py -> backend/models -> backend -> root
            root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
            candidate = os.path.join(root_dir, final_path)
            if os.path.exists(candidate):
                final_path = candidate
        
        if os.path.exists(final_path):
            final_path = os.path.abspath(final_path)
            
        model = UltralyticsYOLO(final_path)
        # Merke Klassennamen für spätere Annotationen
        names = getattr(model, "names", None)
        if isinstance(names, dict):
            self._class_names = {int(k): v for k, v in names.items()}
        elif isinstance(names, list):
            self._class_names = {idx: name for idx, name in enumerate(names)}
        else:
            self._class_names = {}
        return model

    def _preprocess(self, batch: torch.Tensor) -> torch.Tensor:  # unused, wir nutzen Ultralytics direkt
        return batch

    def _postprocess(self, output) -> Dict[str, Any]:  # unused
        return output

    def infer(self, batch: Union[torch.Tensor, List[torch.Tensor]]):  # type: ignore[override]
        if not self._initialized:
            self.initialize()
        start = time.perf_counter()
        images = _to_numpy_images(batch)
        # Ultralytics liefert Liste von Results
        # Umschalten auf Tracking-Modus für konsistente IDs über Frames hinweg
        results = self._model.track(
            images,
            conf=self.conf,
            iou=self.iou,
            imgsz=self.imgsz,
            device=self.device if self.device in ("cpu", "cuda") else 0,
            verbose=False,
            persist=True,
            tracker="bytetrack.yaml"
        )
        # Score-Heuristik: Durchschnitt der Top-5 Konfidenzen über alle Bilder
        scores: List[float] = []
        boxes_all: List[List[float]] = []
        detections_all: List[List[Dict[str, Any]]] = []
        class_summary_all: List[Dict[str, Any]] = []
        for r in results:
            confs = r.boxes.conf.detach().cpu().numpy().tolist() if getattr(r, "boxes", None) is not None else []
            confs_sorted = sorted(confs, reverse=True)
            score = float(np.mean(confs_sorted[:5])) if confs_sorted else 0.0
            scores.append(score)
            # Optional: erste Boxen exportieren
            detections: List[Dict[str, Any]] = []
            if getattr(r, "boxes", None) is not None and len(r.boxes) > 0:
                boxes_tensor = r.boxes.xyxy.detach().cpu().numpy()
                conf_tensor = r.boxes.conf.detach().cpu().numpy().tolist()
                cls_tensor = (
                    r.boxes.cls.detach().cpu().numpy().tolist()
                    if getattr(r.boxes, "cls", None) is not None
                    else [None] * len(conf_tensor)
                )
                # Speichere nur erste 50 Detections für Export (Performance)
                limit = min(len(conf_tensor), 50)
                limited_boxes = boxes_tensor[:limit]
                limited_confs = conf_tensor[:limit]
                limited_cls = cls_tensor[:limit]
                boxes_all.append(limited_boxes.tolist())
                for idx in range(limit):
                    class_id = int(limited_cls[idx]) if limited_cls[idx] is not None else None
                    label = self._class_names.get(class_id, None) if class_id is not None else None
                    detections.append(
                        {
                            "box": limited_boxes[idx].tolist(),
                            "confidence": float(limited_confs[idx]),
                            "class_id": class_id,
                            "label": label,
                        }
                    )
            else:
                boxes_all.append([])
            detections_all.append(detections)

            summary: Dict[str, Any] = {}
            for det in detections:
                label = det.get("label") or (f"class_{det.get('class_id')}" if det.get("class_id") is not None else "unknown")
                entry = summary.setdefault(label, {"count": 0, "max_confidence": 0.0})
                entry["count"] += 1
                entry["max_confidence"] = max(entry["max_confidence"], det.get("confidence", 0.0))
            class_summary_all.append(summary)

        scores_t = torch.tensor(scores, dtype=torch.float32)
        preds = (scores_t >= float(self.threshold)).float()
        
        # Zusatz-Metriken für Export aufbereiten (letzter Frame im Batch als Repräsentant oder Liste)
        # Hier vereinfacht: wir liefern Listen zurück, Pipeline muss sie zuordnen.
        # Da infer() meist Batch=1 bei Stream ist, passt das.
        
        import json
        meta_list = []
        for i, det_list in enumerate(detections_all):
            # Suche Ball und Personen
            ball_confs = [d['confidence'] for d in det_list if d['label'] == 'sports ball']
            person_confs = [d['confidence'] for d in det_list if d['label'] == 'person']
            goal_confs = [d['confidence'] for d in det_list if d['label'] in ['soccer goal', 'goal']] # Falls custom trained
            
            ball_conf = max(ball_confs) if ball_confs else 0.0
            goal_conf = max(goal_confs) if goal_confs else 0.0
            player_count = len(person_confs)
            
            # Highlight-Regel (Beispiel)
            is_highlight = (ball_conf > 0.5 and player_count >= 3) or (ball_conf > 0.6 and goal_conf > 0.4)
            
            meta_list.append({
                "detections_json": json.dumps(det_list),
                "class_summary_json": json.dumps(class_summary_all[i]),
                "ball_confidence": ball_conf,
                "goal_confidence": goal_conf,
                "player_count": player_count,
                "highlights": "YES" if is_highlight else ""
            })

        return {
            "scores": scores_t,
            "predictions": preds,
            "boxes": boxes_all,
            "detections": detections_all,
            "class_summaries": class_summary_all,
            "meta": meta_list, # Neue Metadaten für CSV
            "time_ms": (time.perf_counter() - start) * 1000.0,
        }


    @classmethod
    def get_parameter_schema(cls) -> Dict[str, ModelParameter]:
        return {
            "model_path": ModelParameter(
                name="model_path",
                type="str",
                default="yolov8n.pt",
                description="Pfad oder Alias zu Ultralytics YOLO Modell (.pt oder .onnx)"
            ),
            "conf": ModelParameter(
                name="conf",
                type="float",
                default=0.25,
                min_value=0.0,
                max_value=1.0,
                description="Konfidenz-Schwelle"
            ),
            "iou": ModelParameter(
                name="iou",
                type="float",
                default=0.45,
                min_value=0.0,
                max_value=1.0,
                description="IoU-Schwelle für NMS"
            ),
            "threshold": ModelParameter(
                name="threshold",
                type="float",
                default=0.3,
                min_value=0.0,
                max_value=1.0,
                description="Score-Schwelle für Akzeptanz"
            ),
            "imgsz": ModelParameter(
                name="imgsz",
                type="int",
                default=640,
                min_value=160,
                max_value=1280,
                description="Eingangsgröße für YOLO"
            ),
        }

@register_model(
    "yolo_pose",
    {
        "model_path": {
            "type": "str",
            "default": "yolov8n-pose.pt",
            "description": "Pfad oder Alias zu Ultralytics YOLO Pose (.pt oder .onnx)"
        },
        "conf": {"type": "float", "default": 0.25, "min": 0.0, "max": 1.0, "description": "Konfidenz-Schwelle"},
        "threshold": {"type": "float", "default": 0.3, "min": 0.0, "max": 1.0, "description": "Score-Schwelle für Akzeptanz"},
        "imgsz": {"type": "int", "default": 640, "min": 160, "max": 1280, "description": "Eingangsgröße"}
    },
    description="YOLO Pose (Ultralytics)",
    category="pose",
)
class YOLOPoseModel(BaseModel):
    def _create_model(self):  # type: ignore[override]
        if UltralyticsYOLO is None:
            raise RuntimeError("Ultralytics ist nicht installiert. Bitte 'pip install ultralytics' ausführen.")
        return UltralyticsYOLO(self.model_path)

    def _preprocess(self, batch: torch.Tensor) -> torch.Tensor:
        return batch

    def _postprocess(self, output) -> Dict[str, Any]:
        return output

    def infer(self, batch: Union[torch.Tensor, List[torch.Tensor]]):  # type: ignore[override]
        if not self._initialized:
            self.initialize()
        start = time.perf_counter()
        images = _to_numpy_images(batch)
        results = self._model.predict(
            images,
            conf=self.conf,
            imgsz=self.imgsz,
            device=self.device if self.device in ("cpu", "cuda") else 0,
            verbose=False,
            task="pose",
        )
        # Score-Heuristik: durchschnittliche Keypoint-Confidence
        scores: List[float] = []
        kps_all: List[Any] = []
        for r in results:
            kps = r.keypoints
            if kps is None or getattr(kps, 'data', None) is None:
                scores.append(0.0)
                kps_all.append([])
                continue
            data = kps.data  # [n, 17, 3]
            conf = data[..., 2].detach().cpu().numpy()
            score = float(np.mean(conf)) if conf.size > 0 else 0.0
            scores.append(score)
            kps_all.append(data.detach().cpu().numpy().tolist())

        scores_t = torch.tensor(scores, dtype=torch.float32)
        preds = (scores_t >= float(self.threshold)).float()
        return {
            "scores": scores_t,
            "predictions": preds,
            "keypoints": kps_all,
            "time_ms": (time.perf_counter() - start) * 1000.0,
        }


    @classmethod
    def get_parameter_schema(cls) -> Dict[str, ModelParameter]:
        return {
            "model_path": ModelParameter(
                name="model_path",
                type="str",
                default="yolov8n-pose.pt",
                description="Pfad oder Alias zu Ultralytics YOLO Pose (.pt oder .onnx)"
            ),
            "conf": ModelParameter(
                name="conf",
                type="float",
                default=0.25,
                min_value=0.0,
                max_value=1.0,
                description="Konfidenz-Schwelle"
            ),
            "threshold": ModelParameter(
                name="threshold",
                type="float",
                default=0.3,
                min_value=0.0,
                max_value=1.0,
                description="Score-Schwelle für Akzeptanz"
            ),
            "imgsz": ModelParameter(
                name="imgsz",
                type="int",
                default=640,
                min_value=160,
                max_value=1280,
                description="Eingangsgröße"
            ),
        }

