"""
API-Endpoints für Block Management.
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Dict, Any, List, Optional
from pydantic import BaseModel

from ..core.blocks.base import BlockType
from ..core.blocks.triage import TriageBlockConfig, TriageBlock
from ..core.blocks.batch_analyzer import BatchAnalyzerConfig, BatchAnalyzerBlock

router = APIRouter(prefix="/api/blocks", tags=["blocks"])

# Globale Pipeline-Konfiguration (in Produktion würde das in einer Datenbank gespeichert)
pipeline_config = {
    "blocks": [
        {
            "id": "import-block",
            "type": "import",
            "name": "Video Import",
            "enabled": True,
            "config": {
                "source_type": "file",
                "source_path": ""
            }
        },
        {
            "id": "analysis-limit-block",
            "type": "analysis_limit",
            "name": "Analysis Limit",
            "enabled": True,
            "config": {
                "max_frames": 10
            }
        },
        {
            "id": "downscale-block",
            "type": "downscale",
            "name": "Downscale",
            "enabled": True,
            "config": {
                "target_width": 640,
                "target_height": 360
            }
        },
        {
            "id": "triage-filter-block",
            "type": "filter",
            "name": "Triage Filter",
            "enabled": True,
            "config": {
                "filters": [
                    {
                        "name": "BlurVariance",
                        "type": "blurr",
                        "enabled": True,
                        "threshold": 0.1
                    },
                    {
                        "name": "VarLuma",
                        "type": "luma",
                        "enabled": True,
                        "threshold": 0.1
                    }
                ],
                "top_k_enabled": False,
                "top_k": 100
            }
        },
        {
            "id": "ai-filter-block",
            "type": "ai",
            "name": "AI Filter",
            "enabled": False,
            "config": {
                "model_type": "standard",
                "batch_size": 1,
                "threshold": 0.5,
                "preprocessor_enabled": True,
                "normalize_input": True,
                "top_k_enabled": False,
                "top_k": 100
            }
        },
        {
            "id": "export-block",
            "type": "export",
            "name": "Export",
            "enabled": True,
            "config": {
                "output_format": "json",
                "include_metadata": True
            }
        }
    ],
    "metadata": {
        "version": "2.0",
        "created_at": "2025-01-10T23:43:00Z",
        "updated_at": "2025-01-10T23:43:00Z"
    }
}


# Pydantic Models
class BlockConfigRequest(BaseModel):
    type: str
    name: str
    description: str = ""
    enabled: bool = True
    config: Dict[str, Any] = {}


class BlockUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    enabled: Optional[bool] = None
    config: Optional[Dict[str, Any]] = None


class BlockMoveRequest(BaseModel):
    target_position: int


class FilterReorderRequest(BaseModel):
    filter_order: List[str]


class BlockResponse(BaseModel):
    id: str
    type: str
    name: str
    description: str
    enabled: bool
    position: int
    config: Dict[str, Any]


class PipelineResponse(BaseModel):
    blocks: List[BlockResponse]
    metadata: Dict[str, Any]


# Wichtig: Spezifische Routen VOR generischen wie "/{block_id}" definieren,
# sonst wird z.B. "/types" fälschlich als block_id gematcht → 404
BLOCK_TYPES = (
    {"type": "import", "name": "Import", "description": "Video-Import"},
    {"type": "source", "name": "Source", "description": "Video-Quelle"},
    {"type": "downscale", "name": "Downscale", "description": "Auflösung reduzieren"},
    {"type": "filter", "name": "Triage-Filter", "description": "Frame-Filterung"},
    {"type": "ai", "name": "AI-Analyse", "description": "AI-basierte Analyse"},
    {"type": "batch_analyzer", "name": "Batch-Analyse", "description": "Batch-Analyse mit AI-Filter"},
    {"type": "analysis_limit", "name": "Analysis-Limit", "description": "Frame-Limit"},
    {"type": "export", "name": "Export", "description": "Ergebnis-Export"},
)


@router.get("/types")
async def get_block_types():
    """Gibt alle verfügbaren Block-Typen zurück."""
    return {"block_types": list(BLOCK_TYPES)}

# Block Management Endpoints
@router.post("/add", response_model=BlockResponse)
async def add_block(request: BlockConfigRequest):
    """Fügt einen neuen Block zur Pipeline hinzu."""
    try:
        # Validiere Block-Typ
        try:
            block_type = BlockType(request.type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Ungültiger Block-Typ: {request.type}")
        
        # Erstelle Block-Konfiguration
        if block_type == BlockType.FILTER:
            block_config = TriageBlockConfig(
                name=request.name,
                description=request.description,
                enabled=request.enabled,
                **request.config
            )
        else:
            # Für andere Block-Typen (wird später erweitert)
            block_config = {
                "id": f"block_{len(pipeline_config['blocks'])}",
                "type": request.type,
                "name": request.name,
                "description": request.description,
                "enabled": request.enabled,
                "position": len(pipeline_config['blocks']),
                "config": request.config
            }
        
        # Füge Block hinzu
        pipeline_config['blocks'].append(block_config)
        pipeline_config['metadata']['updated_at'] = "2025-01-10T23:43:00Z"  # In Produktion: datetime.now().isoformat()
        
        return BlockResponse(
            id=block_config.id if hasattr(block_config, 'id') else block_config['id'],
            type=request.type,
            name=request.name,
            description=request.description,
            enabled=request.enabled,
            position=len(pipeline_config['blocks']) - 1,
            config=request.config
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Hinzufügen des Blocks: {str(e)}")


@router.put("/{block_id}/update", response_model=BlockResponse)
async def update_block(block_id: str, request: BlockUpdateRequest):
    """Aktualisiert einen bestehenden Block."""
    try:
        # Finde Block
        block_index = None
        for i, block in enumerate(pipeline_config['blocks']):
            block_id_attr = block.id if hasattr(block, 'id') else block.get('id')
            if block_id_attr == block_id:
                block_index = i
                break
        
        if block_index is None:
            raise HTTPException(status_code=404, detail=f"Block '{block_id}' nicht gefunden")
        
        # Aktualisiere Block
        block = pipeline_config['blocks'][block_index]
        
        if hasattr(block, 'name'):  # TriageBlockConfig
            if request.name is not None:
                block.name = request.name
            if request.description is not None:
                block.description = request.description
            if request.enabled is not None:
                block.enabled = request.enabled
            if request.config is not None:
                # Aktualisiere Konfiguration
                for key, value in request.config.items():
                    if hasattr(block, key):
                        setattr(block, key, value)
        else:  # Dict-basierte Konfiguration
            if request.name is not None:
                block['name'] = request.name
            if request.description is not None:
                block['description'] = request.description
            if request.enabled is not None:
                block['enabled'] = request.enabled
            if request.config is not None:
                block['config'].update(request.config)
        
        pipeline_config['metadata']['updated_at'] = "2025-01-10T23:43:00Z"
        
        return BlockResponse(
            id=block_id,
            type=block.type.value if hasattr(block, 'type') else block['type'],
            name=block.name if hasattr(block, 'name') else block['name'],
            description=block.description if hasattr(block, 'description') else block['description'],
            enabled=block.enabled if hasattr(block, 'enabled') else block['enabled'],
            position=block_index,
            config=block.config if hasattr(block, 'config') else block['config']
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Aktualisieren des Blocks: {str(e)}")


@router.delete("/{block_id}")
async def delete_block(block_id: str):
    """Löscht einen Block aus der Pipeline."""
    try:
        # Finde Block
        block_index = None
        for i, block in enumerate(pipeline_config['blocks']):
            block_id_attr = block.id if hasattr(block, 'id') else block.get('id')
            if block_id_attr == block_id:
                block_index = i
                break
        
        if block_index is None:
            raise HTTPException(status_code=404, detail=f"Block '{block_id}' nicht gefunden")
        
        # Entferne Block
        del pipeline_config['blocks'][block_index]
        
        # Aktualisiere Positionen
        for i, block in enumerate(pipeline_config['blocks']):
            if hasattr(block, 'position'):
                block.position = i
            else:
                block['position'] = i
        
        pipeline_config['metadata']['updated_at'] = "2025-01-10T23:43:00Z"
        
        return {"ok": True, "message": f"Block '{block_id}' erfolgreich gelöscht"}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Löschen des Blocks: {str(e)}")


@router.post("/{block_id}/move")
async def move_block(block_id: str, request: BlockMoveRequest):
    """Verschiebt einen Block an eine neue Position."""
    try:
        # Finde Block
        block_index = None
        for i, block in enumerate(pipeline_config['blocks']):
            block_id_attr = block.id if hasattr(block, 'id') else block.get('id')
            if block_id_attr == block_id:
                block_index = i
                break
        
        if block_index is None:
            raise HTTPException(status_code=404, detail=f"Block '{block_id}' nicht gefunden")
        
        target_position = request.target_position
        
        if target_position < 0 or target_position >= len(pipeline_config['blocks']):
            raise HTTPException(status_code=400, detail="Ungültige Position")
        
        # Verschiebe Block
        block = pipeline_config['blocks'].pop(block_index)
        pipeline_config['blocks'].insert(target_position, block)
        
        # Aktualisiere Positionen
        for i, block in enumerate(pipeline_config['blocks']):
            if hasattr(block, 'position'):
                block.position = i
            else:
                block['position'] = i
        
        pipeline_config['metadata']['updated_at'] = "2025-01-10T23:43:00Z"
        
        return {"ok": True, "message": f"Block '{block_id}' an Position {target_position} verschoben"}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Verschieben des Blocks: {str(e)}")


@router.post("/{block_id}/filters/reorder")
async def reorder_filters(block_id: str, request: FilterReorderRequest):
    """Ändert die Reihenfolge der Filter in einem Triage-Block."""
    try:
        # Finde Block
        block = None
        for b in pipeline_config['blocks']:
            block_id_attr = b.id if hasattr(b, 'id') else b.get('id')
            if block_id_attr == block_id:
                block = b
                break
        
        if block is None:
            raise HTTPException(status_code=404, detail=f"Block '{block_id}' nicht gefunden")
        
        # Prüfe ob es ein Triage-Block ist
        if not hasattr(block, 'reorder_filters'):
            raise HTTPException(status_code=400, detail="Block ist kein Triage-Block")
        
        # Reordere Filter
        success = block.reorder_filters(request.filter_order)
        if not success:
            raise HTTPException(status_code=400, detail="Fehler beim Neuordnen der Filter")
        
        pipeline_config['metadata']['updated_at'] = "2025-01-10T23:43:00Z"
        
        return {"ok": True, "message": "Filter erfolgreich neu geordnet"}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Neuordnen der Filter: {str(e)}")


@router.get("/{block_id}", response_model=BlockResponse)
async def get_block(block_id: str):
    """Gibt einen spezifischen Block zurück."""
    try:
        # Finde Block
        for i, block in enumerate(pipeline_config['blocks']):
            block_id_attr = block.id if hasattr(block, 'id') else block.get('id')
            if block_id_attr == block_id:
                return BlockResponse(
                    id=block_id,
                    type=block.type.value if hasattr(block, 'type') else block['type'],
                    name=block.name if hasattr(block, 'name') else block['name'],
                    description=block.description if hasattr(block, 'description') else block['description'],
                    enabled=block.enabled if hasattr(block, 'enabled') else block['enabled'],
                    position=i,
                    config=block.config if hasattr(block, 'config') else block['config']
                )
        
        raise HTTPException(status_code=404, detail=f"Block '{block_id}' nicht gefunden")
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen des Blocks: {str(e)}")


@router.get("/", response_model=PipelineResponse)
async def get_all_blocks():
    """Gibt alle Blöcke der Pipeline zurück."""
    try:
        blocks = []
        for i, block in enumerate(pipeline_config['blocks']):
            blocks.append(BlockResponse(
                id=block.id if hasattr(block, 'id') else block.get('id'),
                type=block.type.value if hasattr(block, 'type') else block['type'],
                name=block.name if hasattr(block, 'name') else block['name'],
                description=block.description if hasattr(block, 'description') else block['description'],
                enabled=block.enabled if hasattr(block, 'enabled') else block['enabled'],
                position=i,
                config=block.config if hasattr(block, 'config') else block['config']
            ))
        
        return PipelineResponse(
            blocks=blocks,
            metadata=pipeline_config['metadata']
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen der Blöcke: {str(e)}")


@router.post("/validate")
async def validate_pipeline():
    """Validiert die gesamte Pipeline-Konfiguration."""
    try:
        errors = []
        warnings = []
        
        # Prüfe ob Pipeline leer ist
        if not pipeline_config['blocks']:
            warnings.append("Pipeline ist leer")
            return {
                "valid": True,
                "errors": errors,
                "warnings": warnings
            }
        
        # Prüfe Block-Reihenfolge
        enabled_blocks = [b for b in pipeline_config['blocks'] 
                         if (b.enabled if hasattr(b, 'enabled') else b.get('enabled', True))]
        
        if not enabled_blocks:
            errors.append("Keine aktiven Blöcke in der Pipeline")
        
        # Prüfe ob Source-Block vorhanden ist
        has_source = any(
            (b.type == BlockType.SOURCE if hasattr(b, 'type') else b.get('type') == 'source')
            for b in enabled_blocks
        )
        
        if not has_source:
            errors.append("Kein Source-Block in der Pipeline")
        
        # Prüfe Triage-Blöcke
        triage_blocks = [b for b in enabled_blocks 
                        if (b.type == BlockType.FILTER if hasattr(b, 'type') else b.get('type') == 'filter')]
        
        for triage_block in triage_blocks:
            if hasattr(triage_block, 'filters'):
                if not triage_block.filters:
                    warnings.append(f"Triage-Block '{triage_block.name}' hat keine Filter")
                else:
                    enabled_filters = [f for f in triage_block.filters if f.enabled]
                    if not enabled_filters:
                        warnings.append(f"Triage-Block '{triage_block.name}' hat keine aktiven Filter")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler bei der Pipeline-Validierung: {str(e)}")


# Utility-Funktionen
def get_pipeline_config():
    """Gibt die aktuelle Pipeline-Konfiguration zurück."""
    return pipeline_config


def set_pipeline_config(config: Dict[str, Any]):
    """Setzt eine neue Pipeline-Konfiguration."""
    global pipeline_config
    pipeline_config = config
    pipeline_config['metadata']['updated_at'] = "2025-01-10T23:43:00Z"
