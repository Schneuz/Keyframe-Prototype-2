"""
Pytest-Konfiguration und Fixtures für die modulare Pipeline.
"""

import pytest
import tempfile
import shutil
from pathlib import Path
from typing import Dict, Any

from backend.core.filters.registry import registry as filter_registry
from backend.models.registry import registry as model_registry
from backend.core.blocks.triage import TriageBlockConfig, TriageBlock


@pytest.fixture
def temp_dir():
    """Erstellt ein temporäres Verzeichnis für Tests."""
    temp_path = Path(tempfile.mkdtemp())
    yield temp_path
    shutil.rmtree(temp_path)


@pytest.fixture
def sample_frame_data():
    """Erstellt Beispieldaten für Frame-Tests."""
    import numpy as np
    return np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)


@pytest.fixture
def sample_pipeline_config():
    """Erstellt eine Beispiel-Pipeline-Konfiguration."""
    return {
        "blocks": [
            {
                "id": "source_1",
                "type": "source",
                "name": "Test Source",
                "enabled": True,
                "position": 0,
                "config": {
                    "source_type": "synthetic",
                    "source_path": ""
                }
            },
            {
                "id": "filter_1",
                "type": "filter",
                "name": "Test Filter",
                "enabled": True,
                "position": 1,
                "config": {
                    "filters": [],
                    "top_k_enabled": False,
                    "top_k": 100
                }
            }
        ],
        "metadata": {
            "version": "2.0",
            "created_at": "2025-01-10T23:43:00Z"
        }
    }


@pytest.fixture
def sample_triage_config():
    """Erstellt eine Beispiel-Triage-Konfiguration."""
    config = TriageBlockConfig(
        name="Test Triage",
        description="Test Triage Block"
    )
    
    # Füge Test-Filter hinzu
    config.add_filter("MeanLuma", {"min_y": 10.0, "max_y": 250.0})
    config.add_filter("VarLuma", {"min_var": 5.0})
    
    return config


@pytest.fixture
def sample_preset_data():
    """Erstellt Beispiel-Preset-Daten."""
    return {
        "name": "test_preset",
        "description": "Test Preset",
        "blocks": [
            {
                "id": "source_1",
                "type": "source",
                "name": "Test Source",
                "enabled": True,
                "position": 0,
                "config": {}
            }
        ],
        "metadata": {
            "created_at": "2025-01-10T23:43:00Z",
            "version": "2.0"
        }
    }


@pytest.fixture(autouse=True)
def reset_registries():
    """Setzt die Registrys vor jedem Test zurück."""
    # Filter-Registry zurücksetzen
    filter_registry._filters.clear()
    filter_registry._auto_discovery_enabled = False
    
    # Modell-Registry zurücksetzen
    model_registry._models.clear()
    model_registry._loaded_models.clear()
    
    yield
    
    # Nach dem Test wieder zurücksetzen
    filter_registry._filters.clear()
    model_registry._models.clear()
    model_registry._loaded_models.clear()


@pytest.fixture
def mock_fastapi_app():
    """Erstellt eine Mock FastAPI-App für Tests."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    
    app = FastAPI()
    return app, TestClient(app)


@pytest.fixture
def sample_filter_parameters():
    """Erstellt Beispiel-Filter-Parameter."""
    return {
        "MeanLuma": {
            "min_y": 10.0,
            "max_y": 250.0
        },
        "VarLuma": {
            "min_var": 5.0
        },
        "Saturation": {
            "min_sat": 15.0
        }
    }


@pytest.fixture
def sample_model_parameters():
    """Erstellt Beispiel-Modell-Parameter."""
    return {
        "shot_boundary": {
            "threshold": 0.7,
            "feat_dim": 128
        },
        "aesthetic": {
            "threshold": 0.5,
            "feat_dim": 256,
            "score_scale": 1.0
        }
    }


# Pytest-Konfiguration
def pytest_configure(config):
    """Pytest-Konfiguration."""
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "unit: mark test as unit test"
    )


def pytest_collection_modifyitems(config, items):
    """Modifiziert Test-Collection."""
    for item in items:
        # Markiere Tests ohne explizite Markierung als Unit-Tests
        if not any(marker.name in ["slow", "integration", "unit"] for marker in item.iter_markers()):
            item.add_marker(pytest.mark.unit)
