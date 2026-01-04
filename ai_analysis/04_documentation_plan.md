Titel: Dokumentations-Blueprint
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Struktur und Inhalte für README, ARCHITECTURE, API, TESTING, CONFIG, CONTRIBUTING. Dient als Vorlage für Phase 8.

## Struktur

- README.md
  - Ziel, Quickstart, How to Run, UI-Hinweise, Links zu Detail-Dokus
- ARCHITECTURE.md
  - Layers, Verzeichnisstruktur, Datenflüsse, DI/Factory, Events
- API.md
  - Routen-Referenz (Registry, Blocks, Pipeline, Presets), Beispiele
- TESTING.md
  - Testbefehle, Konventionen, Mocks/Fixtures, Coverage
- CONFIG.md
  - Presets, Modelle, .env/YAML, Defaultwerte, Schemas
- CONTRIBUTING.md
  - Branching, Code-Style, Commit-Messages, PR-Checkliste

## Navigationsindex (README)

- Installation (Python 3.12, venv, requirements)
- Start (uvicorn, Endpunkte, UI)
- Presets laden/speichern
- Pipeline starten/Status prüfen
- Export nutzen

## Geplante Diagramme

- ASCII: Schichten & Datenfluss (siehe Snapshot)
- PlantUML (optional): Sequenzdiagramm Upload→Start→Export

## API-Beispiele (Kurzform)

- GET `/api/registry/status`
- POST `/api/pipeline/config` mit JSON-Beispiel
- POST `/api/pipeline/start` → session_id, Status abrufen

## Konventionen

- Benennung: snake_case für Python, camelCase für JSON-Keys vermeiden → konsistente snake_case
- Logs: PipelineLogger, Level/Context Pflicht
- Errors: HTTP 4xx für Clientfehler, 5xx für Server; Domain-Exceptions mappen


