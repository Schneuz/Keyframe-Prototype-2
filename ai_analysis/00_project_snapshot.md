Titel: Projekt-Snapshot
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Überblick über Zweck, Nutzer, Datenquellen, Funktionen, Tech-Stack, Architektur und bekannte Baustellen.

## Projektzusammenfassung

- Zweck: Modulare Video-Analyse-Pipeline zur Extraktion/Filterung von Keyframes mit UI.
- Nutzer: Video-Analysten, ML/Research, Creator (Sichtung/Export guter Frames).
- Datenquellen: Datei-Uploads (`uploads/`), optional Streams, Presets (`config/presets`).
- Hauptfunktionen: Pipeline-Bau (Blocks), Filter/AI-Analyse, Presets, Export, Metriken.

## Tech-Stack

- Python 3.12 Ziel (Projekt: pyproject >=3.11, requirements Python 3.12-kompatibel)
- FastAPI, Uvicorn, Pydantic
- OpenCV, NumPy, Pillow
- PyTorch (Modelle: `backend/models`)
- psutil, structlog-ähnliches Logging (`backend/core/logging_conf.py`)
- Frontend: statisches `static/index.html` mit JS-Komponenten unter `static/frontend/`

## Architektur (ASCII)

```
[UI static/index.html]
    ↓ HTTP (REST)
[FastAPI app (main.py)] -- mounts --> /static
    ├── backend/api/registry.py  (Filter/Model Registry)
    ├── backend/api/blocks.py    (Block Mgmt + in-memory pipeline_config)
    ├── backend/api/pipeline.py  (Konfig, Upload, Start/Status, Presets alt)
    └── backend/api/presets.py   (Konfig-Presets unter config/presets)
            ↓
        [backend/core]
            ├── filters/ (Registry, luma/blur/...)
            ├── blocks/  (base, triage, batch_analyzer)
            ├── pipeline.py (BlockBasedPipeline – Tests referenzieren)
            └── logging_conf.py (PipelineLogger)
            ↓
        [backend/models] (registry, sbd, aesthetic; torch)
        [backend/services] (exporter, metrics, session_manager)
        [config/*, uploads/*, exports/*]
```

## Bekannte Punkte/ToDos (aus Codehinweisen)

- Doppelte Definition `GET /api/blocks/types` in `backend/api/blocks.py` (Zeilen ~146–160 und ~485–499) → Konsolidieren. Impact M, Aufwand L.
- Globale `pipeline_config` in `backend/api/blocks.py` als Single-Source-of-Truth vs. `backend/core/pipeline.py` (BlockBasedPipeline in Tests) → Architektur klären. Impact H, Aufwand M.
- `backend/api/pipeline.py` enthält Streaming- und Metrik-Logik parallel zu Core → Verantwortlichkeiten trennen. Impact H, Aufwand M.
- Logging uneinheitlich (print vs. `PipelineLogger`) → vereinheitlichen. Impact M, Aufwand M.
- Validierung mehrfach verteilt (`api/blocks.validate`, `api/pipeline.validate`) → zentralisieren. Impact M, Aufwand M.
- pyproject `requires-python >=3.11`, Ziel 3.12 → anpassen. Impact L, Aufwand L.

## Optimierungsziele

- Modularität: Core als alleinige Pipeline-Engine (Plugin-Architektur), API dünn.
- Realtime: Streaming mit Backpressure, Async Queues, Top-K Gate.
- Wartbarkeit: DTOs/Contracts, Konfig zentral, Logging/Errors standardisiert.
- Testbarkeit: Eindeutige Schichten, Mocks/Fixtures, Property-based für Filter.


