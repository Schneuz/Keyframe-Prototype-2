Titel: Modul-Refactoring – core
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Dict→Dataclasses, Factory für Blocks, zentrale Validierung, Logging konsistent.

- Dict-Konfigs in Dataclasses überführen (Lesbarkeit, Typen).
- BlockFactory + Registry-Adapter.
- Exceptions: `ConfigurationError`, `PipelineError`.
- Logging: `PipelineLogger` überall, keine `print`.


