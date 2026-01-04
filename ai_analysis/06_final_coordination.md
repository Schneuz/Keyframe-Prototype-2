Titel: Finale Koordination & Master-Roadmap
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Konsolidiert Empfehlungen aus 01–05, definiert Meilensteine und Reihenfolge der Umsetzung.

## Konsolidierung (Kernpunkte)

- API entschlacken: Validierung/Streaming in Core, doppelte Routen bereinigen
- Core als Single Source: Pipeline-Orchestrierung, DTO↔Domain Adapter
- Logging/Errors vereinheitlichen, Python 3.12 festschreiben
- Tests erweitern (E2E, Property-based), CI aktivieren

## Master-Roadmap (kritisch/hoch/mittel/niedrig)

- kritisch
  - Migration Streaming/Metriken in Core und API-Verschlankung
  - Einheitliche Validierung & DTOs
- hoch
  - Logging vereinheitlichen, Exceptions-Taxonomie
  - BlockFactory/DI
- mittel
  - Frontend-DTO-Abgleich, Status/Fehleranzeige
  - Config-Schemas & Versionierung
- niedrig
  - pyproject Tooling (ruff/black/isort), Docs

## Reihenfolge Implementierung

1) Architekturänderungen (Core/DTOs, Routenbereinigung)
2) Refactoring (Logging, Exceptions, Config)
3) Performance (Queues, Pooling)
4) Tests (E2E/Property-based)
5) Doku-Update

## Akzeptanzkriterien (Auszug)

- API-Endpoints stabil, keine duplizierten Routen
- Start/Status liefert deterministische Metriken, Frames persistiert
- Tests: >85% kritische Pfade, E2E läuft grün
- CI: Lint+Tests in PR mandatory


