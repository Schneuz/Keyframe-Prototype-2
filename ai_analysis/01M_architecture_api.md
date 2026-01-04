Titel: Modul-Architektur – api
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: API als dünne Schicht über Core-Use-Cases. Doppelrouten vermeiden, DTOs strikt.

## Aufgaben
- Routen (registry, blocks, pipeline, presets), DTOs, Fehler-Mapping.

## Risiken
- Doppelroute `/api/blocks/types`, Domain-Logik in `api/pipeline.py`.

## Maßnahmen
- DTO-Paket, einheitliche Validierung, Call in Core-Use-Cases.
- Entfernen doppelter Routen; `BLOCK_TYPES` als Konstante.


