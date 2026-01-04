"""
API-Endpoints für Preset Management.
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any, List
from pydantic import BaseModel
import json
import os
from pathlib import Path

router = APIRouter(prefix="/api/presets", tags=["presets"])

# Preset-Verzeichnis
PRESETS_DIR = Path("config/presets")
PRESETS_DIR.mkdir(parents=True, exist_ok=True)


# Pydantic Models
class PresetData(BaseModel):
    name: str
    description: str = ""
    blocks: List[Dict[str, Any]]
    metadata: Dict[str, Any] = {}


class PresetListResponse(BaseModel):
    presets: List[str]


class PresetResponse(BaseModel):
    name: str
    description: str
    blocks: List[Dict[str, Any]]
    metadata: Dict[str, Any]


# Preset Management Endpoints
@router.get("/", response_model=PresetListResponse)
async def list_presets():
    """Gibt alle verfügbaren Presets zurück."""
    try:
        presets = []
        
        # Lade alle JSON-Dateien im Presets-Verzeichnis
        for preset_file in PRESETS_DIR.glob("*.json"):
            preset_name = preset_file.stem
            presets.append(preset_name)
        
        # Sortiere alphabetisch
        presets.sort()
        
        return PresetListResponse(presets=presets)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Laden der Presets: {str(e)}")


@router.get("/{preset_name}", response_model=PresetResponse)
async def get_preset(preset_name: str):
    """Lädt ein spezifisches Preset."""
    try:
        preset_file = PRESETS_DIR / f"{preset_name}.json"
        
        if not preset_file.exists():
            raise HTTPException(status_code=404, detail=f"Preset '{preset_name}' nicht gefunden")
        
        with open(preset_file, 'r', encoding='utf-8') as f:
            preset_data = json.load(f)
        
        return PresetResponse(
            name=preset_data.get('name', preset_name),
            description=preset_data.get('description', ''),
            blocks=preset_data.get('blocks', []),
            metadata=preset_data.get('metadata', {})
        )
        
    except HTTPException:
        raise
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail=f"Ungültiges JSON in Preset '{preset_name}'")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Laden des Presets: {str(e)}")


@router.post("/{preset_name}")
async def save_preset(preset_name: str, preset_data: PresetData):
    """Speichert ein Preset."""
    try:
        # Validiere Preset-Name
        if not preset_name or not preset_name.strip():
            raise HTTPException(status_code=400, detail="Preset-Name ist erforderlich")
        
        # Bereinige Preset-Name (entferne ungültige Zeichen)
        clean_name = "".join(c for c in preset_name if c.isalnum() or c in "_-").strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Ungültiger Preset-Name")
        
        # Erstelle Preset-Daten
        preset_dict = {
            "name": preset_data.name,
            "description": preset_data.description,
            "blocks": preset_data.blocks,
            "metadata": {
                **preset_data.metadata,
                "created_at": preset_data.metadata.get("created_at", "2025-01-10T23:43:00Z"),
                "version": preset_data.metadata.get("version", "2.0")
            }
        }
        
        # Speichere Preset
        preset_file = PRESETS_DIR / f"{clean_name}.json"
        
        with open(preset_file, 'w', encoding='utf-8') as f:
            json.dump(preset_dict, f, indent=2, ensure_ascii=False)
        
        return {
            "ok": True,
            "message": f"Preset '{clean_name}' erfolgreich gespeichert",
            "preset_name": clean_name
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Speichern des Presets: {str(e)}")


@router.delete("/{preset_name}")
async def delete_preset(preset_name: str):
    """Löscht ein Preset."""
    try:
        preset_file = PRESETS_DIR / f"{preset_name}.json"
        
        if not preset_file.exists():
            raise HTTPException(status_code=404, detail=f"Preset '{preset_name}' nicht gefunden")
        
        # Lösche Datei
        preset_file.unlink()
        
        return {
            "ok": True,
            "message": f"Preset '{preset_name}' erfolgreich gelöscht"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Löschen des Presets: {str(e)}")


@router.post("/{preset_name}/duplicate")
async def duplicate_preset(preset_name: str, new_name: str):
    """Dupliziert ein bestehendes Preset."""
    try:
        # Lade Original-Preset
        original_file = PRESETS_DIR / f"{preset_name}.json"
        
        if not original_file.exists():
            raise HTTPException(status_code=404, detail=f"Preset '{preset_name}' nicht gefunden")
        
        with open(original_file, 'r', encoding='utf-8') as f:
            original_data = json.load(f)
        
        # Validiere neuen Namen
        if not new_name or not new_name.strip():
            raise HTTPException(status_code=400, detail="Neuer Name ist erforderlich")
        
        clean_new_name = "".join(c for c in new_name if c.isalnum() or c in "_-").strip()
        if not clean_new_name:
            raise HTTPException(status_code=400, detail="Ungültiger neuer Name")
        
        # Prüfe ob neuer Name bereits existiert
        new_file = PRESETS_DIR / f"{clean_new_name}.json"
        if new_file.exists():
            raise HTTPException(status_code=400, detail=f"Preset '{clean_new_name}' existiert bereits")
        
        # Erstelle dupliziertes Preset
        duplicated_data = {
            **original_data,
            "name": clean_new_name,
            "metadata": {
                **original_data.get("metadata", {}),
                "created_at": "2025-01-10T23:43:00Z",
                "duplicated_from": preset_name
            }
        }
        
        # Speichere dupliziertes Preset
        with open(new_file, 'w', encoding='utf-8') as f:
            json.dump(duplicated_data, f, indent=2, ensure_ascii=False)
        
        return {
            "ok": True,
            "message": f"Preset '{preset_name}' erfolgreich dupliziert als '{clean_new_name}'",
            "new_preset_name": clean_new_name
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Duplizieren des Presets: {str(e)}")


@router.get("/{preset_name}/info")
async def get_preset_info(preset_name: str):
    """Gibt Metadaten über ein Preset zurück."""
    try:
        preset_file = PRESETS_DIR / f"{preset_name}.json"
        
        if not preset_file.exists():
            raise HTTPException(status_code=404, detail=f"Preset '{preset_name}' nicht gefunden")
        
        with open(preset_file, 'r', encoding='utf-8') as f:
            preset_data = json.load(f)
        
        # Statistiken berechnen
        blocks = preset_data.get('blocks', [])
        enabled_blocks = [b for b in blocks if b.get('enabled', True)]
        
        # Zähle verschiedene Block-Typen
        block_types = {}
        for block in enabled_blocks:
            block_type = block.get('type', 'unknown')
            block_types[block_type] = block_types.get(block_type, 0) + 1
        
        # Zähle Filter in Triage-Blöcken
        total_filters = 0
        for block in enabled_blocks:
            if block.get('type') == 'filter':
                filters = block.get('config', {}).get('filters', [])
                enabled_filters = [f for f in filters if f.get('enabled', True)]
                total_filters += len(enabled_filters)
        
        return {
            "name": preset_data.get('name', preset_name),
            "description": preset_data.get('description', ''),
            "metadata": preset_data.get('metadata', {}),
            "statistics": {
                "total_blocks": len(blocks),
                "enabled_blocks": len(enabled_blocks),
                "block_types": block_types,
                "total_filters": total_filters
            },
            "file_info": {
                "size_bytes": preset_file.stat().st_size,
                "modified_at": "2025-01-10T23:43:00Z"  # In Produktion: datetime.fromtimestamp(preset_file.stat().st_mtime).isoformat()
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen der Preset-Informationen: {str(e)}")


@router.post("/import")
async def import_preset(file_content: str, preset_name: str = None):
    """Importiert ein Preset aus JSON-String."""
    try:
        # Parse JSON
        try:
            preset_data = json.loads(file_content)
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"Ungültiges JSON: {str(e)}")
        
        # Validiere Preset-Daten
        if not isinstance(preset_data, dict):
            raise HTTPException(status_code=400, detail="Preset-Daten müssen ein JSON-Objekt sein")
        
        if 'blocks' not in preset_data:
            raise HTTPException(status_code=400, detail="Preset muss 'blocks' enthalten")
        
        # Bestimme Preset-Name
        if not preset_name:
            preset_name = preset_data.get('name', 'imported_preset')
        
        # Bereinige Name
        clean_name = "".join(c for c in preset_name if c.isalnum() or c in "_-").strip()
        if not clean_name:
            clean_name = "imported_preset"
        
        # Prüfe ob Name bereits existiert
        preset_file = PRESETS_DIR / f"{clean_name}.json"
        if preset_file.exists():
            raise HTTPException(status_code=400, detail=f"Preset '{clean_name}' existiert bereits")
        
        # Erstelle importiertes Preset
        imported_data = {
            "name": clean_name,
            "description": preset_data.get('description', 'Importiertes Preset'),
            "blocks": preset_data.get('blocks', []),
            "metadata": {
                **preset_data.get('metadata', {}),
                "created_at": "2025-01-10T23:43:00Z",
                "imported": True
            }
        }
        
        # Speichere importiertes Preset
        with open(preset_file, 'w', encoding='utf-8') as f:
            json.dump(imported_data, f, indent=2, ensure_ascii=False)
        
        return {
            "ok": True,
            "message": f"Preset erfolgreich importiert als '{clean_name}'",
            "preset_name": clean_name
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Importieren des Presets: {str(e)}")


@router.get("/{preset_name}/export")
async def export_preset(preset_name: str):
    """Exportiert ein Preset als JSON-String."""
    try:
        preset_file = PRESETS_DIR / f"{preset_name}.json"
        
        if not preset_file.exists():
            raise HTTPException(status_code=404, detail=f"Preset '{preset_name}' nicht gefunden")
        
        with open(preset_file, 'r', encoding='utf-8') as f:
            preset_data = json.load(f)
        
        # Erstelle Export-Daten
        export_data = {
            **preset_data,
            "metadata": {
                **preset_data.get('metadata', {}),
                "exported_at": "2025-01-10T23:43:00Z",
                "export_version": "2.0"
            }
        }
        
        return {
            "preset_name": preset_name,
            "json_content": json.dumps(export_data, indent=2, ensure_ascii=False),
            "size_bytes": len(json.dumps(export_data))
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Exportieren des Presets: {str(e)}")


# Utility-Funktionen
def get_preset_path(preset_name: str) -> Path:
    """Gibt den Pfad zu einem Preset zurück."""
    return PRESETS_DIR / f"{preset_name}.json"


def preset_exists(preset_name: str) -> bool:
    """Prüft ob ein Preset existiert."""
    return get_preset_path(preset_name).exists()


def list_preset_files() -> List[Path]:
    """Gibt alle Preset-Dateien zurück."""
    return list(PRESETS_DIR.glob("*.json"))
