Titel: Modul-Architektur – core
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Core als Domain-Schicht: Blocks, Filters, Orchestrierung. Ziel: klare Contracts, Pipeline im Core, API als dünner Adapter.

## Aufgaben
- Blocks/Filters Implementierungen, Orchestrator (`pipeline.py`), Logging.

## Risiken
- Doppelung mit API (`api/pipeline.py` enthält Domain-Logik), Dict-Konfigs.

## Zielstruktur
- `domain/` für Orchestrator & Contracts, `blocks/`, `filters/`, `logging/`.

## Schnittstellen
- Contracts: `Frame`, `Block`, `Filter`, `PipelineEvent`.

## Maßnahmen
- Orchestrierung vollständig in Core; API ruft Use-Cases. Exceptions/Logging standardisieren.


