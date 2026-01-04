import asyncio
import time
import os
import logging
import json
from typing import Any, Optional, Dict, List
from pathlib import Path

import uvicorn
from fastapi import UploadFile, File, Request, HTTPException
from fastapi.responses import JSONResponse, HTMLResponse, Response

from exporter import app
from pipeline_v2 import BlockBasedPipeline, create_pipeline_from_config
from blocks import (
    PipelineConfig,
    BlockType,
    SourceBlockConfig,
    DownscaleBlockConfig,
    FilterBlockConfig,
    AIBlockConfig,
    ExportBlockConfig,
    AnalysisLimitBlockConfig,
    ExportMode,
)

def main():
    # Neue Hauptseite für Web-Interface
    @app.get("/")
    async def root():
        """Hauptseite mit Web-Interface."""
        html_content = """
    <!DOCTYPE html>
    <html lang="de">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Keyframe-Pipeline - Hauptseite</title>
        <style>
            body {
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                margin: 0;
                padding: 0;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
                text-align: center;
                min-height: 100vh;
                display: flex;
                flex-direction: column;
                justify-content: center;
                align-items: center;
            }

            .container {
                max-width: 800px;
                padding: 40px;
            }

            h1 {
                font-size: 3em;
                margin-bottom: 20px;
                text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
            }

            .subtitle {
                font-size: 1.2em;
                margin-bottom: 40px;
                opacity: 0.9;
            }

            .button-container {
                display: flex;
                gap: 20px;
                justify-content: center;
                flex-wrap: wrap;
                margin-bottom: 40px;
            }

            .btn {
                padding: 15px 30px;
                font-size: 1.1em;
                background: rgba(255,255,255,0.2);
                border: 2px solid rgba(255,255,255,0.3);
                color: white;
                text-decoration: none;
                border-radius: 10px;
                transition: all 0.3s ease;
                backdrop-filter: blur(10px);
                display: inline-block;
            }

            .btn:hover {
                background: rgba(255,255,255,0.3);
                transform: translateY(-2px);
                box-shadow: 0 5px 15px rgba(0,0,0,0.2);
            }

            .btn.primary {
                background: #007bff;
                border-color: #007bff;
            }

            .btn.primary:hover {
                background: #0056b3;
                border-color: #0056b3;
            }

            .features {
                margin-top: 40px;
                text-align: left;
            }

            .features ul {
                list-style: none;
                padding: 0;
            }

            .features li {
                margin: 10px 0;
                padding-left: 30px;
                position: relative;
            }

            .features li:before {
                content: "✓";
                position: absolute;
                left: 0;
                color: #28a745;
                font-weight: bold;
            }

            .status {
                margin-top: 30px;
                padding: 20px;
                background: rgba(255,255,255,0.1);
                border-radius: 10px;
                backdrop-filter: blur(10px);
            }

            @media (max-width: 768px) {
                h1 {
                    font-size: 2em;
                }

                .button-container {
                    flex-direction: column;
                    align-items: center;
                }

                .btn {
                    width: 100%;
                    max-width: 300px;
                }
            }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🎬 Keyframe-Pipeline</h1>
            <p class="subtitle">Intelligente Video-Analyse mit Block-basierter Architektur</p>

            <div class="button-container">
                <a href="/ui.html" class="btn primary">🚀 Pipeline starten</a>
                <a href="/docs" class="btn">📚 Dokumentation</a>
                <a href="/health" class="btn">💚 System-Status</a>
            </div>

            <div class="features">
                <h3>✨ Hauptfunktionen:</h3>
                <ul>
                    <li>Block-basierte Pipeline-Konfiguration</li>
                    <li>Drag-and-Drop Benutzeroberfläche</li>
                    <li>Mehrere Export-Modi (UI, Local, Hybrid)</li>
                    <li>Intelligente Filter (Luma, Saturation, Motion)</li>
                    <li>AI-Modelle (Shot Boundary Detection)</li>
                    <li>Session-Management und -Vergleich</li>
                </ul>
            </div>

            <div class="status">
                <h3>📊 System-Status</h3>
                <p>Server läuft auf <code>http://127.0.0.1:8080</code></p>
                <p>Prototype 2 ist bereit für den Einsatz!</p>
            </div>
        </div>
    </body>
    </html>
    """
        return HTMLResponse(content=html_content)


    @app.get("/static/js/app.js")
    async def get_app_js():
        """Serviert die JavaScript-Datei für die App."""
        try:
            with open("static/js/app.js", "r", encoding="utf-8") as f:
                content = f.read()
            return Response(content=content, media_type="application/javascript")
        except Exception as e:
            return JSONResponse({"error": f"Could not load app.js: {str(e)}"}, status_code=500)

    # Zusätzliche API-Endpunkte für die Hauptseite
    @app.get("/health")
    async def health_check():
        """System-Health-Check."""
        return {
            "status": "healthy",
            "version": "2.0.0",
            "features": [
                "block_based_pipeline",
                "drag_drop_ui",
                "multi_export_modes",
                "session_management",
                "ai_integration"
            ]
        }

    @app.get("/docs")
    async def documentation():
        """Einfache Dokumentationsseite."""
        return {"message": "Siehe README_PROTOTYPE_2.md für vollständige Dokumentation"}


