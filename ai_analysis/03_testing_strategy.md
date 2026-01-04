Titel: Testing-Strategie
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Testinventur, Lücken, Strategie (Unit/Integration/API/System), Beispieltests, CI/CD-Plan.

## Inventur & Lücken

- Vorhanden: `tests/test_api_*.py`, `tests/test_pipeline.py`, diverse Unit- und Integrationstests.
- Lücken: Frontend-Tests, Property-based für Filterwerte, E2E mit Upload→Start→Frames Export, Fehlerpfade (kein Video, ungültige Presets).

## Strategie

- Unit: Filterfunktionen (Helligkeit, Kontrast, Blur), Registry-Validierung, DTOs.
- Integration: Core-Pipeline-Orchestrierung mit Mock-Sources/Blocks.
- API: Router-Tests mit TestClient (Registry, Blocks, Pipeline Presets, Start/Status).
- System/E2E: Upload→Konfig→Start→Status→Export (mit Sample-Video oder Simulation).
- Async: pytest-asyncio für Pipeline-Läufe; Timeouts; deterministische Seeds.
- Property-Based: hypothesis für Parameterbereiche (z.B. thresholds 0..1, batch_size > 0).

## Fixtures/Mocks

- Dateisystem: tmpdir für exports/uploads; Monkeypatch Pfade.
- Video: Sample-Frames generieren (NumPy) statt echte Dateien (schneller, deterministisch).
- Modelle: Mock-Modell-Registry und -Inferenzen.

## Beispieltests (vollständig)

```python
import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI
from backend.api.pipeline import router as pipeline_router


def create_app():
    app = FastAPI()
    app.include_router(pipeline_router)
    return app


def test_pipeline_validate_empty(monkeypatch):
    app = create_app()
    client = TestClient(app)
    resp = client.get("/api/pipeline/validate")
    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is True
    assert "Pipeline ist leer" in data["warnings"]


def test_presets_roundtrip(tmp_path, monkeypatch):
    from backend.api.pipeline import save_pipeline_preset, list_pipeline_presets
    # Beispiel-Pipeline
    blocks = [{"id": "source_1", "type": "source", "name": "Src", "enabled": True, "config": {}}]
    # Speichern
    app = create_app()
    client = TestClient(app)
    resp = client.post("/api/pipeline/presets/save", json={
        "name": "TestPreset",
        "description": "",
        "blocks": blocks,
        "metadata": {}
    })
    assert resp.status_code == 200
    # Auflisten
    resp = client.get("/api/pipeline/presets/list")
    assert resp.status_code == 200
    assert resp.json()["count"] >= 1
```

Weitere Beispieltests (Skizzen):
- Start ohne Video: erwartet 400 und klare Fehlermeldung.
- Start mit Simulation: erwartet ok und session_id, Status steigende processed_frames.
- Property-based Filter: Werte im Bereich → keine Exceptions, Grenzen getestet.

## CI/CD (GitHub Actions)

- Workflow: Setup Python 3.12, Cache pip, ruff+black --check, pytest -q, coverage Upload (optional).


