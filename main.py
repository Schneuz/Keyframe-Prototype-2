"""
Haupt-Anwendung für die modulare Keyframe-Pipeline.

Diese Datei integriert alle neuen API-Endpoints und Komponenten
in eine einheitliche FastAPI-Anwendung.
"""

import asyncio
import logging
import json
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from contextlib import asynccontextmanager

# Importiere alle API-Module
from backend.api import registry, blocks, presets, pipeline

# Importiere Filter und Modelle für automatische Registrierung
from backend.core.filters import luma, saturation, blur, motion, pattern
from backend.models import sbd, aesthetic

# Importiere Session-Manager
from backend.services.session_manager import cleanup_old_sessions_on_startup, session_manager

# Konfiguriere Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan-Manager für die FastAPI-Anwendung."""
    # Startup
    logger.info("Starte Keyframe Pipeline v2.0...")
    
    # Erstelle notwendige Verzeichnisse
    Path("config/presets").mkdir(parents=True, exist_ok=True)
    Path("config/models").mkdir(parents=True, exist_ok=True)
    Path("exports").mkdir(parents=True, exist_ok=True)
    Path("uploads").mkdir(parents=True, exist_ok=True)
    
    # Initialisiere Filter-Registry
    from backend.core.filters.registry import registry as filter_registry
    filter_registry.auto_discover_filters()
    logger.info(f"Filter-Registry initialisiert: {len(filter_registry.get_all_filters())} Filter geladen")
    
    # Initialisiere Modell-Registry
    from backend.models.registry import registry as model_registry
    logger.info(f"Modell-Registry initialisiert: {len(model_registry.get_all_models())} Modelle geladen")
    
    # Führe Session-Cleanup durch
    cleanup_old_sessions_on_startup()
    
    # Lade und zeige aktuelle Pipeline-Konfiguration
    try:
        from backend.api.pipeline import get_pipeline_config
        config = get_pipeline_config()
        if config and config.get('blocks'):
            enabled_blocks = [block for block in config['blocks'] if block.get('enabled', True)]
            block_types = []
            for block in enabled_blocks:
                if block['type'] == 'import':
                    block_types.append('Import')
                elif block['type'] == 'filter':
                    block_types.append('Triage-Filter')
                elif block['type'] == 'ai':
                    block_types.append('AI-Analyse')
                elif block['type'] == 'analysis_limit':
                    block_types.append('Analysis-Limit')
                elif block['type'] == 'downscale':
                    block_types.append('Downscale')
                elif block['type'] == 'export':
                    block_types.append('Export')
                else:
                    block_types.append(block['type'])
            
            pipeline_flow = ' → '.join(block_types)
            logger.info(f"🔧 Aktive Pipeline-Konfiguration: {pipeline_flow}")
            
            # Zeige aktive Filter
            active_filters = []
            for block in enabled_blocks:
                if block['type'] == 'filter' and block.get('config', {}).get('filters'):
                    enabled_filters = [f for f in block['config']['filters'] if f.get('enabled', True)]
                    if enabled_filters:
                        filter_names = [f.get('name', f.get('type', 'Unknown')) for f in enabled_filters]
                        active_filters.extend(filter_names)
                elif block['type'] == 'ai':
                    model_type = block.get('config', {}).get('model_type', 'Standard')
                    active_filters.append(f"AI-Filter ({model_type})")
            
            if active_filters:
                logger.info(f"🎯 Aktive Filter: {', '.join(active_filters)}")
            else:
                logger.info("🎯 Keine aktiven Filter konfiguriert")
        else:
            logger.info("🔧 Keine Pipeline-Konfiguration gefunden")
    except Exception as e:
        logger.warning(f"Konnte Pipeline-Konfiguration nicht laden: {e}")
    
    logger.info("Anwendung erfolgreich gestartet")
    
    yield
    
    # Shutdown
    logger.info("Shutdown der Anwendung...")


