Titel: Modul-Übersicht und Segmentierung
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Identifiziert Hauptmodule, Aufgaben, Risiken und Kopplungen. Legt modular_per_component fest und priorisiert die Bearbeitung.

## Projektmodule (Erkennung aus Struktur)

- backend/api
  - Aufgaben: FastAPI-Routen für Registry, Blocks, Pipeline, Presets
  - Tech-Stack: FastAPI, Pydantic
  - Abhängigkeiten: `backend/core`, `backend/models`, `backend/services`
  - Risiken: Zustandsführung in `blocks.py` (globale `pipeline_config`), doppelte Endpoints (`/types` doppelt definiert), Validierungslogik verteilt

- backend/core
  - Submodule: `blocks/`, `filters/`, `pipeline.py`, `preprocess.py`, `selector.py`, `sources.py`, `triage.py`, `interfaces.py`, `logging_conf.py`
  - Aufgaben: Pipeline-Domain, Block- und Filter-Implementierungen, Orchestrierung
  - Tech-Stack: Python, OpenCV, NumPy
  - Abhängigkeiten: gering auf API, liefert Contracts für API/Services
  - Risiken: Mischformen aus OO und Dict-Konfigs, parallele Konfigurationen, mögliche Duplikate zwischen `backend/api/pipeline.py` und `backend/core/pipeline.py`

- backend/models
  - Aufgaben: ML-Modelle (Shot Boundary, Aesthetic), Registry
  - Tech-Stack: PyTorch
  - Abhängigkeiten: Core (für DTOs später), File-System
  - Risiken: Device/Memory-Handling vereinfachend, Ladevorgang via API steuert Registry direkt

- backend/services
  - Aufgaben: Exporter, Metrics, Session-Management
  - Tech-Stack: Python, psutil
  - Abhängigkeiten: Core, Filesystem
  - Risiken: Nebenläufigkeit/Thread-Safety nicht ersichtlich

- static/frontend
  - Aufgaben: UI (index.html, JS Components `frontend/components/*.js`, CSS)
  - Tech-Stack: Vanilla JS, CSS
  - Abhängigkeiten: API-Endpunkte
  - Risiken: Keine Build-Pipeline; eventuelle Duplizierung von Logik in JS

- config
  - Aufgaben: Presets/Model-Configs (JSON)
  - Risiken: Versionierung, Schema-Validierung

- tests
  - Aufgaben: Unit-/API-/Integrationstests
  - Abhängigkeiten: FastAPI TestClient, Core Pipeline
  - Risiken: Tests referenzieren `backend.core.pipeline.BlockBasedPipeline` → sicherstellen, dass API- und Core-Pipeline konsistent sind

- exports / uploads
  - Artefakte und Eingaben; kein Code

## Abhängigkeitsübersicht (hoch-level)

backend/api → backend/core, backend/models, backend/services
backend/core → OpenCV/NumPy, optionale Modelle
backend/models → Torch
backend/services → Core, Filesystem
static/frontend → backend/api

## Empfehlungen pro Modul

- backend/core: Fokus Architektur/Refactoring (Factory/DI für Blocks), Performance (Streaming, Zero-Copy)
  - Separat optimieren: Ja (Architektur, Performance)

- backend/api: Schnittstellen konsolidieren, Validierung zentralisieren
  - Separat optimieren: Ja (Refactoring, Tests)

- backend/models: Lade-/Speichermanagement schärfen, klare Contracts
  - Separat optimieren: Ja (Architektur, Tests)

- backend/services: Metriken/Exporter kapseln, Thread-sichere Zugriffe
  - Separat optimieren: Ja (Refactoring)

- static/frontend: UI mit klaren DTOs, Fehlerpfade, Statusanzeige
  - Separat optimieren: Ja (Tests, Doku)

- config: Schemas + Versionierung festziehen
  - Separat optimieren: Ja (Tests)

## Entscheidung modular_mode

- Anzahl Dateien > 50, getrennte Domänen, moderate Kopplung → modular_per_component

## Bearbeitungsreihenfolge (empfohlen)

1) backend/core (Architektur/Contracts)
2) backend/api (Schnittstellen & Validierung)
3) backend/models (Lifecycle/Memory)
4) backend/services (Export/Metrics Robustheit)
5) static/frontend (DTOs/Status/Fehler)
6) tests (Lücken schließen)
7) config (Schemas)

## Tabelle (Kurzüberblick)

| Modul | Schwerpunkt | Risiko | Aufwand |
|-------|-------------|--------|---------|
| core | Architektur, Performance | H | H |
| api | Refactoring, Tests | M | M |
| models | Architektur, Tests | M | M |
| services | Refactoring | M | M |
| frontend | Tests, Doku | L | M |
| config | Tests (Schemas) | L | L |