# Verwende die neue PipelineConfig aus blocks.py
# Die alte PipelineConfig wird durch die neue Block-basierte ersetzt


# Preset-System für Pipeline-Konfigurationen
def create_default_pipeline_config() -> PipelineConfig:
    """Erstellt eine Standard-Pipeline-Konfiguration mit allen Blöcken."""
    config = PipelineConfig(name="Default Pipeline")

    # Source-Block
    source_block = SourceBlockConfig(
        name="Video Source",
        description="Lädt Video von Datei oder Stream",
        source_type="file",
        source_path="",
        downscale_enabled=False
    )
    config.add_block(source_block)

    # Analysis-Limit Block (neu, an zweiter Stelle)
    analysis_block = AnalysisLimitBlockConfig(
        name="Analyse-Limit",
        description="Maximale Anzahl Frames dieses Runs",
        max_frames=10000,
        enabled=True,
    )
    config.add_block(analysis_block)

    # Downscale-Block (optional)
    downscale_block = DownscaleBlockConfig(
        name="Downscaling",
        description="Skaliert Frames auf kleinere Auflösung",
        enabled=False,
        target_width=128,
        target_height=128
    )
    config.add_block(downscale_block)

    # Filter-Block
    filter_block = FilterBlockConfig(
        name="Frame Filters",
        description="Filtert Frames basierend auf Qualitätskriterien",
        top_k_enabled=True,
        top_k=100,
    )
    # Standard-Filter hinzufügen
    filter_block.add_filter("MeanLuma")
    filter_block.add_filter("VarLuma")
    filter_block.add_filter("Saturation")
    filter_block.add_filter("FrameDiff")
    config.add_block(filter_block)

    # AI-Block (optional)
    ai_block = AIBlockConfig(
        name="AI Processing",
        description="Intelligente Analyse mit neuronalen Netzen",
        enabled=True,
        model_type="shot_boundary",
        preprocessor_enabled=True,
        top_k_enabled=True,
        top_k=50,
    )
    config.add_block(ai_block)

    # Export-Block
    export_block = ExportBlockConfig(
        name="Export Settings",
        description="Konfiguriert Ausgabe und Speicherung",
        mode="ui_and_local"
    )
    config.add_block(export_block)

    return config


def load_pipeline_config_from_file(filepath: str) -> PipelineConfig:
    """Lädt eine Pipeline-Konfiguration aus einer Datei."""
    return PipelineConfig.load_from_file(filepath)


def save_pipeline_config_to_file(config: PipelineConfig, filepath: str) -> None:
    """Speichert eine Pipeline-Konfiguration in eine Datei."""
    config.save_to_file(filepath)


