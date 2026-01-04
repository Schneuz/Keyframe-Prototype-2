import os
import json
import argparse
from datetime import datetime

# Verfügbare TRIAGE-Subfilter (siehe backend/api/pipeline.py → triage_filter_analysis)
TRIAGE_FILTERS = [
    "lumina", "blurr", "histogram", "contrast", "saturation"
]

# Bekannte AI-Modelle (Registry). Optional: zur Laufzeit aus Registry ermitteln.
KNOWN_AI_MODELS = [
    "shot_boundary", "aesthetic", "laion_aesthetic", "tvl1_motion", "yolo_detect", "yolo_pose"
]


def _find_default_video(uploads_dir: str) -> str | None:
    if not os.path.isdir(uploads_dir):
        return None
    candidates = [
        f for f in os.listdir(uploads_dir)
        if f.lower().endswith((".mp4", ".avi", ".mov", ".mkv"))
    ]
    if not candidates:
        return None
    # Bevorzuge kleinere Datei für Tests
    candidates.sort(key=lambda n: os.path.getsize(os.path.join(uploads_dir, n)))
    return os.path.abspath(os.path.join(uploads_dir, candidates[0]))


def make_import_block(video_path: str) -> dict:
    return {
        "id": "import-block",
        "type": "import",
        "name": "Import",
        "enabled": True,
        "config": {"source_type": "file", "source_path": video_path},
    }


def make_analysis_limit_block(max_frames: int) -> dict:
    return {
        "id": "analysis-limit",
        "type": "analysis_limit",
        "name": "Limit",
        "enabled": True,
        "config": {"max_frames": int(max_frames)},
    }


def make_triage_block(filter_name: str) -> dict:
    # Verwende Objekt-Form, damit Logger (log_pipeline_configuration_for_start)
    # auf f.get(...) zugreifen kann.
    # Füge Standard-Schwellenwerte hinzu (können in config.json überschrieben werden)
    standard_thresholds = {
        "lumina": {"threshold_min": 0.2, "threshold_max": 0.8},
        "blurr": {"threshold": 0.1},
        "histogram": {"threshold": 0.3},
        "contrast": {"threshold": 0.1},
        "saturation": {"threshold": 0.1},
    }
    filter_config = {"name": filter_name, "enabled": True}
    # Füge Standard-Schwellenwerte hinzu, falls vorhanden
    if filter_name in standard_thresholds:
        filter_config.update(standard_thresholds[filter_name])
    return {
        "id": f"triage_{filter_name}",
        "type": "filter",
        "name": f"Triage {filter_name}",
        "enabled": True,
        "config": {"filters": [filter_config]},
    }


def make_ai_block(model_name: str) -> dict:
    # Standard-Parameter-Werte pro Modell (basierend auf Registry-Defaults)
    # Diese werden in config.json geschrieben, können aber überschrieben werden
    model_defaults_map = {
        "shot_boundary": {
            "threshold": 0.7,
            "feat_dim": 128,
        },
        "aesthetic": {
            "threshold": 0.5,
            "feat_dim": 256,
            "score_scale": 1.0,
        },
        "laion_aesthetic": {
            "threshold": 0.4,
            "clip_model": "ViT-L/14",
            "clip_pretrained": "laion2b_s32b_b82k",
            "regressor_dim": 768,
        },
        "tvl1_motion": {
            "threshold": 0.08,
            "lambda_": 0.15,
            "nscales": 5,
            "warps": 5,
        },
        "yolo_detect": {
            "threshold": 0.3,
            "model_path": "yolov8n.pt",
            "conf": 0.25,
            "iou": 0.45,
            "imgsz": 640,
        },
        "yolo_pose": {
            "threshold": 0.3,
            "model_path": "yolov8n-pose.pt",
            "conf": 0.25,
            "imgsz": 640,
        },
    }
    
    # Starte mit Standard-Werten für dieses Modell (falls vorhanden)
    ai_filter_config = {"name": model_name}
    if model_name in model_defaults_map:
        ai_filter_config.update(model_defaults_map[model_name])
    # Preprocessing-Defaults pro Modell
    preprocess_defaults = {
        "shot_boundary": {
            "resize_to": 224,
            "normalize": "hist_eq",
            "colorspace": "hsv",
            "sliding_average": 3,
            "vid_stride": 1,
        },
        "aesthetic": {
            "resize_to": 224,
            "normalize": "clip",
            "colorspace": "rgb",
            "deblur": False,
            "vid_stride": 1,
        },
        "laion_aesthetic": {
            "resize_to": 224,
            "normalize": "openclip",
            "colorspace": "rgb",
            "deblur": False,
            "vid_stride": 1,
        },
        "tvl1_motion": {
            "target_width": 320,
            "target_height": 180,
            "normalize": "hist_eq",
            "colorspace": "gray",
            "pre_filter": "gaussian",
            "gaussian_ksize": 3,
            "vid_stride": 1,
        },
        "yolo_detect": {
            "resize_to": 640,
            "colorspace": "rgb",
            "vid_stride": 1,
        },
        "yolo_pose": {
            "resize_to": 640,
            "colorspace": "rgb",
            "vid_stride": 2,
        },
    }
    if model_name in preprocess_defaults:
        ai_filter_config["preprocess"] = preprocess_defaults[model_name]
    
    return {
        "id": f"ai_{model_name}",
        "type": "ai",
        "name": f"AI {model_name}",
        "enabled": True,
        # Neueres Format: mehrere Modelle wären "ai_filters" – hier nur eines
        "config": {
            "ai_filters": [ai_filter_config],
            "device": "auto",  # Block-Level-Config
            "use_original_frame": False,
        },
    }


def make_export_block(local_dir: str) -> dict:
    return {
        "id": "export",
        "type": "export",
        "name": "Export",
        "enabled": True,
        "config": {
            "mode": "ui_and_local",
            "local_directory": local_dir,  # wird beim Batch-Run ggf. überschrieben
            "include_metrics": True,
            "include_filter_summary": True,
            "image_format": "jpeg",
        },
    }


def save_config(dst_dir: str, name: str, blocks: list[dict]) -> str:
    cfg = {
        "blocks": blocks,
        "metadata": {"version": "2.0", "created_at": datetime.now().isoformat()},
    }
    path = os.path.join(dst_dir, f"{name}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="Generiert 1-Filter-Configs für Triage und AI")
    ap.add_argument("--uploads", default="uploads", help="Uploads-Ordner mit Testvideo")
    ap.add_argument("--video", default=None, help="Optional: konkretes Testvideo")
    ap.add_argument("--out", default=os.path.join("tests", "configs"), help="Zielordner für JSON-Configs")
    ap.add_argument("--max-frames", type=int, default=150)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    video = args.video or _find_default_video(args.uploads)
    if not video:
        raise SystemExit("Kein Testvideo gefunden. Bitte --video angeben oder Datei in uploads/ ablegen.")

    # Export-Verzeichnis als Platzhalter – beim Lauf überschrieben
    placeholder_export = os.path.join("exports", "placeholder")

    common = [make_import_block(video), make_analysis_limit_block(args.max_frames)]

    # Triage
    for filt in TRIAGE_FILTERS:
        blocks = common + [make_triage_block(filt), make_export_block(placeholder_export)]
        save_config(args.out, f"triage__{filt}", blocks)

    # AI
    for model in KNOWN_AI_MODELS:
        blocks = common + [make_ai_block(model), make_export_block(placeholder_export)]
        save_config(args.out, f"ai__{model}", blocks)

    print(f"Configs erzeugt in: {args.out}\nVideo: {video}")


if __name__ == "__main__":
    main()