# Erstelle FastAPI-App
app = FastAPI(
    title="Keyframe Pipeline v2.0",
    description="Modulare Video-Analyse mit intuitiver Konfiguration",
    version="2.0.0",
    lifespan=lifespan
)

# Mounte statische Dateien
app.mount("/static", StaticFiles(directory="static"), name="static")

# Registriere API-Router
app.include_router(registry.router)
app.include_router(blocks.router)
app.include_router(presets.router)
app.include_router(pipeline.router)


@app.get("/", response_class=HTMLResponse)
async def root():
    """Haupt-Route - gibt die HTML-Anwendung zurück."""
    try:
        html_file = Path("static/index.html")
        if html_file.exists():
            return HTMLResponse(content=html_file.read_text(encoding='utf-8'))
        else:
            return HTMLResponse(content="""
                <html>
                    <head><title>Keyframe Pipeline</title></head>
                    <body>
                        <h1>Keyframe Pipeline v2.0</h1>
                        <p>Die Anwendung wird geladen...</p>
                        <p>Falls diese Seite länger angezeigt wird, überprüfen Sie die Logs.</p>
                    </body>
                </html>
            """)
    except Exception as e:
        logger.error(f"Fehler beim Laden der Hauptseite: {e}")
        raise HTTPException(status_code=500, detail="Fehler beim Laden der Anwendung")


@app.get("/health")
async def health_check():
    """Health-Check-Endpoint."""
    try:
        from backend.core.filters.registry import registry as filter_registry
        from backend.models.registry import registry as model_registry
        
        return {
            "status": "healthy",
            "version": "2.0.0",
            "components": {
                "filters": len(filter_registry.get_all_filters()),
                "models": len(model_registry.get_all_models()),
                "presets": len(list(Path("config/presets").glob("*.json")))
            }
        }
    except Exception as e:
        logger.error(f"Health-Check fehlgeschlagen: {e}")
        raise HTTPException(status_code=500, detail="Health-Check fehlgeschlagen")


# Legacy-Endpoints für Kompatibilität
@app.get("/api/status")
async def legacy_status():
    """Legacy-Status-Endpoint für Kompatibilität."""
    return await health_check()


@app.post("/api/pipeline/start")
async def start_pipeline():
    """Startet die Pipeline (Placeholder-Implementierung)."""
    # In einer vollständigen Implementierung würde hier die Pipeline gestartet
    logger.info("Pipeline-Start angefordert")
    return {"ok": True, "message": "Pipeline gestartet (Demo-Modus)"}


@app.post("/api/pipeline/stop")
async def stop_pipeline():
    """Stoppt die Pipeline (Placeholder-Implementierung)."""
    # In einer vollständigen Implementierung würde hier die Pipeline gestoppt
    logger.info("Pipeline-Stop angefordert")
    return {"ok": True, "message": "Pipeline gestoppt (Demo-Modus)"}


@app.post("/api/sessions/cleanup")
async def cleanup_sessions(keep_latest: int = 1):
    """Löscht alte Sessions und behält optional nur die neuesten.
    Standard: Behalte die neueste Session und lösche alle anderen.
    """
    import shutil
    from pathlib import Path
    try:
        sessions = session_manager.get_all_sessions()
        deleted = []
        # Behalte die neuesten 'keep_latest' Sessions, lösche den Rest
        for session in sessions[keep_latest:]:
            session_path = Path(session['path'])
            if session_path.exists():
                shutil.rmtree(session_path, ignore_errors=True)
                deleted.append(session['id'])
        return {"ok": True, "deleted": deleted, "kept": [s['id'] for s in sessions[:keep_latest]]}
    except Exception as e:
        logger.error(f"Fehler beim Session-Cleanup: {e}")
        raise HTTPException(status_code=500, detail=f"Fehler beim Session-Cleanup: {str(e)}")


@app.get("/api/export/results")
async def export_results():
    """DEPRECATED: Nicht mehr verwendet. Bitte /api/export/selected-frames nutzen."""
    raise HTTPException(status_code=410, detail="Endpoint entfernt. Bitte /api/export/selected-frames verwenden.")


