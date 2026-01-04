Titel: Finale Dokumentation (Phase 8)
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Konsolidierte Doku nach Implementierungsschritt: API-Referenz, Architekturstand, Testing-Hinweise, Performance-Notizen, Changelog.

## API-Referenz (Auszug)
- `/api/registry/status`: Status Filter/Modelle
- `/api/blocks/` GET/POST/PUT/DELETE: Block-Management
- `/api/pipeline/config` GET/POST; `/api/pipeline/validate` GET/POST; `/api/pipeline/start|status|stop`
- `/api/presets/*` (Konfig-Presets unter `config/presets`)

## Architekturstand
- Doppelroute in Blocks entfernt; Zielbild für Core-zentrische Pipeline dokumentiert.

## Testing
- pytest-Befehle: `python -m pytest -q`; Coverage optional.
- Priorisierte Tests: E2E Upload→Start→Status→Export; Property-based Filterparameter.

## Performance
- Profiler-Plan und Async-Architekturvorschläge berücksichtigt; weitere Migration in Core vorgesehen.

## Changelog
- Entfernt: doppelte Route `/api/blocks/types` (Stabilität)
- Geändert: Python `requires-python >=3.12` (Zukunftssicherheit)


