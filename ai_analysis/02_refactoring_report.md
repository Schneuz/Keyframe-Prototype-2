Titel: Code-Analyse & Refactoring-Empfehlungen
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Konkrete Funde (Pfade/Zeilen), Modernisierung (Py 3.12), Konfig-Zentralisierung, Logging und Fehlerbehandlung.

## Funde und Vorschläge

1) Doppelte Route in `backend/api/blocks.py`
   - Fund: `GET /types` doppelt (Zeilen 146–160, 485–499)
   - Problem: Routing-Kollision, Wartungsaufwand
   - Vorschlag: Entfernen einer Definition; zentrale Konstante der Typen nutzen
   - Impact: M, Aufwand: L

2) Globale `pipeline_config` in `backend/api/blocks.py`
   - Fund: Zeilen ~15–102, globale Konfiguration
   - Problem: Zustand innerhalb API, widersprüchlich zur Core-Pipeline
   - Vorschlag: Core-Pipeline als Single Source, API nur DTO-Set/Get → Service-Schicht
   - Impact: H, Aufwand: M

3) Streaming-/Metriklogik in `backend/api/pipeline.py`
   - Fund: umfangreiche Funktionen `process_video_streaming`, `process_simulation_streaming`, `process_frame_through_blocks`
   - Problem: Vermischung API/Domain; schwer testbar
   - Vorschlag: in `backend/core/pipeline.py` verlagern, API triggert Use-Case
   - Impact: H, Aufwand: M

4) Uneinheitliches Logging
   - Fund: `print(...)` in `backend/api/pipeline.py` gemischt mit `PipelineLogger`
   - Vorschlag: ausschließlich `PipelineLogger` verwenden; strukturierte Kontexte
   - Impact: M, Aufwand: L

5) Validierung verteilt
   - Fund: `backend/api/blocks.validate_pipeline`, `backend/api/pipeline.validate_pipeline_configuration`
   - Vorschlag: zentrale Validierung im Core (DTO→Domain), API nur Adapter
   - Impact: M, Aufwand: M

6) Python-Version und Tooling
   - Fund: `pyproject.toml` `requires-python >=3.11`, Ziel 3.12
   - Vorschlag: anheben auf `>=3.12`; Ruff/Black/isort Konfiguration aufnehmen
   - Impact: L, Aufwand: L

7) Typisierung & Dataclasses
   - Fund: Viele Dict-Konfigurationen (Blocks/Filters)
   - Vorschlag: Pydantic-Modelle im API-layer, Dataclasses im Core
   - Impact: M, Aufwand: M

## Beispiel-Snippets

Zentrale Block-Typen als Konstante (vermeidet Duplikate):
```python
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
```

DTO-Beispiel (API):
```python
class BlockDTO(BaseModel):
    id: str
    type: str
    name: str
    enabled: bool = True
    position: int
    config: Dict[str, Any]
```

## Konfig-Zentralisierung

- `.env` oder YAML für Limits/Defaults: Export-Verzeichnis, Max Frames, Downscale-Defaults.
- Validierung via Pydantic Settings.

## Exceptions-Taxonomie

- `DomainError`, `ConfigurationError`, `ValidationError`, `PipelineStartError`.

## Style-Guide (PEP8 + Tools)

pyproject Ergänzung:
```toml
[tool.black]
line-length = 100

[tool.ruff]
line-length = 100
select = ["E", "F", "W", "I", "UP", "B", "SIM"]
ignore = []

[tool.isort]
profile = "black"
```


