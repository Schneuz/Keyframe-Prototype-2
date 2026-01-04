"""
Zentrale Pipeline-Validierung für Block-Konfigurationen.
"""
from typing import Dict, Any, List, Tuple
import os


def validate_pipeline_blocks(blocks: List[Dict[str, Any]]) -> Tuple[List[str], List[str]]:
    """
    Validiert eine Liste von Block-Dictionaries.
    Returns: (errors, warnings)
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not blocks:
        warnings.append("Pipeline ist leer")
        return errors, warnings

    # Struktur & Typen prüfen
    for i, block in enumerate(blocks):
        if not isinstance(block, dict):
            errors.append(f"Block {i} ist kein gültiges Objekt")
            continue
        for field in ["id", "type", "name"]:
            if field not in block:
                errors.append(f"Block {i} fehlt erforderliches Feld '{field}'")

        if "type" in block:
            valid_types = [
                "import",
                "source",
                "downscale",
                "filter",
                "ai",
                "batch_analyzer",
                "analysis_limit",
                "export",
            ]
            if block["type"] not in valid_types:
                errors.append(f"Block {i} hat ungültigen Typ '{block['type']}'")

    enabled_blocks = [b for b in blocks if b.get("enabled", True)]
    if not enabled_blocks:
        errors.append("Keine aktiven Blöcke in der Pipeline")
    else:
        # Import/Source Hinweis
        has_import = any(b.get("type") == "import" for b in enabled_blocks)
        has_source = any(b.get("type") == "source" for b in enabled_blocks)
        if not has_import and not has_source:
            warnings.append("Kein Import- oder Source-Block in der Pipeline")

        # Video-Quelle prüfen (Import-Block)
        has_video_source = False
        for block in enabled_blocks:
            if block.get("type") == "import":
                cfg = block.get("config", {})
                p = cfg.get("source_path", "")
                if p and os.path.exists(p):
                    has_video_source = True
                    break
        if not has_video_source:
            uploads_dir = "uploads"
            if os.path.exists(uploads_dir):
                video_files = [
                    f
                    for f in os.listdir(uploads_dir)
                    if f.lower().endswith((".mp4", ".avi", ".mov", ".mkv"))
                ]
                if video_files:
                    has_video_source = True
        if not has_video_source:
            errors.append(
                "Keine Video-Quelle gefunden. Bitte Video hochladen oder Import-Block konfigurieren."
            )

        # Analysis-Limit prüfen
        for block in [b for b in enabled_blocks if b.get("type") == "analysis_limit"]:
            max_frames = block.get("config", {}).get("max_frames", 0)
            if max_frames < 0:
                errors.append(
                    f"Analysis-Limit-Block '{block.get('name','Unbekannt')}' hat negative max_frames"
                )

    return errors, warnings