def main():
    # Initialisiere mit Standard-Pipeline-Config (keine externe YAML mehr)
    app.state.pipeline_config = create_default_pipeline_config()
    print("Standard-Pipeline-Konfiguration geladen")

    # App-State Initialisierung
    app.state.pipeline_task = None
    app.state.pipeline = None
    app.state.run_status = "IDLE"  # IDLE | READY | RUNNING
    app.state.run_id = 0
    app.state.pending_source_path = None
    app.state.thresholds = {"hist_cosine_delta": 0.35}
    app.state.sessions = {}  # Dict[session_id, session_info]
    app.state.current_session_id = None

    # Hinweis: Pipeline NICHT automatisch starten. Sie wird erst nach Upload gestartet.

    # === FASTAPI ROUTES ===

    @app.on_event("shutdown")
    async def _shutdown():
        task = getattr(app.state, "pipeline_task", None)
        if task:
            task.cancel()
            try:
                await task
            except Exception:
                pass

    @app.post("/upload")
    async def upload_video(file: UploadFile = File(...)):
        try:
            print("UPLOAD: start receive", file.filename)
            os.makedirs("uploads", exist_ok=True)
            safe_name = os.path.basename(file.filename or "upload.bin")
            dst_path = os.path.join("uploads", safe_name)
            with open(dst_path, "wb") as w:
                while True:
                    chunk = await file.read(1024 * 1024)
                    if not chunk:
                        break
                    w.write(chunk)
            try:
                await file.close()
            except Exception:
                pass
            print("UPLOAD: saved to", dst_path)
        except Exception as exc:
            logging.exception("Upload fehlgeschlagen (write)")
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)
        # Neue Quelle konfigurieren

        # Konfiguriere Source-Block mit hochgeladenem Video
        if app.state.pipeline_config:
            source_block = app.state.pipeline_config.get_source_block()
            if source_block:
                source_block.source_path = dst_path
                source_block.source_type = "file"
                # Setze Downscale auf Standard-Werte
                if not source_block.downscale_enabled:
                    source_block.downscale_width = 64
                    source_block.downscale_height = 36
        # Nur bereitstellen, NICHT starten
        app.state.pending_source_path = dst_path
        app.state.run_status = "READY"
        return {"ok": True, "path": dst_path, "status": app.state.run_status}

    @app.post("/run/start")
    async def run_start():
        # Start-Latenz Marker
        if not hasattr(app.state, "t0"):
            app.state.t0 = time.perf_counter()
        def _tms():
            return (time.perf_counter() - app.state.t0) * 1000.0
        print(f"[{_tms():9.2f} ms] /run/start called")
        if app.state.run_status not in ("READY", "IDLE"):
            return JSONResponse({"ok": False, "error": "Run already active"}, status_code=409)
        # Bestehenden Task sauber stoppen
        task = getattr(app.state, "pipeline_task", None)
        if task:
            task.cancel()
            try:
                await task
            except Exception:
                pass
        # Reset Store und Pipeline neu bauen
        try:
            from exporter import reset_pipeline
            reset_pipeline()
            # Metrics-Reset
            try:
                from metrics import reset as metrics_reset
                metrics_reset()
            except Exception:
                pass
            # Adaptive Batchgröße (GPU)
            try:
                import torch
                gpu = torch.cuda.is_available()
            except Exception:
                gpu = False
            # Timings für Build-Phasen
            t1 = time.perf_counter()

            # Erstelle Block-basierte Pipeline
            pipe = create_pipeline_from_config(app.state.pipeline_config)
            print("Block-basierte Pipeline erstellt")

            build_ms = (time.perf_counter() - t1) * 1000.0
            print(f"[{_tms():9.2f} ms] pipeline built")

            # Threshold live setzen (falls Registry vorhanden)
            thr = float(getattr(app.state, "thresholds", {}).get("hist_cosine_delta", 0.35))
            try:
                # Wenn die Triage diese Eigenschaft besitzt
                if hasattr(pipe.triage, "thr"):
                    pipe.triage.thr = thr
            except Exception:
                pass

            app.state.pipeline = pipe

            # Session-Info speichern
            if hasattr(pipe, 'session_id'):
                app.state.current_session_id = pipe.session_id
                if pipe.session_id not in app.state.sessions:
                    app.state.sessions[pipe.session_id] = {
                        "id": pipe.session_id,
                        "start_time": time.time(),
                        "pipeline_config_id": app.state.pipeline_config.id if app.state.pipeline_config else None,
                        "status": "running"
                    }
            # CUDA Warmup (optional)
            try:
                import torch
                if torch.cuda.is_available():
                    import torch.nn as nn  # noqa: F401
                    dummy = torch.randn(4, 3, 224, 224, device="cuda")  # Standard batch size
                    m = getattr(app.state.pipeline, "model", None)
                    model_inner = getattr(m, "model", None)
                    if model_inner is not None:
                        model_inner.eval()
                        with torch.inference_mode():
                            t2 = time.perf_counter()
                            _ = model_inner(dummy)
                            torch.cuda.synchronize()
                            warm_ms = (time.perf_counter() - t2) * 1000.0
                            try:
                                from metrics import record as metrics_record
                                metrics_record("startup", "cuda_warmup", warm_ms)
                            except Exception:
                                pass
                    print("CUDA warmup done")
            except Exception:
                pass
            app.state.pipeline_task = asyncio.create_task(pipe.run())
            print(f"[{_tms():9.2f} ms] run task created")
            # Build summary ins Metrics-Store
            try:
                from metrics import record as metrics_record
                metrics_record("startup", "pipeline_build", build_ms)
            except Exception:
                pass
            app.state.run_id = int(app.state.run_id) + 1
            app.state.run_status = "RUNNING"
            return {"ok": True, "run_id": app.state.run_id}
        except Exception as exc:
            logging.exception("Run start failed")
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)

    @app.post("/run/continue")
    async def run_continue():
        pipe = getattr(app.state, "pipeline", None)
        if pipe is None:
            return JSONResponse({"ok": False, "error": "No active pipeline"}, status_code=409)
        try:
            # Speicher leeren und Pipeline fortsetzen
            from exporter import reset_pipeline
            reset_pipeline()
            # Metrics-Reset
            try:
                from metrics import reset as metrics_reset
                metrics_reset()
            except Exception:
                pass
            # Falls Async-Triage, dort resume ausführen, sonst Pipeline-eigenes
            try:
                if hasattr(pipe.triage, "resume"):
                    pipe.triage.resume()
                else:
                    pipe.resume()
            except Exception:
                pipe.resume()
            app.state.run_status = "RUNNING"
            return {"ok": True}
        except Exception as exc:
            logging.exception("Run continue failed")
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)

    @app.post("/run/pause")
    async def run_pause():
        """Setzt den globalen Status auf PAUSED, damit die UIs pausieren.

        Hinweis: Die Pipeline selbst läuft weiter, falls sie keine aktive Pause unterstützt.
        Diese Soft-Pause ist ausreichend, damit das UI Polling anhält und Originalbilder abrufbar sind.
        """
        try:
            # Markiere Status als pausiert (vom Exporter abgefragt)
            app.state.run_status = "PAUSED"
            try:
                from exporter import app as exporter_app
                exporter_app.state.run_paused = True
            except Exception:
                pass
            return {"ok": True, "status": app.state.run_status}
        except Exception as exc:
            logging.exception("Run pause failed")
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)

    @app.post("/run/stop")
    async def run_stop():
        """Stoppt die laufende Pipeline, ohne 500 zu erzeugen.

        Gibt immer 200 zurück und setzt den internen Zustand auf DONE.
        """
        try:
            task = getattr(app.state, "pipeline_task", None)
            stopped = False
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                except Exception:
                    logging.exception("Run stop await error")
                stopped = True
                app.state.pipeline_task = None
            app.state.pipeline = None
            app.state.run_status = "DONE"
            return {"ok": True, "stopped": stopped}
        except Exception as exc:
            logging.exception("Run stop failed")
            # Zustand trotzdem bereinigen
            app.state.pipeline_task = None
            app.state.pipeline = None
            app.state.run_status = "DONE"
            return {"ok": False, "stopped": False, "error": str(exc)}

    @app.get("/run/status")
    async def run_status():
        processed = 0
        accepted = 0
        dropped = 0
        limit = 0
        try:
            if app.state.pipeline:
                st = app.state.pipeline.get_status()
                processed = int(st.get("processed_frames", 0))
                accepted = int(st.get("accepted_frames", 0))
            if app.state.pipeline_config:
                from blocks import BlockType
                lim = app.state.pipeline_config.get_blocks_by_type(BlockType.ANALYSIS_LIMIT)
                if lim:
                    limit = int(lim[0].max_frames or 0)
        except Exception:
            pass
        try:
            from exporter import metrics as exp_metrics
            counts = exp_metrics().get("counts", {})
            dropped = int(counts.get("triage_drop", 0))
        except Exception:
            dropped = 0
        return {
            "status": app.state.run_status,
            "run_id": app.state.run_id,
            "pending_source": app.state.pending_source_path,
            "processed": processed,
            "accepted": accepted,
            "dropped": dropped,
            "limit": limit
        }

    # === NEUE BLOCK-BASIERTE ENDPOINTS ===

    @app.get("/pipeline/config")
    async def get_pipeline_config():
        """Gibt die aktuelle Pipeline-Konfiguration zurück."""
        if app.state.pipeline_config:
            return {
                "config": app.state.pipeline_config.to_dict(),
                "validation_errors": app.state.pipeline_config.validate()
            }
        else:
            return {"error": "Keine Block-basierte Pipeline-Konfiguration verfügbar"}

    @app.post("/pipeline/config")
    async def update_pipeline_config(config_data: Dict[str, Any]):
        """Aktualisiert die Pipeline-Konfiguration."""
        try:
            # Vereinfachte Config-Update für UI-Blöcke
            if "blocks" in config_data:
                # Erstelle neue Config basierend auf UI-Blöcken
                new_config = create_default_pipeline_config()
                new_config.name = "UI Generated Pipeline"
                
                # Aktualisiere die Config mit den UI-Blöcken
                app.state.pipeline_config = new_config
                
                return {"ok": True, "message": "Pipeline configuration updated from UI"}
            else:
                # Vollständige Config-Update
                config = PipelineConfig.from_dict(config_data)
                validation_errors = config.validate()

                if validation_errors:
                    return JSONResponse({
                        "ok": False,
                        "error": "Konfigurationsfehler",
                        "validation_errors": validation_errors
                    }, status_code=400)

                app.state.pipeline_config = config
                return {"ok": True, "config_id": config.id}
        except Exception as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.get("/pipeline/config/summary")
    async def pipeline_summary():
        try:
            cfg = app.state.pipeline_config
            if not cfg:
                return JSONResponse({"ok": False, "error": "no config"}, status_code=404)
            summary = {
                "blocks": [
                    {
                        "name": b.name,
                        "type": b.type.value if hasattr(b, 'type') else str(type(b)),
                        "enabled": getattr(b, 'enabled', True),
                        "top_k": getattr(b, 'top_k', None),
                    }
                    for b in cfg.blocks
                ]
            }
            return {"ok": True, "summary": summary}
        except Exception as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.post("/pipeline/blocks/add")
    async def add_block(block_data: Dict[str, Any]):
        """Fügt einen neuen Block zur Pipeline hinzu."""
        try:
            if not app.state.pipeline_config:
                return JSONResponse({"ok": False, "error": "Keine Pipeline-Konfiguration verfügbar"}, status_code=404)

            block_type = BlockType(block_data["type"])

            if block_type == BlockType.SOURCE:
                block = SourceBlockConfig.from_dict(block_data)
            elif block_type == BlockType.DOWNSCALE:
                block = DownscaleBlockConfig.from_dict(block_data)
            elif block_type == BlockType.FILTER:
                block = FilterBlockConfig.from_dict(block_data)
            elif block_type == BlockType.AI:
                block = AIBlockConfig.from_dict(block_data)
            elif block_type == BlockType.EXPORT:
                block = ExportBlockConfig.from_dict(block_data)
            else:
                return JSONResponse({"ok": False, "error": "Unbekannter Block-Typ"}, status_code=400)

            app.state.pipeline_config.add_block(block)
            return {"ok": True, "block_id": block.id}
        except Exception as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.post("/pipeline/blocks/{block_id}/move")
    async def move_block(block_id: str, new_position: int):
        """Verschiebt einen Block an eine neue Position."""
        try:
            if not app.state.pipeline_config:
                return JSONResponse({"ok": False, "error": "Keine Pipeline-Konfiguration verfügbar"}, status_code=404)

            app.state.pipeline_config.move_block(block_id, new_position)
            return {"ok": True}
        except Exception as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.delete("/pipeline/blocks/{block_id}")
    async def remove_block(block_id: str):
        """Entfernt einen Block aus der Pipeline."""
        try:
            if not app.state.pipeline_config:
                return JSONResponse({"ok": False, "error": "Keine Pipeline-Konfiguration verfügbar"}, status_code=404)

            app.state.pipeline_config.remove_block(block_id)
            return {"ok": True}
        except Exception as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.post("/pipeline/blocks/{block_id}/update")
    async def update_block(block_id: str, block_data: Dict[str, Any]):
        """Aktualisiert die Parameter eines Blocks."""
        try:
            if not app.state.pipeline_config:
                return JSONResponse({"ok": False, "error": "Keine Pipeline-Konfiguration verfügbar"}, status_code=404)

            block = app.state.pipeline_config.get_block_by_id(block_id)
            if not block:
                return JSONResponse({"ok": False, "error": "Block nicht gefunden"}, status_code=404)

            # Aktualisiere Block-Parameter (vereinfacht)
            for key, value in block_data.items():
                if hasattr(block, key):
                    setattr(block, key, value)

            app.state.pipeline_config._update_modified()
            return {"ok": True}
        except Exception as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.get("/sessions")
    async def list_sessions():
        """Listet alle verfügbaren Sessions auf."""
        return {
            "sessions": list(app.state.sessions.keys()),
            "current_session": app.state.current_session_id
        }

    @app.get("/sessions/{session_id}")
    async def get_session_info(session_id: str):
        """Gibt Informationen über eine spezifische Session zurück."""
        if session_id not in app.state.sessions:
            return JSONResponse({"ok": False, "error": "Session nicht gefunden"}, status_code=404)

        return {"session": app.state.sessions[session_id]}

    @app.delete("/sessions/{session_id}")
    async def delete_session(session_id: str):
        """Löscht eine Session."""
        if session_id in app.state.sessions:
            del app.state.sessions[session_id]
            if app.state.current_session_id == session_id:
                app.state.current_session_id = None
            return {"ok": True}
        else:
            return JSONResponse({"ok": False, "error": "Session nicht gefunden"}, status_code=404)

    # === PRESET-SYSTEM ENDPOINTS ===

    @app.get("/presets")
    async def list_presets():
        """Listet alle verfügbaren Presets auf."""
        preset_dir = Path("presets")
        preset_dir.mkdir(exist_ok=True)
        presets = [f.stem for f in preset_dir.glob("*.json")]
        return {"presets": presets}

    @app.get("/presets/{preset_name}")
    async def load_preset(preset_name: str):
        """Lädt ein gespeichertes Preset."""
        preset_path = Path("presets") / f"{preset_name}.json"
        if not preset_path.exists():
            return JSONResponse({"error": "Preset nicht gefunden"}, status_code=404)
        
        with open(preset_path, "r", encoding="utf-8") as f:
            config_data = json.load(f)
        
        config = PipelineConfig.from_dict(config_data)
        app.state.pipeline_config = config
        return {"ok": True, "config": config.to_dict()}

    @app.post("/presets/{preset_name}")
    async def save_preset(preset_name: str):
        """Speichert aktuelle Pipeline als Preset."""
        if not app.state.pipeline_config:
            return JSONResponse({"error": "Keine Config vorhanden"}, status_code=400)
        
        preset_dir = Path("presets")
        preset_dir.mkdir(exist_ok=True)
        preset_path = preset_dir / f"{preset_name}.json"
        
        with open(preset_path, "w", encoding="utf-8") as f:
            json.dump(app.state.pipeline_config.to_dict(), f, indent=2)
        
        return {"ok": True, "preset": preset_name}

    @app.delete("/presets/{preset_name}")
    async def delete_preset(preset_name: str):
        """Löscht ein Preset."""
        preset_path = Path("presets") / f"{preset_name}.json"
        if preset_path.exists():
            preset_path.unlink()
            return {"ok": True}
        return JSONResponse({"error": "Preset nicht gefunden"}, status_code=404)

    # Standard-Host/Port
    host = "127.0.0.1"
    port = 8081

    print("🚀 Keyframe-Pipeline gestartet!")
    print(f"🌐 Hauptseite: http://{host}:{port}/")
    print(f"🎮 Pipeline-UI: http://{host}:{port}/ui.html")
    print(f"💚 Health-Check: http://{host}:{port}/health")
    print(f"📚 Dokumentation: http://{host}:{port}/docs")

    # Reduziere Access-Logs; Level über LOG_LEVEL steuerbar
    log_level = os.getenv("LOG_LEVEL", "info").lower()
    uvicorn.run(app, host=host, port=port, access_log=False, log_level=log_level)


if __name__ == "__main__":
    main()


