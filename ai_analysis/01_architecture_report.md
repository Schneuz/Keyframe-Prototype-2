Titel: Architektur-Analyse und Zielbild
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Bewertung der Schichtung, Kopplungen und Schnittstellen. Vorschlag einer cleanen Plugin-Architektur mit eindeutigen Contracts und Startup-Bootstrap.

## Layers & Modularität

- UI: `static/index.html`, `static/frontend/*` (rein clientseitig)
- API: `backend/api/*` (FastAPI-Router: registry, blocks, pipeline, presets)
- Core/Domain: `backend/core/*` (filters, blocks, pipeline, logging)
- Models: `backend/models/*` (torch-basierte Modelle, Registry)
- Services: `backend/services/*` (exporter, metrics, session)
- Tests: `tests/*`

Beobachtung: Die Pipeline-Logik ist teils in `backend/api/pipeline.py` (Streaming, Metriken) und teils als Core (`backend/core/pipeline.py`) vorhanden. `backend/api/blocks.py` verwaltet `pipeline_config` als globalen Zustand.

## Kopplung/Kohäsion

- Enge Kopplung API↔Core durch direkte Dict-Konfigurationen. Kohäsion in Core-Blöcken gut, aber doppelte Verantwortlichkeiten in API (`validate`, Streaming) erkennbar.
- Doppelte Route in `backend/api/blocks.py` (`GET /types` zweifach) → Routing-Konfliktpotenzial.

Konkrete Fundstellen:
- `backend/api/blocks.py` Zeilen 146–160 und 485–499: identische `get_block_types`-Definition.
- `backend/api/pipeline.py` enthält ausführliche Streaming-/Metrikfunktionen, die in Core beheimatet sein sollten.

## Zielbild: Plugin-/Hexagonal-Architektur

Empfohlene Zielstruktur:

```
backend/
  api/
    routers/
      blocks.py
      pipeline.py
      registry.py
      presets.py
    dto/
      pipeline.py  # Request/Response Schemas (Pydantic)
  core/
    domain/
      pipeline.py        # Orchestrator (rein)
      contracts.py       # DTOs/Interfaces für Blocks/Filters
    blocks/
      base.py
      triage.py
    filters/
      registry.py
      *.py
    logging/
      logger.py
  models/
    registry.py
    *.py
  services/
    exporter.py
    metrics.py
    session_manager.py
```

Kernelemente:
- API nutzt ausschließlich DTOs (keine Roh-Dicts) und delegiert an Core-Use-Cases.
- Core kapselt Pipeline-Orchestrierung (Producer→Workers→Export). API triggert nur.
- Registry (Filter/Modelle) bleibt plugin-fähig.

## Schnittstellen/Contracts

- DTOs (Pydantic) im API-dto-Paket: `PipelineConfig`, `BlockConfig`, `FilterConfig`, `ValidationResult`, `StartPipelineRequest/Response`, `StatusResponse`.
- Core Contracts (`contracts.py`): `Frame`, `Block`, `Filter`, `PipelineEvent` (Start, Progress, Export), Exceptions.
- Events: `FRAME_ACCEPTED`, `FRAME_REJECTED`, `EXPORT_WRITTEN`, `PIPELINE_STARTED/STOPPED`.

## Beispiel: Factory/DI für Block-Pipeline

```python
class BlockFactory:
    def __init__(self, filter_registry, model_registry):
        self.filter_registry = filter_registry
        self.model_registry = model_registry

    def create(self, block_config: dict) -> "Block":
        block_type = block_config.get("type")
        if block_type == "filter":
            return TriageBlock.from_config(block_config, self.filter_registry)
        if block_type == "ai":
            return AIBlock.from_config(block_config, self.model_registry)
        # ... weitere Typen
        raise ValueError(f"Unsupported block type: {block_type}")
```

Bootstrap (FastAPI startup):
- Registries initialisieren (+ auto_discover).
- Pipeline-Orchestrator instanziieren (ohne Start), Referenz über Dependency Injection bereitstellen.
- Erste UI-Befüllung: einmalig ersten akzeptierten Frame/Status emittieren (sofern Quelle vorhanden).

## Maßnahmenplan (priorisiert)

1) Doppelte Routen in `backend/api/blocks.py` eliminieren; Validierungslogik vereinheitlichen (Impact M, Aufwand L)
2) Pipeline-Streaming/Metriken aus `backend/api/pipeline.py` in `backend/core/pipeline.py` verlagern; API auf Use-Cases verschlanken (Impact H, Aufwand M)
3) DTO-Schicht einführen und API-Contracts vereinheitlichen (Impact H, Aufwand M)
4) DI/Factory für Block-Erzeugung; klare Exceptions (Impact M, Aufwand M)
5) Logging konsolidieren (PipelineLogger überall nutzen) (Impact M, Aufwand L)
6) Python-Version pyproject auf 3.12 anheben (Impact L, Aufwand L)