@app.post("/api/export/selected-frames")
async def export_selected_frames(export_data: dict):
    """Exportiert ausgewählte Frames als ZIP-Datei."""
    import zipfile
    import tempfile
    import os
    from pathlib import Path
    
    try:
        logger.info("Selektiver Frame-Export angefordert")
        
        # Erstelle temporäres ZIP-Archiv
        with tempfile.NamedTemporaryFile(delete=False, suffix='.zip') as temp_zip:
            temp_zip_path = temp_zip.name
        
        # Erstelle ZIP-Archiv
        with zipfile.ZipFile(temp_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            exported_count = 0
            
            # Verarbeite ausgewählte Frames
            for frame_info in export_data.get('frames', []):
                session_id = frame_info.get('sessionId')
                filter_id = frame_info.get('filterId')
                frame_number = frame_info.get('frameNumber')
                category = frame_info.get('category', 'unknown')
                
                # Suche nach Original-Frame-Bild
                frame_paths = [
                    f"exports/session_{session_id}/frames/{filter_id}/frame_{frame_number:06d}.jpg",
                    f"exports/session_{session_id}/frames/{filter_id}/frame_{frame_number:06d}_original.jpg"
                ]
                
                for frame_path in frame_paths:
                    if os.path.exists(frame_path):
                        # Füge Frame zur ZIP hinzu
                        arcname = f"frames/{category}/{filter_id}/frame_{frame_number:06d}.jpg"
                        zipf.write(frame_path, arcname)
                        exported_count += 1
                        logger.info(f"Frame hinzugefügt: {arcname}")
                        break
            
            # Füge auch Metadaten hinzu
            metadata = {
                "export_timestamp": datetime.now().isoformat(),
                "total_frames": exported_count,
                "categories": list(set(f.get('category', 'unknown') for f in export_data.get('frames', []))),
                "filters": list(set(f.get('filterName', 'unknown') for f in export_data.get('frames', [])))
            }
            
            zipf.writestr("export_metadata.json", json.dumps(metadata, indent=2))
        
        # Lese ZIP-Datei
        with open(temp_zip_path, 'rb') as f:
            zip_content = f.read()
        
        # Lösche temporäre Datei
        os.unlink(temp_zip_path)
        
        # Erstelle Response
        from fastapi.responses import Response
        return Response(
            content=zip_content,
            media_type="application/zip",
            headers={
                "Content-Disposition": f"attachment; filename=selected_frames_{datetime.now().strftime('%Y-%m-%d_%H-%M')}.zip"
            }
        )
        
    except Exception as e:
        logger.error(f"Fehler beim selektiven Export: {e}")
        raise HTTPException(status_code=500, detail=f"Selektiver Export-Fehler: {str(e)}")


# Fehlerbehandlung
@app.exception_handler(404)
async def not_found_handler(request, exc):
    """Behandelt 404-Fehler."""
    from fastapi.responses import JSONResponse
    return JSONResponse(
        status_code=404,
        content={"error": "Endpoint nicht gefunden", "path": str(request.url)}
    )


@app.exception_handler(500)
async def internal_error_handler(request, exc):
    """Behandelt 500-Fehler."""
    from fastapi.responses import JSONResponse
    logger.error(f"Interner Server-Fehler: {exc}")
    return JSONResponse(
        status_code=500,
        content={"error": "Interner Server-Fehler", "message": "Bitte versuchen Sie es später erneut"}
    )


if __name__ == "__main__":
    import uvicorn
    import logging
    
    # Reduziere WatchFiles Logging
    logging.getLogger("watchfiles").setLevel(logging.WARNING)
    
    # Konfiguration für Entwicklung
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,  # Port 8000 - nach Neustart wieder frei
        reload=False,  # WatchFiles komplett deaktiviert
        log_level="info"
    )
