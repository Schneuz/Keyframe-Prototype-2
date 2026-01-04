"""
API-Endpoints für Pipeline-Konfiguration.
"""

from fastapi import APIRouter, HTTPException, UploadFile, File
from typing import Dict, Any, List
from pydantic import BaseModel
import json
import math
import time
import os
import asyncio
import numpy as np
import cv2
from datetime import datetime
import shutil
from backend.core.blocks.audio import AudioPeakBlock, AudioPeakBlockConfig

from .blocks import get_pipeline_config, set_pipeline_config
from backend.api.dto import (
    PipelineConfigRequest,
    PipelineConfigResponse,
    ValidationResponse,
    PipelinePresetRequest,
    PipelinePresetResponse,
)
from backend.core.validation import validate_pipeline_blocks

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])


# Video Upload Endpoint
@router.post("/upload")
async def upload_video(file: UploadFile = File(...)):
    """Lädt ein Video hoch und speichert es im uploads-Verzeichnis."""
    try:
        # Erstelle uploads-Verzeichnis falls es nicht existiert
        uploads_dir = "uploads"
        os.makedirs(uploads_dir, exist_ok=True)
        
        # Validiere Dateityp
        if not file.filename.lower().endswith(('.mp4', '.avi', '.mov', '.mkv', '.webm')):
            raise HTTPException(status_code=400, detail="Nur Video-Dateien sind erlaubt (.mp4, .avi, .mov, .mkv, .webm)")
        
        # Speichere Datei
        file_path = os.path.join(uploads_dir, file.filename)
        
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Aktualisiere Pipeline-Konfiguration automatisch
        config = get_pipeline_config()
        import_block = None
        for block in config.get('blocks', []):
            if block.get('type') == 'import':
                import_block = block
                break
        
        if import_block:
            import_block['config']['source_path'] = file_path
            set_pipeline_config(config)
            logger.info('PIPELINE_UPLOAD', 'Konfiguration aktualisiert', {'file_path': file_path})
        
        return {
            "ok": True,
            "message": f"Video erfolgreich hochgeladen: {file.filename}",
            "file_path": file_path,
            "filename": file.filename
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Hochladen des Videos: {str(e)}")


@router.get("/videos")
async def list_uploaded_videos():
    """Listet alle hochgeladenen Videos auf."""
    try:
        uploads_dir = "uploads"
        if not os.path.exists(uploads_dir):
            return {
                "ok": True,
                "videos": []
            }
        
        video_files = []
        for filename in os.listdir(uploads_dir):
            if filename.lower().endswith(('.mp4', '.avi', '.mov', '.mkv', '.webm')):
                file_path = os.path.join(uploads_dir, filename)
                file_size = os.path.getsize(file_path)
                video_files.append({
                    "filename": filename,
                    "file_path": file_path,
                    "size": file_size
                })
        
        return {
            "ok": True,
            "videos": video_files
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Auflisten der Videos: {str(e)}")


# Pydantic Models
## DTOs jetzt aus backend.api.dto importiert


# Pipeline Configuration Endpoints
@router.get("/config", response_model=PipelineConfigResponse)
async def get_pipeline_configuration():
    """Gibt die aktuelle Pipeline-Konfiguration zurück."""
    try:
        config = get_pipeline_config()
        
        # Konvertiere Block-Objekte zu Dictionaries
        blocks = []
        for block in config['blocks']:
            if hasattr(block, 'to_dict'):
                blocks.append(block.to_dict())
            else:
                blocks.append(block)
        
        return PipelineConfigResponse(
            blocks=blocks,
            metadata=config['metadata']
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen der Pipeline-Konfiguration: {str(e)}")


@router.post("/config")
async def set_pipeline_configuration(request: PipelineConfigRequest):
    """Setzt eine neue Pipeline-Konfiguration."""
    try:
        # Validiere Konfiguration
        validation = await validate_pipeline_configuration(request)
        if not validation.valid:
            raise HTTPException(status_code=400, detail=f"Ungültige Pipeline-Konfiguration: {', '.join(validation.errors)}")
        
        # Erstelle neue Konfiguration
        new_config = {
            "blocks": request.blocks,
            "metadata": {
                **request.metadata,
                "updated_at": "2025-01-10T23:43:00Z"  # In Produktion: datetime.now().isoformat()
            }
        }
        
        # Setze Konfiguration
        set_pipeline_config(new_config)
        
        # Generiere Konfigurationsübersicht
        config_summary = generate_pipeline_summary(request.blocks)
        
        return {
            "ok": True,
            "message": "Pipeline-Konfiguration erfolgreich aktualisiert",
            "warnings": validation.warnings,
            "configuration": {
                "blocks": request.blocks,
                "summary": config_summary,
                "block_count": len(request.blocks),
                "enabled_blocks": len([b for b in request.blocks if b.get('enabled', True)])
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Setzen der Pipeline-Konfiguration: {str(e)}")


@router.get("/validate", response_model=ValidationResponse)
@router.post("/validate", response_model=ValidationResponse)
async def validate_pipeline_configuration(request: PipelineConfigRequest = None):
    """Validiert eine Pipeline-Konfiguration."""
    try:
        # Verwende übergebene Konfiguration oder aktuelle
        if request is None:
            config = get_pipeline_config()
            blocks = config['blocks']
        else:
            blocks = request.blocks
        errors, warnings = validate_pipeline_blocks(blocks)
        return ValidationResponse(valid=len(errors) == 0, errors=errors, warnings=warnings)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler bei der Pipeline-Validierung: {str(e)}")


# Globale Variable für Pipeline-Start-Deduplizierung
pipeline_starting = False

@router.post("/start")
async def start_pipeline():
    """Startet die Pipeline mit Video-Quellen-Validierung."""
    global pipeline_starting
    
    if pipeline_starting:
        raise HTTPException(
            status_code=429, 
            detail="Pipeline-Start bereits in Bearbeitung. Bitte warten Sie."
        )
    
    try:
        pipeline_starting = True
        
        logger.info('PIPELINE_START', 'Pipeline-Start initiiert', {
            'timestamp': time.time(),
            'request_id': f"req_{int(time.time() * 1000)}"
        })
        
        # Erweiterte Validierung mit Video-Quellen-Check
        try:
            config = get_pipeline_config()
            blocks = config.get('blocks', [])
            
            logger.debug('PIPELINE_START', 'Pipeline-Konfiguration geladen', {
                'block_count': len(blocks),
                'enabled_blocks': len([b for b in blocks if b.get('enabled', True)])
            })
            
            # Basis-Validierung
            if not blocks:
                logger.error('PIPELINE_START', 'Pipeline ist leer', {})
                raise HTTPException(status_code=400, detail="Pipeline ist leer")
            
            # Prüfe ob mindestens ein Block vorhanden ist
            valid_blocks = [b for b in blocks if isinstance(b, dict) and b.get('enabled', True)]
            if not valid_blocks:
                logger.error('PIPELINE_START', 'Keine aktiven Blöcke', {
                    'total_blocks': len(blocks),
                    'valid_blocks': len(valid_blocks)
                })
                raise HTTPException(status_code=400, detail="Keine aktiven Blöcke in der Pipeline")
            
            # Video-Quellen-Validierung
            video_source_found = False
            video_path = None
            
            # Suche Import-Block mit Video-Quelle
            for block in valid_blocks:
                if block.get('type') == 'import':
                    block_config = block.get('config', {})
                    source_path = block_config.get('source_path', '')
                    
                    if source_path and os.path.exists(source_path):
                        video_source_found = True
                        video_path = source_path
                        logger.info('PIPELINE_START', 'Video-Quelle gefunden in Import-Block', {
                            'source_path': source_path
                        })
                        break
            
            # Fallback: Prüfe uploads-Verzeichnis
            if not video_source_found:
                uploads_dir = "uploads"
                if os.path.exists(uploads_dir):
                    video_files = [f for f in os.listdir(uploads_dir) 
                                 if f.lower().endswith(('.mp4', '.avi', '.mov', '.mkv'))]
                    if video_files:
                        video_source_found = True
                        video_path = os.path.join(uploads_dir, video_files[0])
                        logger.info('PIPELINE_START', 'Video-Quelle im Upload-Verzeichnis gefunden', {
                            'video_file': video_files[0],
                            'video_path': video_path
                        })
            
            # Fehler wenn keine Video-Quelle gefunden
            if not video_source_found:
                logger.error('PIPELINE_START', 'Keine Video-Quelle gefunden', {
                    'valid_blocks': len(valid_blocks),
                    'uploads_dir_exists': os.path.exists('uploads')
                })
                raise HTTPException(
                    status_code=400, 
                    detail="Keine Video-Quelle gefunden. Bitte laden Sie zuerst ein Video hoch oder konfigurieren Sie einen Import-Block mit einer gültigen Video-Datei."
                )
                
        except HTTPException:
            raise
        except Exception as e:
            logger.error('PIPELINE_START', 'Pipeline-Validierung fehlgeschlagen', {
                'error': str(e)
            })
            raise HTTPException(status_code=400, detail=f"Pipeline-Validierung fehlgeschlagen: {str(e)}")
        
        # Erstelle einfache Pipeline-Implementierung
        logger.info('PIPELINE_START', 'Pipeline-Implementierung erstellt', {
            'config_blocks': len(config.get('blocks', [])),
            'video_path': video_path
        })
        
        # Logge detaillierte Pipeline-Konfiguration
        log_pipeline_configuration_for_start(blocks)
        
        # Simuliere Frame-Verarbeitung mit detaillierten Metriken
        import asyncio
        import random
        
        async def process_pipeline(session_id):
            global pipeline_status, filter_metrics_collection
            
            blocks = config.get('blocks', [])
            processed_frames = 0
            # 0 oder negative Werte bedeuten: unbegrenzt (gesamtes Video)
            max_frames = 0
            
            # Finde Analysis-Limit Block
            for block in blocks:
                if block.get('type') == 'analysis_limit':
                    max_frames = block.get('config', {}).get('max_frames', 0)
                    break
            
            # Initialisiere Metriken für alle aktiven Blöcke
            filter_order: list[str] = []
            for block in blocks:
                if not block.get('enabled', True):
                    continue
                block_type = block.get('type')
                # Triage-Block (ein Eintrag)
                if block_type == 'filter':
                    filter_id = block.get('id', f"filter_{len(filter_metrics_collection)}")
                    filter_name = block.get('name', f"Filter {filter_id}")
                    block_config = block.get('config', {})
                    # Extrahiere Filter-Konfigurationen mit Schwellenwerten aus config.json
                    # Die Werte kommen direkt aus der config.json, wenn gesetzt, sonst aus filter_functions (Standardwerte)
                    filter_config = {}
                    enabled_filters = block_config.get('filters', [])
                    
                    # Hole Standard-Schwellenwerte aus filter_functions (als Fallback, falls nicht in config.json gesetzt)
                    # Diese können in der config.json überschrieben werden
                    def _get_default_thresholds(filter_name: str):
                        """Holt Standard-Schwellenwerte aus filter_functions als Fallback."""
                        defaults_map = {
                            'lumina': {'threshold_min': 0.2, 'threshold_max': 0.8},
                            'VarLuma': {'threshold_min': 0.2, 'threshold_max': 0.8},
                            'blurr': {'threshold': 0.1},
                            'BlurVariance': {'threshold': 0.1},
                            'histogram': {'threshold': 0.3},
                            'contrast': {'threshold': 0.1},
                            'saturation': {'threshold': 0.1},
                        }
                        return defaults_map.get(filter_name, {})
                    
                    if enabled_filters and isinstance(enabled_filters[0], dict):
                        for f in enabled_filters:
                            fname = f.get('name', f.get('type', ''))
                            defaults = _get_default_thresholds(fname)
                            # PRIORITÄT: config.json-Werte > Defaults aus filter_functions
                            # Wenn in config.json gesetzt, wird das verwendet, sonst Default
                            filter_config[fname] = {
                                'threshold': f.get('threshold') if 'threshold' in f else defaults.get('threshold'),
                                'threshold_min': f.get('threshold_min') if 'threshold_min' in f else defaults.get('threshold_min'),
                                'threshold_max': f.get('threshold_max') if 'threshold_max' in f else defaults.get('threshold_max'),
                            }
                    filter_metrics_collection[filter_id] = FilterMetrics(
                        filter_id, filter_name, 'filter', session_id, filter_config=filter_config
                    )
                    filter_order.append(filter_id)
                # AI-Block: pro Tabellenzeile (ai_filters) einen separaten Metrics-Eintrag erstellen
                elif block_type == 'ai':
                    block_id = block.get('id', f"ai_{len(filter_metrics_collection)}")
                    block_name = block.get('name', f"AI {block_id}")
                    ai_filters = block.get('config', {}).get('ai_filters', []) or []
                    if not ai_filters:
                        # Fallback: alte Konfiguration (ein einzelnes Modell)
                        filter_id = block_id
                        block_config = block.get('config', {})
                        model_type = block_config.get('model_type', 'standard')
                        # Hole Defaults aus Registry für dieses Modell
                        model_defaults = _get_model_defaults(model_type)
                        # Starte mit Defaults und überschreibe mit config.json-Werten
                        ai_config = dict(model_defaults)  # Kopie der Defaults
                        # Überschreibe mit Block-Config-Werten (höchste Priorität)
                        for key in ['threshold', 'device', 'use_original_frame', 'model_type']:
                            if key in block_config:
                                ai_config[key] = block_config[key]
                        # Füge alle weiteren Parameter aus block_config hinzu (falls vorhanden)
                        for key, value in block_config.items():
                            if key not in ['device', 'use_original_frame', 'model_type']:
                                ai_config[key] = value
                        # Setze model_type explizit
                        ai_config['model_type'] = model_type
                        filter_metrics_collection[filter_id] = FilterMetrics(
                            filter_id, block_name, 'ai', session_id, filter_config=ai_config
                        )
                        filter_order.append(filter_id)
                    else:
                        block_config = block.get('config', {})
                        for idx, ai in enumerate(ai_filters):
                            model_name = ai.get('name') or f"model_{idx}"
                            filter_id = f"{block_id}__{idx}_{model_name}"
                            filter_name = f"{model_name}"
                            # Hole Defaults aus Registry für dieses Modell
                            model_defaults = _get_model_defaults(model_name)
                            # Starte mit Defaults und überschreibe mit config.json-Werten
                            ai_config = dict(model_defaults)  # Kopie der Defaults
                            # Überschreibe mit ai-Filter-spezifischen Werten aus config.json (höchste Priorität)
                            for key, value in ai.items():
                                if key == 'name':
                                    continue
                                if key == 'preprocess' and isinstance(value, dict):
                                    # Flach ablegen für CSV: pre_* Keys
                                    for pk, pv in value.items():
                                        ai_config[f'pre_{pk}'] = pv
                                else:
                                    ai_config[key] = value
                            # Block-Level-Konfiguration (device, use_original_frame) überschreiben
                            if 'device' in block_config:
                                ai_config['device'] = block_config.get('device', 'auto')
                            if 'use_original_frame' in block_config:
                                ai_config['use_original_frame'] = block_config.get('use_original_frame', False)
                            # Setze model_type explizit
                            ai_config['model_type'] = model_name
                            filter_metrics_collection[filter_id] = FilterMetrics(
                                filter_id, filter_name, 'ai', session_id, filter_config=ai_config
                            )
                            filter_order.append(filter_id)

            # Reihenfolge im Status persistieren
            pipeline_status["filter_order"] = filter_order
            
            # Aktualisiere Pipeline-Status
            pipeline_status["running"] = True
            pipeline_status["session_id"] = session_id
            pipeline_status["total_frames"] = max_frames
            pipeline_status["start_time"] = time.time()
            pipeline_status["processed_frames"] = 0
            
            logger.info('PIPELINE_RUN', 'Starte Verarbeitung', {'max_frames': max_frames})
            
            # STREAMING PIPELINE - Verhindert Speicher-Überlastung
            logger.info('PIPELINE_RUN', 'Starte STREAMING-Verarbeitung (speicher-optimiert)', {})
            
            # Prüfe Video-Pfad aus Import-Block Konfiguration
            video_path = None
            try:
                import os
                
                # Suche Import-Block in der Pipeline
                import_block = None
                for block in blocks:
                    if block.get('type') == 'import':
                        import_block = block
                        break
                
                if import_block:
                    block_config = import_block.get('config', {})
                    source_path = block_config.get('source_path', '')
                    source_type = block_config.get('source_type', 'file')
                    if source_type == 'file':
                        if not source_path:
                            raise HTTPException(status_code=400, detail="Import-Block ohne 'source_path' konfiguriert")
                        if not os.path.exists(source_path):
                            raise HTTPException(status_code=400, detail=f"Konfiguriertes Video nicht gefunden: {source_path}")
                        video_path = source_path
                        logger.info('PIPELINE_RUN', 'Verwende konfiguriertes Video', {'video_path': video_path})
                else:
                    raise HTTPException(status_code=400, detail="Kein Import-Block vorhanden – bitte Videoquelle konfigurieren")
                        
            except Exception as e:
                logger.error('PIPELINE_RUN', 'Fehler beim Laden des Videos', {'error': str(e)})
            
            # STREAMING-PIPELINE: Frame für Frame verarbeiten
            if video_path and os.path.exists(video_path):
                await process_video_streaming(video_path, blocks, max_frames, filter_metrics_collection, pipeline_status)
            else:
                # Fallback: Simuliere Frames (auch streaming)
                await process_simulation_streaming(max_frames, blocks, filter_metrics_collection, pipeline_status)
            
            # Pipeline beendet
            pipeline_status["running"] = False
            pipeline_status["current_block"] = None
            
            # Aktualisiere Filter-Metriken im Status
            pipeline_status["filter_metrics"] = {
                filter_id: metrics.get_statistics() 
                for filter_id, metrics in filter_metrics_collection.items()
            }
        
            # Zusammenfassung der Pipeline-Verarbeitung
            logger.info('PIPELINE_SUMMARY', 'Zusammenfassung', {'processed_frames': pipeline_status.get('processed_frames', 0), 'enabled_blocks': len([b for b in blocks if b.get('enabled', True)])})
            for filter_id, metrics in filter_metrics_collection.items():
                stats = metrics.get_statistics()
                logger.info('PIPELINE_SUMMARY', 'Filter Stats', {'filter_id': filter_id, 'frames_processed': stats.get('frames_processed', 0), 'frames_accepted': stats.get('frames_accepted', 0)})
        
        # Erstelle Session-ID vor der Pipeline-Verarbeitung
        session_id = f"session_{int(time.time())}"
        
        # Starte Pipeline asynchron mit session_id
        task = asyncio.create_task(process_pipeline(session_id))
        
        return {
            "ok": True,
            "message": "Pipeline erfolgreich gestartet",
            "session_id": session_id,
            "video_path": video_path,
            "warnings": [],
            "status": "running"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Starten der Pipeline: {str(e)}")
    finally:
        pipeline_starting = False


@router.post("/stop")
async def stop_pipeline():
    """Stoppt die Pipeline."""
    try:
        # TODO: In einer echten Anwendung würde man hier die laufende Pipeline stoppen
        # Für jetzt geben wir nur eine Erfolgsmeldung zurück
        
        return {
            "ok": True,
            "message": "Pipeline erfolgreich gestoppt",
            "status": "stopped"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Stoppen der Pipeline: {str(e)}")


@router.post("/pause")
async def pause_pipeline():
    """Pausiert die Pipeline (setzt paused=True)."""
    try:
        pipeline_status["paused"] = True
        return {"ok": True, "message": "Pipeline erfolgreich pausiert", "status": "paused"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Pausieren der Pipeline: {str(e)}")


@router.post("/resume")
async def resume_pipeline():
    """Setzt die Pipeline fort (setzt paused=False)."""
    try:
        pipeline_status["paused"] = False
        return {"ok": True, "message": "Pipeline erfolgreich fortgesetzt", "status": "running"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Fortsetzen der Pipeline: {str(e)}")


# AI-MODELL-INTEGRATION
def get_available_ai_models():
    """Gibt alle verfügbaren AI-Modelle zurück."""
    try:
        from backend.models.registry import registry
        models = registry.get_all_models()
        return {
            "available_models": list(models.keys()),
            "model_info": {name: {
                "description": info.description,
                "category": info.category,
                "parameters": {param_name: {
                    "type": param.type,
                    "default": param.default,
                    "min": param.min_value,
                    "max": param.max_value,
                    "description": param.description
                } for param_name, param in info.parameters.items()}
            } for name, info in models.items()}
        }
    except Exception as e:
        logger.error('AI_MODELS', 'Fehler beim Laden der Modelle', {'error': str(e)})
        return {"available_models": [], "model_info": {}, "error": str(e)}

# ECHTE VIDEO-ANALYSE FUNKTIONEN
def analyze_frame_brightness(frame_data):
    """Analysiert die Helligkeit eines Frames."""
    if frame_data is None:
        return 0.0
    
    # Konvertiere zu Graustufen
    gray = cv2.cvtColor(frame_data, cv2.COLOR_BGR2GRAY)
    # Berechne Durchschnitts-Helligkeit
    brightness = np.mean(gray) / 255.0
    return float(brightness)

def analyze_frame_contrast(frame_data):
    """Analysiert den Kontrast eines Frames."""
    if frame_data is None:
        return 0.0
    
    gray = cv2.cvtColor(frame_data, cv2.COLOR_BGR2GRAY)
    # Berechne Standardabweichung als Kontrast-Maß
    contrast = np.std(gray) / 255.0
    return float(contrast)

def analyze_frame_blur(frame_data):
    """Analysiert die Unschärfe eines Frames (Laplacian Variance)."""
    if frame_data is None:
        return 0.0
    
    gray = cv2.cvtColor(frame_data, cv2.COLOR_BGR2GRAY)
    # Laplacian Variance - höhere Werte = schärfer
    laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
    # Normalisiere auf 0-1 Skala
    blur_score = min(laplacian_var / 1000.0, 1.0)
    return float(blur_score)

def analyze_frame_saturation(frame_data):
    """Analysiert die Sättigung eines Frames."""
    if frame_data is None:
        return 0.0
    
    # Konvertiere zu HSV
    hsv = cv2.cvtColor(frame_data, cv2.COLOR_BGR2HSV)
    # Berechne Durchschnitts-Sättigung
    saturation = np.mean(hsv[:, :, 1]) / 255.0
    return float(saturation)

def analyze_frame_histogram(frame_data):
    """Analysiert die Histogramm-Verteilung eines Frames."""
    if frame_data is None:
        return 0.0
    
    gray = cv2.cvtColor(frame_data, cv2.COLOR_BGR2GRAY)
    # Berechne Histogramm
    hist = cv2.calcHist([gray], [0], None, [256], [0, 256])
    # Berechne Entropie als Maß für Informationsgehalt
    hist_norm = hist / hist.sum()
    entropy = -np.sum(hist_norm * np.log2(hist_norm + 1e-10))
    # Normalisiere auf 0-1 Skala
    entropy_score = entropy / 8.0  # Max. Entropie für 8-bit ist 8
    return float(entropy_score)

def triage_filter_analysis(frame_data, enabled_filters=None):
    """Führt echte Triage-Filter-Analyse durch - nur konfigurierte Filter sequentiell."""
    logger.debug('TRIAGE', 'Analyse gestartet', {'has_frame': frame_data is not None, 'enabled_filters': enabled_filters})
    
    if frame_data is None:
        logger.debug('TRIAGE', 'Kein Frame übergeben', {})
        return {}
    
    # Standard-Filter falls keine Konfiguration übergeben
    if not enabled_filters:
        enabled_filters = ['lumina', 'blurr', 'histogram', 'contrast', 'saturation']
    
    logger.debug('TRIAGE', 'Verarbeite Filter', {'filters': enabled_filters})
    results = {}
    
    # Definiere verfügbare Filter mit ihren Funktionen und Schwellenwerten
    filter_functions = {
        'lumina': {
            'analyze': analyze_frame_brightness,
            'threshold_min': 0.2,
            'threshold_max': 0.8,
            'check': lambda val, min_val, max_val: min_val <= val <= max_val
        },
        # 'VarLuma' entfernt (Alias von lumina)
        'blurr': {
            'analyze': analyze_frame_blur,
            'threshold': 0.1,
            'check': lambda val, thresh: val > thresh
        },
        # 'BlurVariance' entfernt (Alias von blurr)
        'histogram': {
            'analyze': analyze_frame_histogram,
            'threshold': 0.3,
            'check': lambda val, thresh: val > thresh
        },
        'contrast': {
            'analyze': analyze_frame_contrast,
            'threshold': 0.1,
            'check': lambda val, thresh: val > thresh
        },
        'saturation': {
            'analyze': analyze_frame_saturation,
            'threshold': 0.1,
            'check': lambda val, thresh: val > thresh
        }
    }
    
    # Normalisiere/aliase Filter-Namen (UI-Varianten → interne Namen)
    def _normalize_filter_name(name: str) -> str | None:
        key = str(name or '').strip().lower().replace(' ', '').replace('-', '')
        aliases = {
            'lumina': 'lumina',
            'luma': 'lumina',
            'meanluma': 'lumina',
            'varluma': 'lumina',
            'blurr': 'blurr',
            'blur': 'blurr',
            'blurvariance': 'blurr',
            'histogram': 'histogram',
            'histogrampeaks': 'histogram',
            'contrast': 'contrast',
            'saturation': 'saturation',
        }
        return aliases.get(key)
    
    normalized_filters = []
    for f in enabled_filters:
        nf = _normalize_filter_name(f)
        if nf:
            normalized_filters.append(nf)
        else:
            logger.warn('TRIAGE', 'Filter nicht gefunden', {'filter': f})
    # Falls nach Normalisierung nichts übrig bleibt, verwende Standard-Set
    if not normalized_filters:
        normalized_filters = ['lumina', 'blurr', 'histogram', 'contrast', 'saturation']
    enabled_filters = normalized_filters
    
    # Führe nur konfigurierte Filter sequentiell aus (Zeiten pro Sub-Filter messen)
    import time as _time
    for filter_name in enabled_filters:
        logger.debug('TRIAGE', 'Filter Verarbeitung', {'filter': filter_name})
        if filter_name not in filter_functions:
            logger.warn('TRIAGE', 'Filter nicht gefunden', {'filter': filter_name})
            continue
            
        filter_config = filter_functions[filter_name]
        logger.debug('TRIAGE', 'Filter-Konfiguration', {'filter': filter_name})
        
        try:
            # Analysiere Frame mit diesem Filter
            t0 = _time.perf_counter()
            value = filter_config['analyze'](frame_data)
            dt = (_time.perf_counter() - t0) * 1000.0
            logger.debug('TRIAGE', 'Analysewert', {'filter': filter_name, 'value': float(value)})
            
            # Prüfe Schwellenwert
            if 'threshold_min' in filter_config:
                # Bereichs-Check (z.B. für lumina)
                accepted = filter_config['check'](value, filter_config['threshold_min'], filter_config['threshold_max'])
                logger.debug('TRIAGE', 'Bereichs-Check', {'filter': filter_name, 'value': float(value), 'min': filter_config['threshold_min'], 'max': filter_config['threshold_max'], 'accepted': accepted})
            else:
                # Einzelwert-Check
                accepted = filter_config['check'](value, filter_config['threshold'])
                logger.debug('TRIAGE', 'Schwellen-Check', {'filter': filter_name, 'value': float(value), 'threshold': filter_config['threshold'], 'accepted': accepted})
            
            results[filter_name] = {'value': value, 'accepted': accepted, 'processing_time': dt}
            logger.debug('TRIAGE', 'Ergebnis', {'filter': filter_name, 'result': results[filter_name]})
            
            # Wenn Filter fehlschlägt, breche ab (sequentielle Verarbeitung)
            if not accepted:
                logger.info('TRIAGE', 'Frame abgelehnt', {'filter': filter_name, 'value': float(value)})
                break
                
        except Exception as e:
            logger.error('TRIAGE', 'Fehler im Filter', {'filter': filter_name, 'error': str(e)})
            results[filter_name] = {'value': 0.0, 'accepted': False}
            break
    
    logger.debug('TRIAGE', 'Finale Ergebnisse', {'results': results})
    return results

def ai_filter_analysis(frame_data, model_type="aesthetic", model_config=None):
    """
    Führt echte AI-Filter-Analyse mit PyTorch-Modellen durch.
    
    Args:
        frame_data: OpenCV Frame (numpy array)
        model_type: "aesthetic" oder "shot_boundary"
        model_config: Modell-Konfiguration (threshold, etc.)
    
    Returns:
        Dict mit AI-Analyse-Ergebnissen
    """
    if frame_data is None:
        return {"accepted": False, "score": 0.0, "error": "No frame data"}
    
    try:
        # Import Registry und Modelle
        from backend.models.registry import registry
        import torch
        import cv2
        import numpy as np
        
        # Standard-Konfiguration
        if model_config is None:
            model_config = {
                "threshold": 0.5 if model_type == "aesthetic" else 0.7,
                "device": "auto"
            }
        
        # Lade Modell aus Registry
        model = registry.load_model(model_type, **model_config)
        if model is None:
            logger.error('AI_FILTER', 'Modell nicht gefunden', {'model_type': model_type})
            return {"accepted": False, "score": 0.0, "error": f"Model {model_type} not found"}
        
        # Preprocessing-Konfiguration extrahieren (unterstützt flache pre_* Keys)
        preprocess_cfg = {}
        for k, v in (model_config or {}).items():
            if isinstance(k, str) and k.startswith('pre_'):
                preprocess_cfg[k[4:]] = v

        # Hilfsfunktion: Preprocessing anwenden
        def _apply_preprocessing_bgr(img_bgr, model_name: str, pp: dict):
            img = img_bgr
            try:
                # Downscaling: target_size (quadratisch) oder target_height/target_width
                target_size = pp.get('resize_to') or pp.get('target_size')
                target_h = pp.get('target_height')
                target_w = pp.get('target_width')
                if target_size:
                    img = cv2.resize(img, (int(target_size), int(target_size)), interpolation=cv2.INTER_LANCZOS4)
                elif target_h or target_w:
                    h, w = img.shape[:2]
                    if target_h and not target_w:
                        scale = float(target_h) / float(h)
                        target_w = int(round(w * scale))
                    if target_w and not target_h:
                        scale = float(target_w) / float(w)
                        target_h = int(round(h * scale))
                    img = cv2.resize(img, (int(target_w), int(target_h)), interpolation=cv2.INTER_LANCZOS4)

                # Deblur
                deblur = pp.get('deblur')
                if isinstance(deblur, str):
                    if deblur == 'gaussian':
                        k = int(pp.get('gaussian_ksize', 3))
                        k = k + 1 if k % 2 == 0 else k
                        img = cv2.GaussianBlur(img, (k, k), 0)
                    elif deblur == 'median':
                        k = int(pp.get('median_ksize', 3))
                        k = k + 1 if k % 2 == 0 else k
                        img = cv2.medianBlur(img, k)

                # Pre-Filter (z.B. für tvl1_motion)
                pre_filter = pp.get('pre_filter')
                if isinstance(pre_filter, str):
                    if pre_filter == 'gaussian':
                        k = int(pp.get('gaussian_ksize', 3))
                        k = k + 1 if k % 2 == 0 else k
                        img = cv2.GaussianBlur(img, (k, k), 0)
                    elif pre_filter == 'median':
                        k = int(pp.get('median_ksize', 3))
                        k = k + 1 if k % 2 == 0 else k
                        img = cv2.medianBlur(img, k)

                # Farbraum
                colorspace = (pp.get('colorspace') or '').lower()
                if colorspace == 'rgb':
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                elif colorspace == 'hsv':
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
                elif colorspace == 'gray' or colorspace == 'grayscale':
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                    # Für 3-Kanal-Modelle zurück zu RGB-3ch
                    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                else:
                    # Default: in RGB konvertieren (OpenCV ist BGR)
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            except Exception:
                # Fallback: nur BGR->RGB
                img = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
            return img

        # Wende Preprocessing an (arbeitet auf BGR, liefert RGB/3ch zurück)
        frame_rgb = _apply_preprocessing_bgr(frame_data, model_type, preprocess_cfg)

        # Resize Fallback, falls keine Größe gesetzt wurde
        # YOLO-Modelle nicht default-resizen, da sie interne Resizing-Logik haben (via imgsz)
        skip_default_resize = model_type.startswith('yolo') or preprocess_cfg.get('no_default_resize')
        
        if not skip_default_resize and frame_rgb.shape[:2] != (224, 224) and not (preprocess_cfg.get('resize_to') or preprocess_cfg.get('target_height') or preprocess_cfg.get('target_width') or preprocess_cfg.get('target_size')):
            frame_rgb = cv2.resize(frame_rgb, (224, 224), interpolation=cv2.INTER_LANCZOS4)

        # NumPy -> PyTorch Tensor (+ optionale Normalisierung)
        frame_tensor = torch.from_numpy(frame_rgb).permute(2, 0, 1).float()  # HWC -> CHW
        # Normalisierung
        norm = (preprocess_cfg.get('normalize') or '').lower()
        if norm in ('clip', 'openclip'):
            frame_tensor = frame_tensor / 255.0
            mean = torch.tensor([0.481, 0.457, 0.408]).view(3, 1, 1)
            std = torch.tensor([0.268, 0.261, 0.275]).view(3, 1, 1)
            frame_tensor = (frame_tensor - mean) / std
        elif norm in ('zero_one', 'zero- one', '0_1', '0-1', 'unit'):
            frame_tensor = frame_tensor / 255.0
        frame_tensor = frame_tensor.unsqueeze(0)  # Batch-Dimension hinzufügen
        
        # AI-Inferenz durchführen
        result = model.infer(frame_tensor)
        
        # Ergebnisse extrahieren
        score = float(result["scores"][0])  # Erster (und einziger) Score
        prediction = bool(result["predictions"][0])  # Erste (und einzige) Vorhersage
        inference_time = result.get("time_ms", 0.0)

        detections_all = result.get("detections") or []
        class_summaries_all = result.get("class_summaries") or []
        meta_list = result.get("meta") or [] # Neue Metadaten
        
        frame_detections: List[Dict[str, Any]] = []
        frame_class_summary: Dict[str, Any] = {}
        frame_meta: Dict[str, Any] = {}
        
        if isinstance(detections_all, list):
            if detections_all and isinstance(detections_all[0], list):
                frame_detections = detections_all[0]
            elif detections_all and isinstance(detections_all[0], dict):
                # bereits flach
                frame_detections = detections_all  # type: ignore[assignment]
        
        if isinstance(class_summaries_all, list):
            if class_summaries_all and isinstance(class_summaries_all[0], dict):
                frame_class_summary = class_summaries_all[0]
        elif isinstance(class_summaries_all, dict):
            frame_class_summary = class_summaries_all
            
        if isinstance(meta_list, list):
            if meta_list and isinstance(meta_list[0], dict):
                frame_meta = meta_list[0]
        elif isinstance(meta_list, dict):
            frame_meta = meta_list
        
        logger.debug('AI_FILTER', 'Inferenz abgeschlossen', {
            'model_type': model_type,
            'score': score,
            'prediction': prediction,
            'time_ms': inference_time
        })
        
        return {
            "accepted": prediction,
            "score": score,
            "model_type": model_type,
            "inference_time_ms": inference_time,
            "features": result.get("features", None),
            "detections": frame_detections,
            "class_summary": frame_class_summary,
            "meta": frame_meta # Durchreichen
        }
        
    except Exception as e:
        import traceback
        # Erzwinge Ausgabe im Terminal
        print("!!! AI FILTER CRASH !!!")
        print(traceback.format_exc())
        print("!!!!!!!!!!!!!!!!!!!!!!!")
        
        logger.error('AI_FILTER', 'Fehler bei AI-Analyse', {
            'model_type': model_type,
            'error': str(e),
            'traceback': traceback.format_exc()
        })
        return {"accepted": False, "score": 0.0, "error": str(e)}

# STREAMING-PIPELINE FUNKTIONEN
async def process_video_streaming(video_path, blocks, max_frames, filter_metrics_collection, pipeline_status):
    """Verarbeitet Video Frame für Frame (Streaming) - verhindert Speicher-Überlastung."""
    logger.info('PIPELINE_RUN', 'Starte Video-Streaming', {'video_path': video_path})
    
    try:
        import cv2
        
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise Exception(f"Konnte Video nicht öffnen: {video_path}")
        
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        
        logger.info('PIPELINE_RUN', 'Video-Info', {'total_frames': total_frames, 'fps': float(fps)})
        logger.info('PIPELINE_RUN', 'Analysis-Limit', {'max_frames': (int(max_frames) if isinstance(max_frames, (int, float)) else max_frames), 'unlimited': (isinstance(max_frames, (int, float)) and max_frames <= 0)})
        
        # Initialisiere Stateful Blocks (z.B. Audio)
        block_instances = {}
        for block in blocks:
            if block.get('type') == 'audio_peak':
                try:
                    # Config erstellen
                    b_conf = block.get('config', {})
                    if not b_conf.get('audio_path'):
                        b_conf['audio_path'] = video_path
                    
                    config = AudioPeakBlockConfig.from_dict({
                        "id": block.get('id'),
                        "name": block.get('name'),
                        "enabled": block.get('enabled', True),
                        **b_conf
                    })
                    
                    instance = AudioPeakBlock(config)
                    instance.initialize()
                    block_instances[block.get('id')] = instance
                    logger.info('PIPELINE_RUN', f"Audio-Block {block.get('id')} initialisiert")
                except Exception as e:
                    logger.error('PIPELINE_RUN', f"Fehler bei Audio-Block Init: {e}")

        frame_num = 0
        processed_frames = 0
        
        # Streaming-Verarbeitung: Frame für Frame durch alle Blöcke
        while True:
            if not pipeline_status["running"]:
                break
            # Pausenunterstützung vor dem Lesen des nächsten Frames
            while pipeline_status.get("paused"):
                await asyncio.sleep(0.05)
                
            ret, frame_data = cap.read()
            if not ret:
                break
                
            frame_num += 1
            timestamp_ms = (frame_num / fps) * 1000.0 if fps > 0 else 0.0
            
            # Echte Verarbeitungszeit messen
            start_time = time.time()
            
            # Echte Frame-Analyse
            frame_value = analyze_frame_brightness(frame_data)
            
            processing_time = time.time() - start_time
            
            # Erstelle Frame-Daten
            current_frame = {
                'frame_num': frame_num,
                'frame_value': frame_value,
                'processing_time': processing_time,
                'real_frame_data': frame_data,  # Echte Bilddaten
                'timestamp': timestamp_ms,
                'src_path': video_path,
                'meta': {'frame_id': frame_num, 'ts_ms': timestamp_ms}
            }
            
            # Verarbeite Frame durch alle Blöcke
            frame_accepted = await process_frame_through_blocks(current_frame, blocks, filter_metrics_collection, pipeline_status, block_instances)
            
            processed_frames += 1
            pipeline_status["processed_frames"] = processed_frames
            
            # Analysis-Limit prüfen (<=0 bedeutet: unbegrenzt)
            if isinstance(max_frames, (int, float)) and max_frames > 0 and processed_frames >= max_frames:
                logger.info('PIPELINE_RUN', 'Analysis-Limit erreicht', {'processed_frames': processed_frames})
                break
            
            # Kleine Pause für Realismus
            await asyncio.sleep(0.01)
        
        cap.release()
        logger.info('PIPELINE_RUN', 'Video-Streaming abgeschlossen', {'processed_frames': processed_frames})
        
    except Exception as e:
        logger.error('PIPELINE_RUN', 'Fehler bei Video-Streaming', {'error': str(e)})
        import traceback
        traceback.print_exc()


async def process_simulation_streaming(max_frames, blocks, filter_metrics_collection, pipeline_status):
    """Simuliert Frame-Verarbeitung im Streaming-Modus."""
    logger.info('PIPELINE_RUN', 'Starte Simulation-Streaming', {})
    
    processed_frames = 0
    
    for frame_num in range(1, max_frames + 1):
        if not pipeline_status["running"]:
            break
            
        # Echte Verarbeitungszeit messen
        start_time = time.time()
        
        # Simuliere Frame-Wert (für Simulation ohne echte Bilddaten)
        frame_value = 0.5  # Neutraler Wert für Simulation
        
        processing_time = time.time() - start_time
        
        # Erstelle Frame-Daten
        current_frame = {
            'frame_num': frame_num,
            'frame_value': frame_value,
            'processing_time': processing_time
        }
        
        # Verarbeite Frame durch alle Blöcke
        frame_accepted = await process_frame_through_blocks(current_frame, blocks, filter_metrics_collection, pipeline_status, {})
        
        processed_frames += 1
        pipeline_status["processed_frames"] = processed_frames
        
        # Kleine Pause für Realismus
        await asyncio.sleep(0.01)
    
    logger.info('PIPELINE_RUN', 'Simulation-Streaming abgeschlossen', {'processed_frames': processed_frames})


async def process_frame_through_blocks(frame_data, blocks, filter_metrics_collection, pipeline_status, block_instances=None):
    """Verarbeitet einen einzelnen Frame durch alle Blöcke - nur gute Frames werden weitergeleitet."""
    import time
    from backend.core.interfaces import Frame
    current_frame = frame_data
    frame_accepted = True
    block_instances = block_instances or {}
    
    # Verarbeite durch alle aktiven Blöcke in Reihenfolge
    for block in blocks:
        # Pausenunterstützung: warte, bis fortgesetzt wird
        while pipeline_status.get("paused"):
            await asyncio.sleep(0.05)
        if not block.get('enabled', True):
            continue
            
        block_type = block.get('type')
        block_id = block.get('id', f"block_{int(time.time() * 1000)}_{len(filter_metrics_collection)}")
        block_name = block.get('name', f"Block {block_id}")
        
        pipeline_status["current_block"] = block_type
        
        if block_type == 'analysis_limit':
            # Analysis-Limit: Frame wird weitergeleitet
            pass
            
        elif block_type == 'audio_peak':
            # Audio-Peak Detection
            instance = block_instances.get(block_id)
            if instance:
                # Frame-Objekt erstellen
                ts_ms = current_frame.get('timestamp', 0.0)
                meta = current_frame.get('meta', {}).copy()
                meta['src_path'] = current_frame.get('src_path')
                
                # Wenn kein Bilddaten (Sim), leeres Array oder Dummy
                fdata = current_frame.get('real_frame_data')
                if fdata is None:
                    fdata = np.zeros((10, 10, 3), dtype=np.uint8)
                    
                frame_obj = Frame(fdata, ts_ms=ts_ms, meta=meta)
                
                # Verarbeiten
                frame_obj = instance.process(frame_obj)
                
                # Metadaten zurückschreiben
                if 'meta' not in current_frame:
                    current_frame['meta'] = {}
                current_frame['meta'].update(frame_obj.meta)
                
                # Metrics erfassen
                if block_id not in filter_metrics_collection:
                    filter_metrics_collection[block_id] = FilterMetrics(block_id, block_name, block_type, pipeline_status.get("session_id"))
                
                metrics = filter_metrics_collection[block_id]
                metrics.add_frame_result(
                    accepted=True,
                    processing_time=0, # Schnell
                    frame_number=current_frame.get('frame_num'),
                    sub_filter_results={
                        'audio_rms': frame_obj.meta.get('audio_rms'),
                        'peak': frame_obj.meta.get('audio_peak')
                    },
                    real_frame_data=current_frame.get('real_frame_data') if block.get('config', {}).get('save_analyzed_frames') else None
                )

        elif block_type == 'downscale':
            # Downscale: Frame wird downscaled und weitergeleitet
            frame_data = current_frame.get('real_frame_data')
            if frame_data is not None:
                # Speichere Original-Frame-Daten
                current_frame['original_frame_data'] = frame_data.copy()
                
                # Downscale-Konfiguration aus Block
                target_width = block.get('config', {}).get('target_width', 320)
                target_height = block.get('config', {}).get('target_height', 240)
                
                # Downscale Frame mit Zeitmessung
                import cv2
                import time
                start_time = time.perf_counter()
                downscaled_frame = cv2.resize(frame_data, (target_width, target_height), interpolation=cv2.INTER_AREA)
                downscale_time = time.perf_counter() - start_time
                
                # Aktualisiere Frame-Daten
                current_frame['real_frame_data'] = downscaled_frame
                current_frame['downscaled'] = True
                current_frame['original_size'] = (frame_data.shape[1], frame_data.shape[0])  # (width, height)
                current_frame['downscaled_size'] = (target_width, target_height)
                current_frame['downscale_time'] = downscale_time
                
                logger.debug('PIPELINE_RUN', 'Downscale durchgeführt', {
                    'frame_num': current_frame['frame_num'],
                    'from': current_frame['original_size'],
                    'to': current_frame['downscaled_size'],
                    'time_ms': downscale_time*1000,
                })
            
        elif block_type == 'filter':
            # Triage-Filter: Echte Frame-Analyse mit konfigurierten Filtern
            frame_data = current_frame.get('real_frame_data')
            
            # Hole konfigurierte Filter aus Block-Konfiguration
            block_config = block.get('config', {})
            enabled_filters = block_config.get('filters', [])
            
            # Konvertiere Filter-Objekte zu Namen falls nötig
            if enabled_filters and isinstance(enabled_filters[0], dict):
                enabled_filters = [f.get('name', f.get('type', '')) for f in enabled_filters if f.get('enabled', True)]
            
            # Debug: Zeige konfigurierte Filter
            logger.debug('PIPELINE_RUN', 'Triage konfigurierte Filter', {'filters': enabled_filters})
            import time as _time
            _t0 = _time.perf_counter()
            sub_filter_results = triage_filter_analysis(frame_data, enabled_filters)
            triage_time_ms = (_time.perf_counter() - _t0) * 1000.0
            logger.debug('PIPELINE_RUN', 'Triage Sub-Filter-Ergebnisse', {'results': sub_filter_results})
            
            # Frame wird akzeptiert wenn ALLE konfigurierten Sub-Filter passieren
            accepted = len(sub_filter_results) > 0 and all(result['accepted'] for result in sub_filter_results.values())
            
            # Füge Metriken hinzu
            # WICHTIG: Für TRIAGE keinen generischen Framewert speichern -> frame_value=None
            filter_metrics_collection[block_id].add_frame_result(
                accepted,
                (triage_time_ms or 0.0) / 1000.0,
                None,  # kein frame_value für Triage (saubere Datenhaltung)
                current_frame['frame_num'],
                sub_filter_results,
                current_frame.get('real_frame_data'),
                current_frame.get('original_frame_data'),
                current_frame.get('downscale_time')
            )
            
            # Nur akzeptierte Frames weiterleiten
            if not accepted:
                frame_accepted = False
                break
                
        elif block_type == 'ai':
            # AI-Filter: Echte PyTorch-Modell-Analyse
            block_config = block.get('config', {})
            use_original_frame = block_config.get('use_original_frame', True)
            ai_filters = block_config.get('ai_filters', []) or []
            # Fallback: alte Konfiguration als Eintragsliste abbilden
            if not ai_filters:
                ai_filters = [{
                    'name': block_config.get('model_type', 'aesthetic'),
                    'threshold': block_config.get('threshold', 0.5),
                    'batch_size': block_config.get('batch_size', 8)
                }]

            # Validierung: shot_boundary sollte erster AI-Filter sein – aber nur, wenn er überhaupt konfiguriert wurde
            try:
                shot_boundary_present = any((ai or {}).get('name') == 'shot_boundary' for ai in ai_filters)
                if shot_boundary_present:
                    first_name = (ai_filters[0] or {}).get('name') if ai_filters else None
                    if first_name != 'shot_boundary':
                        logger.warning(
                            'PIPELINE_CONFIG',
                            'Empfehlung: shot_boundary als ersten AI-Filter setzen',
                            {'first_ai_filter': first_name},
                        )
            except Exception:
                pass

            # Wähle Frame für AI: Original bevorzugen, sonst downscaled
            original_frame = current_frame.get('original_frame_data')
            downscaled_frame = current_frame.get('real_frame_data')
            frame_for_ai = original_frame if (use_original_frame and original_frame is not None) else downscaled_frame

            # Verknüpfungs-ID-Basis für AI-Sub-Metriken
            block_id_base = block.get('id', f"ai_{int(time.time()*1000)}")

            # Aggregiertes Akzeptanzkriterium: Alle AI-Filter müssen passieren (AND)
            all_ai_passed = True

            for idx, ai in enumerate(ai_filters):
                model_type = ai.get('name', 'aesthetic')
                # Modell-Konfig aus Metrics (inkl. Defaults + config.json + flache pre_* Keys)
                ai_filter_id = f"{block_id_base}__{idx}_{model_type}"
                metrics_obj = filter_metrics_collection.get(ai_filter_id)
                if metrics_obj:
                    model_config = dict(getattr(metrics_obj, 'filter_config', {}) or {})
                else:
                    model_config = {
                        'threshold': ai.get('threshold', 0.5 if model_type == 'aesthetic' else 0.7),
                        'device': block_config.get('device', 'auto')
                    }

                # vid_stride: optional Frames überspringen (nur AI-Inferenz, blockiert Pipeline nicht)
                try:
                    vid_stride = None
                    # sowohl verschachtelt (preprocess.vid_stride) als auch flach (pre_vid_stride) unterstützen
                    if isinstance(ai.get('preprocess'), dict):
                        vid_stride = ai['preprocess'].get('vid_stride')
                    if vid_stride is None:
                        vid_stride = model_config.get('pre_vid_stride')
                    if vid_stride and int(vid_stride) > 1:
                        if (current_frame.get('frame_num') or 0) % int(vid_stride) != 0:
                            # Überspringe Inferenz, zähle als bestanden
                            ai_result = {'accepted': True, 'score': 0.0, 'inference_time_ms': 0.0}
                            accepted = True
                            ai_score = 0.0
                            ai_time_ms = 0.0
                            # Sicherstellen, dass Metrics-Objekt existiert
                            if not metrics_obj:
                                model_defaults = _get_model_defaults(model_type)
                                fallback_ai_config = dict(model_defaults)
                                fallback_ai_config.update({k: v for k, v in model_config.items()})
                                filter_metrics_collection[ai_filter_id] = FilterMetrics(
                                    ai_filter_id, model_type, 'ai', pipeline_status.get('session_id'), filter_config=fallback_ai_config
                                )
                            filter_metrics_collection[ai_filter_id].add_frame_result(
                                True,
                                0.0,
                                0.0,
                                current_frame['frame_num'],
                                ai_result,
                                current_frame.get('real_frame_data'),
                                current_frame.get('original_frame_data')
                            )
                            continue
                except Exception:
                    pass

                # Führe AI-Analyse je Modell durch
                ai_result = ai_filter_analysis(frame_for_ai, model_type, model_config)
                accepted = ai_result.get('accepted', False)
                ai_score = ai_result.get('score', 0.0)
                ai_time_ms = ai_result.get('inference_time_ms', 0.0)

                # Ziel-Metrics auswählen: pro AI-Zeile eigener Eintrag
                ai_filter_id = f"{block_id_base}__{idx}_{model_type}"
                if ai_filter_id not in filter_metrics_collection:
                    # Falls Session neu gestartet wurde oder Fallbackweg – sicherstellen
                    # Hole Defaults aus Registry
                    model_defaults = _get_model_defaults(model_type)
                    # Starte mit Defaults
                    fallback_ai_config = dict(model_defaults)
                    # Überschreibe mit model_config (aus ai.get() oder Block-Config)
                    if 'threshold' in model_config:
                        fallback_ai_config['threshold'] = model_config.get('threshold')
                    if 'device' in model_config:
                        fallback_ai_config['device'] = model_config.get('device', 'auto')
                    # Block-Level-Konfiguration
                    fallback_ai_config['use_original_frame'] = block_config.get('use_original_frame', False)
                    fallback_ai_config['model_type'] = model_type
                    # Füge weitere Parameter aus ai.get() hinzu (falls direkt im ai-Filter-Eintrag)
                    for key, value in ai.items():
                        if key not in ['name', 'threshold']:  # name ist kein Parameter, threshold bereits gesetzt
                            fallback_ai_config[key] = value
                    filter_metrics_collection[ai_filter_id] = FilterMetrics(
                        ai_filter_id, model_type, 'ai', pipeline_status.get('session_id'), filter_config=fallback_ai_config
                    )

                filter_metrics_collection[ai_filter_id].add_frame_result(
                    accepted,
                    (ai_time_ms or 0.0) / 1000.0,
                    ai_score,
                    current_frame['frame_num'],
                    ai_result,
                    current_frame.get('real_frame_data'),
                    current_frame.get('original_frame_data')
                )

                if not accepted:
                    all_ai_passed = False
                    # Sofort abbrechen – nachfolgende AI-Filter nicht mehr ausführen
                    break

            # Weiterleitungsregel: brich ab, wenn einer der AI-Filter nicht bestanden wurde
            if not all_ai_passed:
                frame_accepted = False
                break
                
        elif block_type == 'export':
            # Export: Frame wird exportiert
            pass
    
    # Wenn nach allen Blöcken akzeptiert, merke final akzeptierten Frame
    try:
        if frame_accepted:
            session_id = pipeline_status.get("session_id")
            if session_id is not None:
                final_list = pipeline_status.setdefault("final_accepted", {}).setdefault(session_id, [])
                # Ermittele ein Bild für den finalen Frame
                image_path = None
                # Suche letztes vorhandenes image_path in Metrics der Session
                for metrics in filter_metrics_collection.values():
                    if getattr(metrics, 'session_id', None) == session_id and metrics.frame_data:
                        # Finde passenden frame_number
                        for fr in reversed(metrics.frame_data):
                            if fr.get('frame_number') == current_frame.get('frame_num'):
                                image_path = fr.get('image_path')
                                break
                        if image_path:
                            break
                final_list.append({
                    'frame_number': current_frame.get('frame_num'),
                    'image_path': image_path
                })
                # Zusätzlich: Final akzeptierte Frames als eigene Kategorie speichern
                try:
                    import os as _os
                    import cv2 as _cv2
                    final_dir = f"exports/session_{session_id}/final"
                    _os.makedirs(final_dir, exist_ok=True)
                    img = current_frame.get('original_frame_data') or current_frame.get('real_frame_data')
                    if img is not None:
                        _cv2.imwrite(f"{final_dir}/frame_{int(current_frame.get('frame_num') or 0):06d}.jpg", img)
                except Exception:
                    pass
    except Exception:
        pass
    return frame_accepted


# Globale Pipeline-Status-Variable
pipeline_status = {
    "running": False,
    "paused": False,
    "session_id": None,
    "processed_frames": 0,
    "total_frames": 0,
    "start_time": None,
    "current_block": None,
    "filter_metrics": {}  # Detaillierte Metriken pro Filter
}

# Globale Metriken-Sammlung
import psutil
import statistics
from collections import defaultdict
from backend.core.logging_conf import logger
import csv
from fastapi.responses import Response
from pydantic import BaseModel

class FilterMetrics:
    def __init__(self, filter_id, filter_name, filter_type, session_id, filter_config=None):
        self.filter_id = filter_id
        self.filter_name = filter_name
        self.filter_type = filter_type
        self.session_id = session_id
        self.filter_config = filter_config or {}  # Speichert Filter-Konfigurationen (Schwellenwerte, Einstellungen)
        self.frames_processed = 0
        self.frames_accepted = 0
        self.frames_rejected = 0
        self.processing_times = []
        self.frame_values = []  # Für Min/Max-Werte (z.B. Helligkeit, Kontrast)
        self.cpu_usage = []
        self.ram_usage = []
        self.gpu_usage = []
        
        # Erweiterte Frame-Daten
        self.frame_data = []  # Liste aller Frame-Details: {frame_number, value, accepted, image_path, timestamp}
        self.top_frames = []  # Top 5 Frame-IDs
        self.bottom_frames = []  # Bottom 5 Frame-IDs
        self.median_frames = []  # Median 5 Frame-IDs
        self.mean_frames = []  # Mean 5 Frame-IDs
        
        # Frame-Speicherung vorbereiten
        self.frames_dir = f"exports/session_{session_id}/frames/{filter_id}"
        os.makedirs(self.frames_dir, exist_ok=True)
        self._scene_state: Dict[str, Any] = {
            'ball_center': None,
            'ball_still_frames': 0
        }
        
    def add_frame_result(self, accepted, processing_time, frame_value=None, frame_number=None, sub_filter_results=None, real_frame_data=None, original_frame_data=None, downscale_time=None):
        self.frames_processed += 1
        if accepted:
            self.frames_accepted += 1
        else:
            self.frames_rejected += 1
        
        self.processing_times.append(processing_time)
        if frame_value is not None:
            self.frame_values.append(frame_value)
        
        # System-Metriken sammeln
        self.cpu_usage.append(psutil.cpu_percent())
        self.ram_usage.append(psutil.virtual_memory().percent)
        # GPU-Metriken (vereinfacht - in Produktion würde man nvidia-ml-py verwenden)
        self.gpu_usage.append(0)  # Placeholder
        
        # Frame-Daten speichern: auch ohne frame_value, sofern Realframe vorhanden
        should_save = (frame_number is not None) and (real_frame_data is not None or frame_value is not None)
        if should_save:
            import time
            import cv2
            import numpy as np
            
            # Verwende echte Frame-Daten falls verfügbar, sonst Demo-Bild
            if real_frame_data is not None:
                # Kopie für Visualisierung erstellen, um Originaldaten nicht zu verändern
                vis_frame = real_frame_data.copy()
                
                # Boxen einzeichnen, falls AI-Filter und Detections vorhanden
                if self.filter_type == 'ai' and isinstance(sub_filter_results, dict):
                    detections = sub_filter_results.get('detections')
                    # Handle batch dimension (list of lists)
                    current_detections = None
                    if detections and isinstance(detections, list) and len(detections) > 0:
                        if isinstance(detections[0], list):
                            current_detections = detections[0]
                        else:
                            current_detections = detections
                    
                    if current_detections:
                        for det in current_detections:
                            if not isinstance(det, dict): continue
                            box = det.get("box")
                            if box and len(box) == 4:
                                try:
                                    x1, y1, x2, y2 = map(int, box)
                                    label = det.get("label", "obj")
                                    conf = det.get("confidence", 0.0)
                                    
                                    # Farben
                                    color = (0, 255, 0) # Grün default
                                    if label in ["sports ball", "ball"]: color = (0, 0, 255) # Rot
                                    elif label == "person": color = (255, 0, 0) # Blau
                                    elif label == "Arbitre": color = (255, 255, 0) # Cyan
                                    elif label == "Gardien": color = (0, 255, 255) # Gelb
                                    
                                    # Zeichne Box
                                    cv2.rectangle(vis_frame, (x1, y1), (x2, y2), color, 2)
                                    
                                    # Label
                                    text = f"{label} {conf:.2f}"
                                    (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                                    # Hintergrund füllen
                                    cv2.rectangle(vis_frame, (x1, y1 - 20), (x1 + w, y1), color, -1)
                                    # Text
                                    cv2.putText(vis_frame, text, (x1, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                                except Exception as e:
                                    pass

                # Speichere echtes Frame-Bild (downscaled für Preview)
                image_path = f"{self.frames_dir}/frame_{frame_number:06d}.jpg"
                cv2.imwrite(image_path, vis_frame)
                
                # Speichere auch Original-Frame falls verfügbar
                if original_frame_data is not None:
                    original_path = f"{self.frames_dir}/frame_{frame_number:06d}_original.jpg"
                    cv2.imwrite(original_path, original_frame_data)
            else:
                # Frame-Bild generieren (für Demo: farbiger Platzhalter)
                frame_image = self._generate_frame_image(frame_number, frame_value, accepted)
                image_path = f"{self.frames_dir}/frame_{frame_number:06d}.jpg"
                cv2.imwrite(image_path, frame_image)
            
            # Frame-Daten hinzufügen
            frame_data = {
                'frame_number': frame_number,
                'value': frame_value,
                'accepted': accepted,
                'image_path': image_path,
                'timestamp': time.time(),
                'processing_time': processing_time,
                'sub_filter_results': sub_filter_results or {},  # Sub-Filter Ergebnisse
                'downscale_time': downscale_time  # Downscale-Zeit
            }
            if self.filter_type == 'ai' and isinstance(sub_filter_results, dict):
                detections = sub_filter_results.get('detections') or []
                class_summary = sub_filter_results.get('class_summary') or {}
                frame_data['detections'] = detections
                frame_data['class_summary'] = class_summary
                highlights, scene_metrics = self._evaluate_scene_rules(frame_number, detections)
                frame_data['highlights'] = highlights
                frame_data['scene_metrics'] = scene_metrics
            self.frame_data.append(frame_data)
    
    def _generate_frame_image(self, frame_number, frame_value, accepted):
        """Generiert ein Demo-Frame-Bild basierend auf Frame-Wert und Status."""
        import cv2
        import numpy as np
        
        # Bildgröße
        width, height = 320, 240
        
        # Farbe basierend auf Frame-Wert (0-1 -> 0-255)
        color_intensity = int(frame_value * 255)
        
        # Hintergrundfarbe basierend auf Akzeptanz
        if accepted:
            # Grüne Töne für akzeptierte Frames
            bg_color = (0, color_intensity, 0)
        else:
            # Rote Töne für abgelehnte Frames
            bg_color = (0, 0, color_intensity)
        
        # Bild erstellen
        image = np.full((height, width, 3), bg_color, dtype=np.uint8)
        
        # Frame-Nummer und Wert als Text hinzufügen
        text = f"Frame {frame_number}"
        value_text = f"Value: {frame_value:.3f}"
        status_text = "ACCEPTED" if accepted else "REJECTED"
        
        # Text-Positionen
        cv2.putText(image, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.putText(image, value_text, (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        cv2.putText(image, status_text, (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Filter-ID hinzufügen
        cv2.putText(image, self.filter_id, (10, height - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)
        
        return image

    @staticmethod
    def _box_center(box: Any):
        if not box or len(box) != 4:
            return None
        x1, y1, x2, y2 = box
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    @staticmethod
    def _point_distance(a, b):
        if a is None or b is None:
            return None
        return math.hypot(a[0] - b[0], a[1] - b[1])

    @staticmethod
    def _point_inside_box(point, box: Any) -> bool:
        if point is None or not box or len(box) != 4:
            return False
        x1, y1, x2, y2 = box
        return x1 <= point[0] <= x2 and y1 <= point[1] <= y2

    def _update_ball_state(self, center):
        prev_center = self._scene_state.get('ball_center')
        if center is None or prev_center is None:
            self._scene_state['ball_still_frames'] = 0 if center is None else self._scene_state.get('ball_still_frames', 0)
        else:
            dist = self._point_distance(center, prev_center) or 0.0
            if dist < 15.0:
                self._scene_state['ball_still_frames'] = self._scene_state.get('ball_still_frames', 0) + 1
            else:
                self._scene_state['ball_still_frames'] = 0
        self._scene_state['ball_center'] = center

    def _evaluate_scene_rules(self, frame_number, detections):
        detections = detections or []
        if frame_number is None:
            self._scene_state['ball_center'] = None
            self._scene_state['ball_still_frames'] = 0
            return [], {}

        highlights = []
        metrics: Dict[str, Any] = {}

        def _label(det):
            lbl = det.get('label') or ''
            return lbl.lower()

        ball_dets = [d for d in detections if 'ball' in _label(d)]
        goal_dets = [d for d in detections if 'goal' in _label(d)]
        player_dets = [d for d in detections if any(tag in _label(d) for tag in ('player', 'person'))]

        top_ball = max(ball_dets, key=lambda d: d.get('confidence', 0.0)) if ball_dets else None
        top_goal = max(goal_dets, key=lambda d: d.get('confidence', 0.0)) if goal_dets else None

        metrics['ball_confidence'] = top_ball.get('confidence') if top_ball else ''
        metrics['goal_confidence'] = top_goal.get('confidence') if top_goal else ''
        metrics['player_count'] = len(player_dets)

        ball_center = self._box_center(top_ball.get('box')) if top_ball else None
        self._update_ball_state(ball_center)
        metrics['ball_still_frames'] = self._scene_state.get('ball_still_frames', 0)

        if top_goal and ball_center is not None:
            goal_center = self._box_center(top_goal.get('box'))
            distance = self._point_distance(ball_center, goal_center) or 0.0
            metrics['ball_goal_distance'] = distance
            if self._point_inside_box(ball_center, top_goal.get('box')):
                highlights.append({
                    'type': 'ball_in_goal',
                    'description': 'Ball befindet sich im Torbereich',
                    'ball_confidence': top_ball.get('confidence'),
                    'goal_confidence': top_goal.get('confidence')
                })
            if self._scene_state.get('ball_still_frames', 0) >= 3 and distance < 120.0:
                highlights.append({
                    'type': 'ball_near_goal_still',
                    'description': 'Ball nahe Tor und nahezu still – möglicher Freistoß',
                    'ball_confidence': top_ball.get('confidence'),
                    'goal_confidence': top_goal.get('confidence'),
                    'frames_still': self._scene_state.get('ball_still_frames', 0),
                    'distance': distance
                })
        else:
            metrics['ball_goal_distance'] = ''

        return highlights, metrics
    
    def _calculate_sub_filter_stats(self):
        """Berechnet Statistiken für Sub-Filter (lumina, blurr, histogram, etc.)."""
        sub_filter_stats = {}
        
        # Sammle alle Sub-Filter Ergebnisse
        for frame_data in self.frame_data:
            if 'sub_filter_results' in frame_data:
                for sub_filter_name, result in frame_data['sub_filter_results'].items():
                    if sub_filter_name not in sub_filter_stats:
                        sub_filter_stats[sub_filter_name] = {
                            'values': [],
                            'accepted_count': 0,
                            'rejected_count': 0,
                            'total_count': 0,
                            'frame_data': [],  # Für Quick Analysis
                            'processing_times': [],  # Verarbeitungszeiten für Sub-Filter
                            'cpu_usage': [],  # CPU-Auslastung für Sub-Filter
                            'ram_usage': []   # RAM-Auslastung für Sub-Filter
                        }
                    
                    sub_filter_stats[sub_filter_name]['values'].append(result.get('value', 0))
                    sub_filter_stats[sub_filter_name]['total_count'] += 1
                    
                    # Verarbeitungszeit und System-Metriken für Sub-Filter sammeln
                    # Verwende die Hauptfilter-Metriken als Basis (da Sub-Filter parallel laufen)
                    if 'processing_time' in frame_data:
                        sub_filter_stats[sub_filter_name]['processing_times'].append(frame_data['processing_time'])
                    
                    # Downscale-Zeit sammeln
                    if 'downscale_time' in frame_data and frame_data['downscale_time'] is not None:
                        if 'downscale_times' not in sub_filter_stats[sub_filter_name]:
                            sub_filter_stats[sub_filter_name]['downscale_times'] = []
                        sub_filter_stats[sub_filter_name]['downscale_times'].append(frame_data['downscale_time'])
                    
                    # System-Metriken vom Hauptfilter übernehmen (da sie gleichzeitig laufen)
                    if len(self.cpu_usage) > 0:
                        sub_filter_stats[sub_filter_name]['cpu_usage'].append(self.cpu_usage[-1] if self.cpu_usage else 0)
                    if len(self.ram_usage) > 0:
                        sub_filter_stats[sub_filter_name]['ram_usage'].append(self.ram_usage[-1] if self.ram_usage else 0)
                    
                    # Frame-Daten für Quick Analysis speichern
                    sub_filter_stats[sub_filter_name]['frame_data'].append({
                        'frame_number': frame_data['frame_number'],
                        'value': result.get('value', 0),
                        'accepted': result.get('accepted', False),
                        'image_path': frame_data.get('image_path', ''),
                        'timestamp': frame_data.get('timestamp', 0)
                    })
                    
                    if result.get('accepted', False):
                        sub_filter_stats[sub_filter_name]['accepted_count'] += 1
                    else:
                        sub_filter_stats[sub_filter_name]['rejected_count'] += 1
        
        # Berechne Statistiken für jeden Sub-Filter
        for sub_filter_name, stats in sub_filter_stats.items():
            if stats['values']:
                stats['min'] = min(stats['values'])
                stats['max'] = max(stats['values'])
                stats['mean'] = statistics.mean(stats['values'])
                stats['median'] = statistics.median(stats['values'])
                stats['acceptance_rate'] = stats['accepted_count'] / stats['total_count'] if stats['total_count'] > 0 else 0
                
                # Verarbeitungszeit-Statistiken berechnen
                if stats['processing_times']:
                    stats['processing_time'] = {
                        'min': min(stats['processing_times']),
                        'max': max(stats['processing_times']),
                        'mean': statistics.mean(stats['processing_times']),
                        'median': statistics.median(stats['processing_times'])
                    }
                else:
                    stats['processing_time'] = None
                
                # Downscale-Zeit-Statistiken berechnen
                if 'downscale_times' in stats and stats['downscale_times']:
                    stats['downscale_time'] = {
                        'min': min(stats['downscale_times']),
                        'max': max(stats['downscale_times']),
                        'mean': statistics.mean(stats['downscale_times']),
                        'median': statistics.median(stats['downscale_times'])
                    }
                else:
                    stats['downscale_time'] = None
                
                # System-Usage-Statistiken berechnen
                if stats['cpu_usage']:
                    stats['system_usage'] = {
                        'cpu': {
                            'min': min(stats['cpu_usage']),
                            'max': max(stats['cpu_usage']),
                            'mean': statistics.mean(stats['cpu_usage'])
                        },
                        'ram': {
                            'min': min(stats['ram_usage']) if stats['ram_usage'] else 0,
                            'max': max(stats['ram_usage']) if stats['ram_usage'] else 0,
                            'mean': statistics.mean(stats['ram_usage']) if stats['ram_usage'] else 0
                        }
                    }
                else:
                    stats['system_usage'] = None
                
                # Quick Analysis Frames generieren (N wird später in get_statistics gesetzt)
                stats['analysis_frames'] = self._generate_quick_analysis_frames(stats['frame_data'])
            else:
                stats['min'] = 0
                stats['max'] = 0
                stats['mean'] = 0
                stats['median'] = 0
                stats['acceptance_rate'] = 0
                stats['processing_time'] = None
                stats['system_usage'] = None
                stats['analysis_frames'] = {'top': [], 'bottom': [], 'median': [], 'mean': []}
        
        return sub_filter_stats
    
    def _generate_quick_analysis_frames(self, frame_data, n: int = 5):
        """Generiert Quick Analysis Frames. Für TRIAGE Subfilter-Werte verwenden.
        Erwartung: frame_data enthält sub_filter_results je Frame.
        """
        if not frame_data:
            return {'top': [], 'bottom': [], 'median': [], 'mean': []}
        n = max(1, int(n))
        
        # Wenn es Subfilter gibt, aggregiere über deren Werte
        # Sammle pro Frame einen repräsentativen Wert: Mittelwert aller Subfilter-Werte
        frame_value_pairs = []
        for fr in frame_data:
            sub = fr.get('sub_filter_results') or {}
            extracted_values = []
            for res in sub.values():
                # res kann Dict, Zahl oder Bool sein → sicher extrahieren
                if isinstance(res, dict):
                    val = res.get('value')
                    if isinstance(val, (int, float)):
                        extracted_values.append(val)
                elif isinstance(res, (int, float)):
                    extracted_values.append(res)
                # bool oder andere Typen werden ignoriert
            if extracted_values:
                agg_val = statistics.mean(extracted_values)
            else:
                # Fallback: nutze vorhandenen 'value' (z. B. AI), sonst 0.0
                agg_val = fr.get('value') if isinstance(fr.get('value'), (int, float)) else 0.0
            frame_value_pairs.append({**fr, 'agg_value': agg_val})
        
        sorted_frames = sorted(frame_value_pairs, key=lambda x: x['agg_value'])
        
        # Top/Bottom N anhand agg_value
        top_frames = sorted_frames[-n:] if len(sorted_frames) >= n else sorted_frames
        bottom_frames = sorted_frames[:n] if len(sorted_frames) >= n else sorted_frames
        
        # Median/Mean-Bereiche anhand agg_value
        values_only = [f['agg_value'] for f in frame_value_pairs]
        median_value = statistics.median(values_only)
        mean_value = statistics.mean(values_only)
        median_frames = sorted(frame_value_pairs, key=lambda x: abs(x['agg_value'] - median_value))[:n]
        mean_frames = sorted(frame_value_pairs, key=lambda x: abs(x['agg_value'] - mean_value))[:n]
        
        return {
            'top': top_frames,
            'bottom': bottom_frames,
            'median': median_frames,
            'mean': mean_frames
        }
    
    def calculate_analysis_frames(self, n: int = 5):
        """Berechnet Top/Bottom/Median/Mean Frames auf Basis Subfilter-Aggregat oder AI-Score."""
        if not self.frame_data:
            return
        n = max(1, int(n))
        # Aggregiere Wert pro Frame (Subfilter-Mittel oder Fallback value)
        pairs = []
        for fr in self.frame_data:
            sub = fr.get('sub_filter_results') or {}
            extracted_values = []
            for res in sub.values():
                if isinstance(res, dict):
                    val = res.get('value')
                    if isinstance(val, (int, float)):
                        extracted_values.append(val)
                elif isinstance(res, (int, float)):
                    extracted_values.append(res)
            agg = statistics.mean(extracted_values) if extracted_values else (fr.get('value') if isinstance(fr.get('value'), (int, float)) else 0.0)
            pairs.append({**fr, 'agg_value': agg})
        sorted_frames = sorted(pairs, key=lambda x: x['agg_value'])
        self.top_frames = sorted_frames[-n:] if len(sorted_frames) >= n else sorted_frames
        self.bottom_frames = sorted_frames[:n] if len(sorted_frames) >= n else sorted_frames
        vals = [f['agg_value'] for f in pairs]
        if len(sorted_frames) >= n:
            median_val = statistics.median(vals)
            half = max(1, n // 2)
            self.median_frames = sorted(pairs, key=lambda x: abs(x['agg_value'] - median_val))[:n]
        else:
            self.median_frames = sorted_frames
        if len(sorted_frames) >= n:
            mean_val = statistics.mean(vals)
            self.mean_frames = sorted(pairs, key=lambda x: abs(x['agg_value'] - mean_val))[:n]
        else:
            self.mean_frames = sorted_frames
    
    def get_statistics(self, top_n: int = 5):
        if not self.processing_times:
            return {}
        
        # Berechne Analysis-Frames
        self.calculate_analysis_frames(n=top_n)
        
        stats = {
            "filter_id": self.filter_id,
            "filter_name": self.filter_name,
            "filter_type": self.filter_type,
            "session_id": self.session_id,
            "frames_processed": self.frames_processed,
            "frames_accepted": self.frames_accepted,
            "frames_rejected": self.frames_rejected,
            "acceptance_rate": self.frames_accepted / self.frames_processed if self.frames_processed > 0 else 0,
            "processing_time": {
                "min": min(self.processing_times),
                "max": max(self.processing_times),
                "mean": statistics.mean(self.processing_times),
                "median": statistics.median(self.processing_times)
            },
            "system_usage": {
                "cpu": {
                    "min": min(self.cpu_usage) if self.cpu_usage else 0,
                    "max": max(self.cpu_usage) if self.cpu_usage else 0,
                    "mean": statistics.mean(self.cpu_usage) if self.cpu_usage else 0
                },
                "ram": {
                    "min": min(self.ram_usage) if self.ram_usage else 0,
                    "max": max(self.ram_usage) if self.ram_usage else 0,
                    "mean": statistics.mean(self.ram_usage) if self.ram_usage else 0
                },
                "gpu": {
                    "min": min(self.gpu_usage) if self.gpu_usage else 0,
                    "max": max(self.gpu_usage) if self.gpu_usage else 0,
                    "mean": statistics.mean(self.gpu_usage) if self.gpu_usage else 0
                }
            }
        }
        
        if self.frame_values:
            stats["frame_values"] = {
                "min": min(self.frame_values),
                "max": max(self.frame_values),
                "mean": statistics.mean(self.frame_values),
                "median": statistics.median(self.frame_values)
            }
        
        # Analysis-Frames hinzufügen (enthalten jetzt 'agg_value' statt 'value' für TRIAGE)
        stats["analysis_frames"] = {
            "top": [{"frame_number": f["frame_number"], "value": (f.get("agg_value", f.get("value"))), "accepted": f["accepted"]} for f in self.top_frames],
            "bottom": [{"frame_number": f["frame_number"], "value": (f.get("agg_value", f.get("value"))), "accepted": f["accepted"]} for f in self.bottom_frames],
            "median": [{"frame_number": f["frame_number"], "value": (f.get("agg_value", f.get("value"))), "accepted": f["accepted"]} for f in self.median_frames],
            "mean": [{"frame_number": f["frame_number"], "value": (f.get("agg_value", f.get("value"))), "accepted": f["accepted"]} for f in self.mean_frames]
        }
        
        # Sub-Filter Statistiken hinzufügen (für Triage-Filter)
        if self.filter_type == 'filter' and self.frame_data:
            stats["sub_filter_stats"] = self._calculate_sub_filter_stats()
        
        return stats

# Globale Metriken-Sammlung
filter_metrics_collection = {}

def generate_pipeline_summary(blocks):
    """Generiert eine lesbare Zusammenfassung der Pipeline-Konfiguration."""
    if not blocks:
        return "Leere Pipeline"
    
    summary_parts = []
    filter_count = 0
    ai_count = 0
    
    for block in blocks:
        if not block.get('enabled', True):
            continue
            
        block_type = block.get('type', 'unknown')
        block_name = block.get('name', f'{block_type}_block')
        
        if block_type == 'import':
            source_type = block.get('config', {}).get('source_type', 'file')
            if source_type == 'stream':
                summary_parts.append(f"Stream Import")
            else:
                summary_parts.append(f"File Import")
        elif block_type == 'filter':
            filter_count += 1
        elif block_type == 'ai':
            ai_count += 1
        elif block_type == 'analysis_limit':
            max_frames = block.get('config', {}).get('max_frames', 0)
            summary_parts.append(f"Analysis Limit ({'unbegrenzt' if (isinstance(max_frames,(int,float)) and max_frames<=0) else max_frames} Frames)")
        elif block_type == 'export':
            mode = block.get('config', {}).get('mode', 'ui_and_local')
            summary_parts.append(f"Export ({mode})")
    
    # Füge Filter-Zusammenfassung hinzu
    if filter_count > 0:
        summary_parts.append(f"Triage ({filter_count} Filter)")
    if ai_count > 0:
        summary_parts.append(f"AI-Analyse ({ai_count} Blöcke)")
    
    return " → ".join(summary_parts) if summary_parts else "Keine aktiven Blöcke"


def _normalize_session_id(session_id: str) -> str:
    try:
        s = str(session_id)
    except Exception:
        s = ""
    return s if s.startswith("session_") else f"session_{s}"


def _get_model_defaults(model_type: str) -> Dict[str, Any]:
    """Holt Standard-Parameter-Werte für ein Modell aus der Registry.
    
    Args:
        model_type: Name des Modells (z.B. "aesthetic", "yolo_detect")
    
    Returns:
        Dict mit Parameter-Namen als Keys und Default-Werten als Values
    """
    try:
        from backend.models.registry import registry
        model_info = registry.get_model(model_type)
        if not model_info or not model_info.parameters:
            return {}
        
        defaults = {}
        for param_name, param_obj in model_info.parameters.items():
            # param_obj ist ein ModelParameter mit default-Attribut
            if hasattr(param_obj, 'default') and param_obj.default is not None:
                defaults[param_name] = param_obj.default
        return defaults
    except Exception:
        # Falls Registry nicht verfügbar oder Fehler: leeres Dict zurückgeben
        return {}


def _build_session_csv_bytes(session_id: str) -> bytes:
    """Erzeugt die CSV-Bytes für eine Session (wird von Export und Bundle genutzt).
    Ersetzt threshold_min/threshold_max/downscale_time durch min,max,mean,median (pro Wert-Serie)."""
    # Statistiken je (filter_id, subfilter_name) vorbereiten
    from typing import Dict as _Dict, List as _List, Tuple as _Tuple
    value_lists: _Dict[_Tuple[str, str], _List[float]] = {}

    norm_id = _normalize_session_id(session_id)
    for filter_id, metrics in filter_metrics_collection.items():
        if metrics.session_id != norm_id:
            continue
        block_type = metrics.filter_type
        for fr in metrics.frame_data:
            if block_type == 'filter':
                for sub_name, sub_res in (fr.get('sub_filter_results') or {}).items():
                    val = sub_res.get('value')
                    if isinstance(val, (int, float)):
                        value_lists.setdefault((filter_id, str(sub_name)), []).append(float(val))
            else:
                val = fr.get('value')
                if isinstance(val, (int, float)):
                    value_lists.setdefault((filter_id, ''), []).append(float(val))

    def _stats(vals: _List[float]) -> _Dict[str, float]:
        if not vals:
            return {'min': '', 'max': '', 'mean': '', 'median': ''}
        s = sorted(vals)
        n = len(s)
        median = s[n//2] if n % 2 == 1 else (s[n//2-1] + s[n//2]) / 2.0
        return {'min': s[0], 'max': s[-1], 'mean': sum(s)/n, 'median': median}

    series_stats: _Dict[_Tuple[str, str], _Dict[str, float]] = {k: _stats(v) for k, v in value_lists.items()}

    # Sammle alle Parameter-Namen aus allen AI-Filter-Konfigurationen für dynamische CSV-Spalten
    all_param_names = set()
    for filter_id, metrics in filter_metrics_collection.items():
        if metrics.session_id != norm_id:
            continue
        if metrics.filter_type == 'ai' and hasattr(metrics, 'filter_config'):
            filter_config = getattr(metrics, 'filter_config', {})
            # Füge alle Keys hinzu (außer model_type, device, use_original_frame die wir separat behandeln)
            for key in filter_config.keys():
                if key not in ['model_type', 'device', 'use_original_frame']:
                    all_param_names.add(key)
    
    # Sortiere Parameter-Namen für konsistente Spaltenreihenfolge
    sorted_param_names = sorted(all_param_names)

    # Sammle Zeilen
    rows = []
    for filter_id, metrics in filter_metrics_collection.items():
        if metrics.session_id != norm_id:
            continue
        block_type = metrics.filter_type
        filter_name = metrics.filter_name
        for fr in metrics.frame_data:
            base = {
                'session_id': session_id,
                'filter_id': filter_id,
                'filter_name': filter_name,
                'block_type': block_type,
                'frame_number': fr.get('frame_number'),
                'accepted': fr.get('accepted'),
                'value': (fr.get('value') if block_type != 'filter' else ''),
                'processing_time': fr.get('processing_time'),
                'timestamp_iso': datetime.fromtimestamp(fr.get('timestamp', 0)).isoformat() if fr.get('timestamp') else '',
                'image_path': fr.get('image_path', ''),
                'audio_rms': (fr.get('sub_filter_results') or {}).get('audio_rms', ''),
                'audio_peak': (fr.get('sub_filter_results') or {}).get('peak', ''),
            }
            # Hole Filter-Config für Schwellenwerte/Einstellungen
            metrics_obj = filter_metrics_collection.get(filter_id)
            filter_config_dict = getattr(metrics_obj, 'filter_config', {}) if metrics_obj else {}
            
            if block_type == 'filter':
                sub = fr.get('sub_filter_results') or {}
                if isinstance(sub, dict):
                    for sub_name, sub_res in sub.items():
                        # sub_res sollte ein Dict mit 'value' sein
                        val = sub_res.get('value') if isinstance(sub_res, dict) else None
                        row = dict(base)
                        row.update({'subfilter_name': sub_name, 'sub_value': val})
                        st = series_stats.get((filter_id, str(sub_name)), {'min':'','max':'','mean':'','median':''})
                        row.update({'min': st['min'], 'max': st['max'], 'mean': st['mean'], 'median': st['median']})
                        # Füge Schwellenwerte für diesen Subfilter hinzu
                        subfilter_config = filter_config_dict.get(sub_name, {})
                        row.update({
                            'threshold': subfilter_config.get('threshold', ''),
                            'threshold_min': subfilter_config.get('threshold_min', ''),
                            'threshold_max': subfilter_config.get('threshold_max', ''),
                            'device': '',  # Kein device für Triage
                            'use_original_frame': '',
                            'model_type': '',
                        })
                        row.update({
                            'ball_confidence': '',
                            'goal_confidence': '',
                            'player_count': '',
                            'ball_goal_distance': '',
                            'ball_still_frames': '',
                            'highlights': '',
                            'detections_json': '',
                            'class_summary_json': ''
                        })
                        rows.append(row)
            elif block_type == 'audio_peak':
                # Audio Peak: Eine Zeile pro Frame
                row = dict(base)
                row.update({'subfilter_name': '', 'sub_value': ''})
                row.update({'min': '', 'max': '', 'mean': '', 'median': ''})
                # Config
                row.update({
                    'threshold': filter_config_dict.get('threshold_rms', ''),
                    'threshold_min': '',
                    'threshold_max': '',
                    'device': '',
                    'use_original_frame': '',
                    'model_type': '',
                })
                # Meta placeholders
                row.update({
                    'ball_confidence': '',
                    'goal_confidence': '',
                    'player_count': '',
                    'ball_goal_distance': '',
                    'ball_still_frames': '',
                    'highlights': '',
                    'detections_json': '',
                    'class_summary_json': ''
                })
                rows.append(row)

            else:
                # AI-Filter: keine Subfilter, aber alle Modell-Einstellungen
                row = dict(base)
                row.update({'subfilter_name': '', 'sub_value': ''})
                st = series_stats.get((filter_id, ''), {'min':'','max':'','mean':'','median':''})
                row.update({'min': st['min'], 'max': st['max'], 'mean': st['mean'], 'median': st['median']})
                # Füge AI-Modell-Einstellungen hinzu (threshold_min/max nicht für AI)
                row.update({
                    'threshold': filter_config_dict.get('threshold', ''),
                    'threshold_min': '',  # Kein threshold_min/max für AI
                    'threshold_max': '',
                    'device': filter_config_dict.get('device', ''),
                    'use_original_frame': str(filter_config_dict.get('use_original_frame', False)).lower() if filter_config_dict.get('use_original_frame') is not None else '',
                    'model_type': filter_config_dict.get('model_type', ''),
                })
                
                sub_res = fr.get('sub_filter_results') or {}
                # Versuche Meta-Daten aus verschiedenen Quellen zu holen
                meta_data = sub_res.get('meta') or fr.get('scene_metrics') or {}
                
                row.update({
                    'ball_confidence': meta_data.get('ball_confidence', ''),
                    'goal_confidence': meta_data.get('goal_confidence', ''),
                    'player_count': meta_data.get('player_count', ''),
                    'ball_goal_distance': meta_data.get('ball_goal_distance', ''),
                    'ball_still_frames': meta_data.get('ball_still_frames', ''),
                    'highlights': meta_data.get('highlights', ''),
                    'detections_json': meta_data.get('detections_json', ''),
                    'class_summary_json': meta_data.get('class_summary_json', ''),
                })
                # Füge alle weiteren Modell-spezifischen Parameter hinzu
                for param_name in sorted_param_names:
                    row[f'param_{param_name}'] = filter_config_dict.get(param_name, '')
                rows.append(row)

    import io
    output = io.StringIO()
    writer = csv.writer(output, delimiter=';')
    # Header mit Config-Spalten für Schwellenwerte/Einstellungen
    # Basis-Spalten + Triage-Schwellenwerte + AI-Basis-Einstellungen + dynamische Modell-Parameter
    base_header = [
        'session_id','filter_id','filter_name','block_type','frame_number','accepted','value',
        'subfilter_name','sub_value','min','max','mean','median','processing_time','timestamp_iso','image_path',
        'audio_rms','audio_peak',
        'threshold','threshold_min','threshold_max','device','use_original_frame','model_type',
        'ball_confidence','goal_confidence','player_count','ball_goal_distance','ball_still_frames',
        'highlights','detections_json','class_summary_json'
    ]
    # Füge dynamische Parameter-Spalten hinzu (mit param_-Prefix für Klarheit)
    param_headers = [f'param_{p}' for p in sorted_param_names]
    csv_header = base_header + param_headers
    writer.writerow(csv_header)
    for r in rows:
        # Basis-Zeile
        base_row = [
            r.get('session_id'), r.get('filter_id'), r.get('filter_name'), r.get('block_type'), r.get('frame_number'),
            int(bool(r.get('accepted'))), r.get('value'), r.get('subfilter_name'), r.get('sub_value'),
            r.get('min'), r.get('max'), r.get('mean'), r.get('median'), r.get('processing_time'),
            r.get('timestamp_iso'), r.get('image_path'),
            r.get('audio_rms', ''), r.get('audio_peak', ''),
            r.get('threshold', ''), r.get('threshold_min', ''), r.get('threshold_max', ''),
            r.get('device', ''), r.get('use_original_frame', ''), r.get('model_type', ''),
            r.get('ball_confidence', ''), r.get('goal_confidence', ''), r.get('player_count', ''),
            r.get('ball_goal_distance', ''), r.get('ball_still_frames', ''),
            r.get('highlights', ''), r.get('detections_json', ''), r.get('class_summary_json', '')
        ]
        # Füge Parameter-Werte hinzu
        param_values = [r.get(f'param_{p}', '') for p in sorted_param_names]
        writer.writerow(base_row + param_values)
    return output.getvalue().encode('utf-8')


@router.get("/export/csv/{session_id}")
async def export_session_csv(session_id: str):
    """Exportiert detaillierte Frame-Durchläufe der aktuellen Session als CSV.
    Spalten: session_id;filter_id;filter_name;block_type;frame_number;accepted;value;
             subfilter_name;sub_value;min;max;mean;median;processing_time;timestamp_iso;image_path;
             threshold;threshold_min;threshold_max;device;use_original_frame;model_type
    (Für Triage-Filter: threshold/threshold_min/threshold_max pro Subfilter. Für AI-Filter: alle Modell-Einstellungen.)
    """
    try:
        csv_bytes = _build_session_csv_bytes(session_id)
        return Response(
            content=csv_bytes,
            media_type='text/csv; charset=utf-8',
            headers={'Content-Disposition': f'attachment; filename=session_{session_id}_frames.csv'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"CSV-Export fehlgeschlagen: {str(e)}")


class ExportBundleRequest(BaseModel):
    session_id: str
    include_all_frames: bool = False
    include_triage_summary: bool = True
    include_ai_summary: bool = True
    include_final_accepted: bool = True
    include_csv: bool = True
    top_n: int = 5


@router.post("/export/bundle")
async def export_bundle(req: ExportBundleRequest):
    """Erstellt ein ZIP-Bundle für eine Session gemäß Optionen."""
    import zipfile
    import tempfile
    import os
    from pathlib import Path
    try:
        # Temporäre ZIP-Datei
        with tempfile.NamedTemporaryFile(delete=False, suffix='.zip') as temp_zip:
            temp_zip_path = temp_zip.name
        
        with zipfile.ZipFile(temp_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            norm_id = _normalize_session_id(req.session_id)
            root = norm_id
            # 1) CSV
            if req.include_csv:
                try:
                    csv_bytes = _build_session_csv_bytes(req.session_id)
                    zipf.writestr(f"{root}/csv/session_{req.session_id}_frames.csv", csv_bytes)
                except Exception as e:
                    logger.warn('EXPORT', 'CSV konnte nicht erzeugt werden', {'error': str(e)})
            
            # 2) Alle Frames
            if req.include_all_frames:
                exports_dir = Path(f"exports/{norm_id}/frames")
                if exports_dir.exists():
                    for filter_dir in exports_dir.iterdir():
                        if filter_dir.is_dir():
                            for fp in filter_dir.glob("*.jpg"):
                                arc = f"{root}/frames_all/{filter_dir.name}/{fp.name}"
                                zipf.write(fp, arc)
            
            # Hilfsfunktion: Kategorien exportieren
            def export_category_frames(metrics, model_or_sub_name, base_prefix):
                try:
                    stats = metrics.get_statistics()
                    analysis = (stats or {}).get('analysis_frames', {})
                    for category in ['top','bottom','median','mean']:
                        frames = analysis.get(category, [])[:max(0, req.top_n)]
                        # Sortierung klarstellen: Top absteigend nach Wert, Bottom aufsteigend; Median/Mean beibehalten
                        if category == 'top':
                            frames_sorted = sorted(frames, key=lambda x: x.get('value', 0.0), reverse=True)
                        elif category == 'bottom':
                            frames_sorted = sorted(frames, key=lambda x: x.get('value', 0.0))
                        else:
                            frames_sorted = frames
                        safe_name = str(model_or_sub_name).strip().replace(' ', '_')
                        for rank, f in enumerate(frames_sorted, start=1):
                            num = f.get('frame_number')
                            val = f.get('value')
                            if num is None:
                                continue
                            # Finde Bildpfad (bevorzugt Original)
                            image_path = None
                            for fr in metrics.frame_data:
                                if fr.get('frame_number') == num:
                                    image_path = fr.get('image_path')
                                    break
                            if image_path:
                                original_candidate = image_path[:-4] + '_original.jpg' if image_path.lower().endswith('.jpg') else None
                                if original_candidate and os.path.exists(original_candidate):
                                    image_path = original_candidate
                            if image_path and os.path.exists(image_path):
                                # Dateiname mit echter Frame-Nummer und Wert
                                arc = (
                                    f"{root}/{base_prefix}/{safe_name}/{category}_{req.top_n}/"
                                    f"{metrics.filter_id}_rank_{rank:02d}_frame_{num:06d}_value_{(val if isinstance(val,(int,float)) else 0):.3f}.jpg"
                                )
                                zipf.write(image_path, arc)
                except Exception as e:
                    logger.warn('EXPORT', 'Kategorie-Export übersprungen', {'filter': getattr(metrics, 'filter_id', 'unknown'), 'error': str(e)})
            
            # 3) Triage- und AI-Zusammenfassungen
            for metrics in list(filter_metrics_collection.values()):
                try:
                    if metrics.session_id != norm_id:
                        continue
                    if req.include_triage_summary and metrics.filter_type == 'filter':
                        stats = metrics.get_statistics()
                        sub_stats = (stats or {}).get('sub_filter_stats', {})
                        for sub_name in sub_stats.keys():
                            export_category_frames(metrics, sub_name, base_prefix='triage')
                    if req.include_ai_summary and metrics.filter_type == 'ai':
                        model_name = (metrics.filter_name or 'ai')
                        export_category_frames(metrics, model_name, base_prefix='ai')
                except Exception as e:
                    logger.warn('EXPORT', 'Filter-Metriken übersprungen', {'filter': getattr(metrics, 'filter_id', 'unknown'), 'error': str(e)})
            
            # 4) Final akzeptierte Frames
            if req.include_final_accepted:
                final_list = (pipeline_status.get('final_accepted') or {}).get(norm_id, [])
                for item in final_list:
                    img = item.get('image_path')
                    num = item.get('frame_number')
                    if img and os.path.exists(img):
                        arc = f"{root}/accepted_final/frame_{num:06d}.jpg"
                        zipf.write(img, arc)
        
        # Zip lesen und zurückgeben
        with open(temp_zip_path, 'rb') as f:
            content = f.read()
        os.unlink(temp_zip_path)
        return Response(
            content=content,
            media_type='application/zip',
            headers={'Content-Disposition': f'attachment; filename=session_{req.session_id}_export.zip'}
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Export-Bundle fehlgeschlagen: {str(e)}")

@router.get("/status")
async def get_pipeline_status():
    """Gibt den aktuellen Status der Pipeline zurück."""
    try:
        # Aktualisiere Filter-Metriken im Status
        pipeline_status["filter_metrics"] = {
            filter_id: metrics.get_statistics() 
            for filter_id, metrics in filter_metrics_collection.items()
        }
        
        # Pipeline-Status zurückgeben
        return {
            "running": pipeline_status["running"],
            "paused": pipeline_status.get("paused", False),
            "session_id": pipeline_status["session_id"],
            "processed_frames": pipeline_status["processed_frames"],
            "total_frames": pipeline_status["total_frames"],
            "start_time": pipeline_status["start_time"],
            "current_block": pipeline_status["current_block"],
            "uptime_seconds": time.time() - pipeline_status["start_time"] if pipeline_status["start_time"] else 0,
            "fps": pipeline_status["processed_frames"] / (time.time() - pipeline_status["start_time"]) if pipeline_status["start_time"] and pipeline_status["processed_frames"] > 0 else 0,
            "filter_metrics": pipeline_status.get("filter_metrics", {}),
            "filter_order": pipeline_status.get("filter_order", [])
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen des Pipeline-Status: {str(e)}")


@router.get("/frames/analysis/{session_id}")
async def get_frame_analysis(session_id: str, top_n: int = 5):
    """Gibt Quick-Analysis-Daten zurück (Top N, Bottom N, Median N, Mean N) pro Filter.
    Zusätzlich werden (falls vorhanden) Subfilter-Analysen für Triage-Filter zurückgegeben.
    Struktur pro Filter-ID:
      {
        'top': [...], 'bottom': [...], 'median': [...], 'mean': [...],
        'sub_filters': { subName: { 'top': [...], 'bottom': [...], 'median': [...], 'mean': [...] } }
      }
    """
    try:
        analysis_data = {}
        
        for filter_id, metrics in filter_metrics_collection.items():
            if metrics.session_id == session_id:
                stats = metrics.get_statistics(top_n=top_n)
                if stats and "analysis_frames" in stats:
                    # Basis Frames
                    bundle = stats["analysis_frames"]
                    # Subfilter-Analysen anfügen (falls TRIAGE)
                    if metrics.filter_type == 'filter' and stats.get('sub_filter_stats'):
                        sub_map = {}
                        for sub_name, sub_stats in stats['sub_filter_stats'].items():
                            sub_frames = (sub_stats or {}).get('analysis_frames', {'top': [], 'bottom': [], 'median': [], 'mean': []})
                            sub_map[sub_name] = sub_frames
                        # Flach mit Zusatzschlüssel
                        bundle = {
                            'top': bundle.get('top', []),
                            'bottom': bundle.get('bottom', []),
                            'median': bundle.get('median', []),
                            'mean': bundle.get('mean', []),
                            'sub_filters': sub_map
                        }
                    analysis_data[filter_id] = bundle
        
        return {
            "ok": True,
            "session_id": session_id,
            "analysis_data": analysis_data
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen der Frame-Analyse: {str(e)}")

@router.get("/frames/all/{session_id}/{filter_id}")
async def get_all_frames(session_id: str, filter_id: str, page: int = 1, limit: int = 100):
    """Gibt alle Frames für einen Filter zurück mit Pagination."""
    try:
        if filter_id not in filter_metrics_collection:
            raise HTTPException(status_code=404, detail=f"Filter {filter_id} nicht gefunden")
        
        metrics = filter_metrics_collection[filter_id]
        if metrics.session_id != session_id:
            raise HTTPException(status_code=404, detail=f"Session {session_id} nicht gefunden")
        
        # Pagination
        start_idx = (page - 1) * limit
        end_idx = start_idx + limit
        
        frames_data = metrics.frame_data[start_idx:end_idx]
        total_frames = len(metrics.frame_data)
        has_more = end_idx < total_frames
        
        return {
            "ok": True,
            "session_id": session_id,
            "filter_id": filter_id,
            "frames": frames_data,
            "total": total_frames,
            "page": page,
            "limit": limit,
            "has_more": has_more
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen der Frames: {str(e)}")

@router.get("/frames/image/{session_id}/{filter_id}/{frame_number}")
async def get_frame_image(session_id: str, filter_id: str, frame_number: int):
    """Gibt einzelnes Frame-Bild zurück (JPEG)."""
    try:
        if filter_id not in filter_metrics_collection:
            raise HTTPException(status_code=404, detail=f"Filter {filter_id} nicht gefunden")
        
        metrics = filter_metrics_collection[filter_id]
        if metrics.session_id != session_id:
            raise HTTPException(status_code=404, detail=f"Session {session_id} nicht gefunden")
        
        # Finde Frame-Daten
        frame_data = None
        for frame in metrics.frame_data:
            if frame['frame_number'] == frame_number:
                frame_data = frame
                break
        
        if not frame_data:
            raise HTTPException(status_code=404, detail=f"Frame {frame_number} nicht gefunden")
        
        image_path = frame_data['image_path']
        
        if not os.path.exists(image_path):
            raise HTTPException(status_code=404, detail=f"Frame-Bild nicht gefunden: {image_path}")
        
        # Lese und sende Bild
        from fastapi.responses import FileResponse
        return FileResponse(
            path=image_path,
            media_type="image/jpeg",
            filename=f"frame_{frame_number:06d}.jpg"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen des Frame-Bildes: {str(e)}")

@router.get("/frames/image/{session_id}/{filter_id}/{frame_number}/original")
async def get_frame_image_original(session_id: str, filter_id: str, frame_number: int):
    """Gibt ein Original-Frame-Bild zurück (volle Auflösung)."""
    try:
        if filter_id not in filter_metrics_collection:
            raise HTTPException(status_code=404, detail=f"Filter {filter_id} nicht gefunden")
        
        metrics = filter_metrics_collection[filter_id]
        if metrics.session_id != session_id:
            raise HTTPException(status_code=404, detail=f"Session {session_id} nicht gefunden")
        
        # Finde Frame-Daten
        frame_data = None
        for frame in metrics.frame_data:
            if frame['frame_number'] == frame_number:
                frame_data = frame
                break
        
        if not frame_data:
            raise HTTPException(status_code=404, detail=f"Frame {frame_number} nicht gefunden")
        
        # Versuche Original-Bild-Pfad
        original_path = frame_data['image_path'].replace('.jpg', '_original.jpg')
        
        if not os.path.exists(original_path):
            # Fallback auf downscaled Version
            original_path = frame_data['image_path']
            if not os.path.exists(original_path):
                raise HTTPException(status_code=404, detail=f"Frame-Bild nicht gefunden: {original_path}")
        
        # Lese und sende Bild
        from fastapi.responses import FileResponse
        return FileResponse(
            path=original_path,
            media_type="image/jpeg",
            filename=f"frame_{frame_number:06d}_original.jpg"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen des Original-Frame-Bildes: {str(e)}")

@router.post("/reset")
async def reset_pipeline():
    """Setzt die Pipeline auf die Standard-Konfiguration zurück."""
    try:
        # Standard-Pipeline erstellen
        default_config = {
            "blocks": [
                {
                    "id": "source_1",
                    "type": "source",
                    "name": "Video Quelle",
                    "description": "Lädt Video von Datei oder Stream",
                    "enabled": True,
                    "position": 0,
                    "config": {
                        "source_type": "file",
                        "source_path": "",
                        "downscale_enabled": False,
                        "downscale_width": 64,
                        "downscale_height": 36
                    }
                },
                {
                    "id": "analysis_limit_1",
                    "type": "analysis_limit",
                    "name": "Analyse-Limit",
                    "description": "Begrenzt die Anzahl verarbeiteter Frames",
                    "enabled": True,
                    "position": 1,
                    "config": {
                        "max_frames": 10000
                    }
                },
                {
                    "id": "downscale_1",
                    "type": "downscale",
                    "name": "Auflösung",
                    "description": "Skaliert Frames auf kleinere Auflösung",
                    "enabled": True,
                    "position": 2,
                    "config": {
                        "target_width": 128,
                        "target_height": 128
                    }
                },
                {
                    "id": "filter_1",
                    "type": "filter",
                    "name": "Triage Filter",
                    "description": "Filtert Frames nach Qualitätskriterien",
                    "enabled": True,
                    "position": 3,
                    "config": {
                        "filters": [],
                        "top_k_enabled": True,
                        "top_k": 100,
                        "skip_triage": False
                    }
                },
                {
                    "id": "ai_1",
                    "type": "ai",
                    "name": "AI-Analyse",
                    "description": "Intelligente Analyse mit neuronalen Netzen",
                    "enabled": True,
                    "position": 4,
                    "config": {
                        "model_type": "shot_boundary",
                        "preprocessor_enabled": True,
                        "batch_size": 8,
                        "threshold": 0.3,
                        "top_k_enabled": True,
                        "top_k": 50
                    }
                },
                {
                    "id": "export_1",
                    "type": "export",
                    "name": "Export",
                    "description": "Konfiguriert Ausgabe und Speicherung",
                    "enabled": True,
                    "position": 5,
                    "config": {
                        "mode": "ui_and_local",
                        "local_directory": "exports",
                        "max_frames_ui": 50,
                        "include_metrics": True,
                        "include_filter_summary": True,
                        "image_format": "jpeg"
                    }
                }
            ],
            "metadata": {
                "version": "2.0",
                "created_at": "2025-01-10T23:43:00Z",
                "updated_at": "2025-01-10T23:43:00Z"
            }
        }
        
        set_pipeline_config(default_config)
        
        return {
            "ok": True,
            "message": "Pipeline auf Standard-Konfiguration zurückgesetzt"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Zurücksetzen der Pipeline: {str(e)}")


@router.get("/export")
async def export_pipeline():
    """Exportiert die aktuelle Pipeline-Konfiguration."""
    try:
        config = get_pipeline_config()
        
        # Konvertiere Block-Objekte zu Dictionaries
        blocks = []
        for block in config['blocks']:
            if hasattr(block, 'to_dict'):
                blocks.append(block.to_dict())
            else:
                blocks.append(block)
        
        export_data = {
            "blocks": blocks,
            "metadata": {
                **config['metadata'],
                "exported_at": "2025-01-10T23:43:00Z",
                "export_version": "2.0"
            }
        }
        
        return {
            "pipeline_config": export_data,
            "json_content": json.dumps(export_data, indent=2, ensure_ascii=False),
            "size_bytes": len(json.dumps(export_data))
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Exportieren der Pipeline: {str(e)}")


@router.post("/import")
async def import_pipeline(pipeline_data: Dict[str, Any]):
    """Importiert eine Pipeline-Konfiguration."""
    try:
        # Validiere Import-Daten
        if 'blocks' not in pipeline_data:
            raise HTTPException(status_code=400, detail="Pipeline-Daten müssen 'blocks' enthalten")
        
        # Validiere Konfiguration
        validation = await validate_pipeline_configuration(PipelineConfigRequest(
            blocks=pipeline_data['blocks'],
            metadata=pipeline_data.get('metadata', {})
        ))
        
        if not validation.valid:
            raise HTTPException(status_code=400, detail=f"Ungültige Pipeline-Konfiguration: {', '.join(validation.errors)}")
        
        # Erstelle neue Konfiguration
        new_config = {
            "blocks": pipeline_data['blocks'],
            "metadata": {
                **pipeline_data.get('metadata', {}),
                "imported_at": "2025-01-10T23:43:00Z",
                "updated_at": "2025-01-10T23:43:00Z"
            }
        }
        
        # Setze Konfiguration
        set_pipeline_config(new_config)
        
        return {
            "ok": True,
            "message": "Pipeline-Konfiguration erfolgreich importiert",
            "warnings": validation.warnings
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Importieren der Pipeline: {str(e)}")


# Pipeline Preset Management Endpoints
@router.post("/presets/save")
async def save_pipeline_preset(request: PipelinePresetRequest):
    """Speichert eine Pipeline-Konfiguration als Preset."""
    try:
        # Validiere Pipeline-Konfiguration
        validation = await validate_pipeline_configuration(PipelineConfigRequest(
            blocks=request.blocks,
            metadata=request.metadata
        ))
        
        if not validation.valid:
            raise HTTPException(status_code=400, detail=f"Ungültige Pipeline-Konfiguration: {', '.join(validation.errors)}")
        
        # Erstelle Preset-Daten
        preset_data = {
            "name": request.name,
            "description": request.description,
            "created_at": datetime.now().isoformat(),
            "version": "2.0",
            "blocks": request.blocks,
            "metadata": {
                **request.metadata,
                "preset_type": "pipeline",
                "created_by": "user"
            }
        }
        
        # Erstelle presets/ Ordner falls nicht vorhanden
        presets_dir = "presets"
        os.makedirs(presets_dir, exist_ok=True)
        
        # Erstelle Dateinamen: wenn vom Client übergeben, diesen verwenden (sanitizen); sonst Name+Timestamp
        if getattr(request, 'filename', None):
            raw = str(request.filename)
            safe = "".join(c for c in raw if c.isalnum() or c in (' ', '-', '_', '.')).rstrip()
            if not safe.lower().endswith('.json'):
                safe += '.json'
            filename = safe.replace(' ', '_')
        else:
            safe_name = "".join(c for c in request.name if c.isalnum() or c in (' ', '-', '_')).rstrip()
            safe_name = safe_name.replace(' ', '_').lower()
            filename = f"{safe_name}_{int(time.time())}.json"
        filepath = os.path.join(presets_dir, filename)
        # Falls Datei existiert, Suffix anhängen
        if os.path.exists(filepath):
            base, ext = os.path.splitext(filename)
            idx = 1
            while os.path.exists(os.path.join(presets_dir, f"{base}_{idx}{ext}")):
                idx += 1
            filename = f"{base}_{idx}{ext}"
            filepath = os.path.join(presets_dir, filename)
        
        # Speichere Preset
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(preset_data, f, indent=2, ensure_ascii=False)
        
        return {
            "ok": True,
            "message": f"Pipeline-Preset '{request.name}' erfolgreich gespeichert",
            "filename": filename,
            "filepath": filepath,
            "warnings": validation.warnings
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Speichern des Presets: {str(e)}")


@router.get("/presets/list")
async def list_pipeline_presets():
    """Listet alle verfügbaren Pipeline-Presets auf."""
    try:
        presets_dir = "presets"
        presets = []
        
        if not os.path.exists(presets_dir):
            return {"presets": []}
        
        # Durchsuche presets/ Ordner nach .json Dateien
        for filename in os.listdir(presets_dir):
            if filename.endswith('.json'):
                filepath = os.path.join(presets_dir, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        preset_data = json.load(f)
                    
                    # Prüfe ob es ein Pipeline-Preset ist
                    if preset_data.get('metadata', {}).get('preset_type') == 'pipeline':
                        presets.append({
                            "filename": filename,
                            "name": preset_data.get('name', 'Unbenannt'),
                            "description": preset_data.get('description', ''),
                            "created_at": preset_data.get('created_at', ''),
                            "version": preset_data.get('version', '1.0'),
                            "block_count": len(preset_data.get('blocks', []))
                        })
                except (json.JSONDecodeError, KeyError) as e:
                    # Überspringe ungültige Dateien
                    continue
        
        # Sortiere nach Erstellungsdatum (neueste zuerst)
        presets.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        
        return {
            "presets": presets,
            "count": len(presets)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Auflisten der Presets: {str(e)}")


@router.post("/presets/load/{preset_name}")
async def load_pipeline_preset(preset_name: str):
    """Lädt ein spezifisches Pipeline-Preset."""
    try:
        presets_dir = "presets"
        filepath = os.path.join(presets_dir, preset_name)
        
        if not os.path.exists(filepath):
            raise HTTPException(status_code=404, detail=f"Preset '{preset_name}' nicht gefunden")
        
        # Lade Preset-Daten
        with open(filepath, 'r', encoding='utf-8') as f:
            preset_data = json.load(f)
        
        # Validiere Preset-Daten
        if 'blocks' not in preset_data:
            raise HTTPException(status_code=400, detail="Preset enthält keine gültigen Pipeline-Blöcke")
        
        # Validiere Pipeline-Konfiguration
        validation = await validate_pipeline_configuration(PipelineConfigRequest(
            blocks=preset_data['blocks'],
            metadata=preset_data.get('metadata', {})
        ))
        
        if not validation.valid:
            raise HTTPException(status_code=400, detail=f"Ungültige Preset-Konfiguration: {', '.join(validation.errors)}")
        
        # Setze Pipeline-Konfiguration
        new_config = {
            "blocks": preset_data['blocks'],
            "metadata": {
                **preset_data.get('metadata', {}),
                "loaded_from_preset": preset_name,
                "loaded_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat()
            }
        }
        
        set_pipeline_config(new_config)
        
        return {
            "ok": True,
            "message": f"Pipeline-Preset '{preset_data.get('name', preset_name)}' erfolgreich geladen",
            "preset_name": preset_data.get('name', preset_name),
            "preset_description": preset_data.get('description', ''),
            "block_count": len(preset_data['blocks']),
            "warnings": validation.warnings
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Laden des Presets: {str(e)}")


@router.delete("/presets/{preset_name}")
async def delete_pipeline_preset(preset_name: str):
    """Löscht ein Pipeline-Preset."""
    try:
        presets_dir = "presets"
        filepath = os.path.join(presets_dir, preset_name)
        
        if not os.path.exists(filepath):
            raise HTTPException(status_code=404, detail=f"Preset '{preset_name}' nicht gefunden")
        
        # Lade Preset-Daten für Bestätigung
        with open(filepath, 'r', encoding='utf-8') as f:
            preset_data = json.load(f)
        
        preset_display_name = preset_data.get('name', preset_name)
        
        # Lösche Datei
        os.remove(filepath)
        
        return {
            "ok": True,
            "message": f"Pipeline-Preset '{preset_display_name}' erfolgreich gelöscht"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Löschen des Presets: {str(e)}")


@router.get("/ai-models")
async def get_ai_models():
    """Gibt alle verfügbaren AI-Modelle zurück."""
    try:
        models_info = get_available_ai_models()
        return {
            "ok": True,
            "models": models_info
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen der AI-Modelle: {str(e)}")


@router.get("/presets/folder")
async def open_presets_folder(path: str | None = None):
    """Öffnet den Presets-Ordner oder selektiert eine Datei im Explorer.
    - Ohne Param: öffnet den Ordner `presets/`.
    - Mit `path`: öffnet den Explorer und selektiert die angegebene Datei.
    """
    try:
        import subprocess
        import platform
        
        presets_dir = os.path.abspath("presets")
        
        # Erstelle Ordner falls nicht vorhanden
        os.makedirs(presets_dir, exist_ok=True)
        
        # Öffne Ordner/Datei je nach Betriebssystem
        system = platform.system()
        target = presets_dir
        select_arg = None
        if path:
            # Nur selektieren, wenn Datei existiert
            abs_path = os.path.abspath(path)
            if os.path.exists(abs_path):
                target = abs_path
                select_arg = "/select,"
        
        if system == "Windows":
            if select_arg:
                subprocess.run(["explorer", f"{select_arg}{target}"], check=True)
            else:
                subprocess.run(["explorer", target], check=True)
        elif system == "Darwin":  # macOS
            if path and os.path.exists(os.path.abspath(path)):
                subprocess.run(["open", "-R", os.path.abspath(path)], check=True)
            else:
                subprocess.run(["open", presets_dir], check=True)
        elif system == "Linux":
            subprocess.run(["xdg-open", presets_dir], check=True)
        else:
            raise Exception(f"Betriebssystem {system} wird nicht unterstützt")
        
        return {
            "ok": True,
            "message": "Explorer geöffnet",
            "path": target
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Öffnen des Presets-Ordners: {str(e)}")


def log_pipeline_configuration_for_start(blocks):
    """
    Loggt die detaillierte Pipeline-Konfiguration beim Pipeline-Start.
    """
    enabled_blocks = [block for block in blocks if block.get('enabled', True)]
    
    if not enabled_blocks:
        logger.warn('PIPELINE_CONFIG', 'Keine aktive Pipeline-Konfiguration gefunden', {})
        return

    logger.info('PIPELINE_CONFIG', 'PIPELINE-START - DETAILLIERTE KONFIGURATION', {})
    
    block_types = []
    active_filters_summary = []
    video_info = None
    analysis_limit = None
    downscale_info = None

    for block in enabled_blocks:
        block_type = block['type']
        block_name = block.get('name', block_type)
        config = block.get('config', {})
        
        if block_type == 'import':
            display_name = 'Import'
            source_type = config.get('source_type', 'file')
            source_path = config.get('source_path', '')
            if source_path:
                video_info = f"📹 Video: {source_path} ({source_type})"
            else:
                video_info = f"📹 Video: Kein Video konfiguriert ({source_type})"
                
        elif block_type == 'filter':
            display_name = 'Triage-Filter'
            filters = config.get('filters', [])
            if filters:
                active_sub_filters = []
                for f in filters:
                    if f.get('enabled', True):
                        filter_name = f.get('name', f.get('type', ''))
                        threshold = f.get('threshold', 'N/A')
                        active_sub_filters.append(f"{filter_name}({threshold})")
                
                if active_sub_filters:
                    active_filters_summary.append(f"🔍 Triage-Filter: {', '.join(active_sub_filters)}")
                else:
                    active_filters_summary.append("🔍 Triage-Filter: Keine Sub-Filter aktiv")
            else:
                active_filters_summary.append("🔍 Triage-Filter: Keine Sub-Filter konfiguriert")
                
        elif block_type == 'ai':
            display_name = 'AI-Analyse'
            model_name = config.get('model_type', 'standard')
            threshold = config.get('threshold', 'N/A')
            batch_size = config.get('batch_size', 1)
            active_filters_summary.append(f"🤖 AI-Filter: {model_name} (Threshold: {threshold}, Batch: {batch_size})")
            
        elif block_type == 'analysis_limit':
            display_name = 'Analysis-Limit'
            max_frames = config.get('max_frames', 10000)
            analysis_limit = f"📊 Analysis-Limit: {max_frames} Frames"
            
        elif block_type == 'downscale':
            display_name = 'Downscale'
            target_width = config.get('target_width', 640)
            target_height = config.get('target_height', 360)
            downscale_info = f"🖼️ Downscale: {target_width}x{target_height}"
            
        elif block_type == 'export':
            display_name = 'Export'
            output_format = config.get('output_format', 'json')
            include_metadata = config.get('include_metadata', True)
            logger.info('PIPELINE_CONFIG', 'Export Konfiguration', {'output_format': output_format, 'include_metadata': include_metadata})
        
        block_types.append(display_name)

    # Pipeline-Ablauf
    pipeline_flow = " → ".join(block_types)
    logger.info('PIPELINE_CONFIG', 'Pipeline-Ablauf', {'flow': pipeline_flow})
    
    # Video-Information
    if video_info:
        logger.info('PIPELINE_CONFIG', 'Video Info', {'video': video_info})
    
    # Analysis-Limit
    if analysis_limit:
        logger.info('PIPELINE_CONFIG', 'Analysis-Limit', {'info': analysis_limit})
    
    # Downscale-Information
    if downscale_info:
        logger.info('PIPELINE_CONFIG', 'Downscale', {'info': downscale_info})
    
    # Aktive Filter
    if active_filters_summary:
        for filter_info in active_filters_summary:
            logger.info('PIPELINE_CONFIG', 'Aktiver Filter', {'info': filter_info})
    else:
        logger.info('PIPELINE_CONFIG', 'Keine spezifischen Filter aktiv', {})
