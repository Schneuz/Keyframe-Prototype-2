"""
Tests für Registry API-Endpoints.
"""

import pytest
from fastapi.testclient import TestClient
from backend.api.registry import router
from fastapi import FastAPI


@pytest.fixture
def app():
    """Erstellt eine Test-FastAPI-App."""
    app = FastAPI()
    app.include_router(router)
    return app


@pytest.fixture
def client(app):
    """Erstellt einen Test-Client."""
    return TestClient(app)


class TestFilterRegistryAPI:
    """Tests für Filter-Registry API."""
    
    def test_get_available_filters(self, client):
        """Test GET /api/filters/available."""
        response = client.get("/api/filters/available")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, dict)
    
    def test_get_filter_schema(self, client):
        """Test GET /api/filters/{filter_name}/schema."""
        # Teste mit existierendem Filter
        response = client.get("/api/filters/MeanLuma/schema")
        assert response.status_code == 200
        
        data = response.json()
        assert "name" in data
        assert "parameters" in data
        assert "description" in data
        assert "category" in data
    
    def test_get_filter_schema_not_found(self, client):
        """Test GET /api/filters/{filter_name}/schema mit nicht existierendem Filter."""
        response = client.get("/api/filters/NonExistentFilter/schema")
        assert response.status_code == 404
    
    def test_get_filters_by_category(self, client):
        """Test GET /api/filters/category/{category}."""
        response = client.get("/api/filters/category/luminance")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, dict)
    
    def test_validate_filter_parameters(self, client):
        """Test POST /api/filters/{filter_name}/validate."""
        response = client.post(
            "/api/filters/MeanLuma/validate",
            json={"parameters": {"min_y": 10.0, "max_y": 250.0}}
        )
        assert response.status_code == 200
        
        data = response.json()
        assert "valid" in data
        assert "errors" in data
        assert data["valid"] is True
        assert len(data["errors"]) == 0
    
    def test_validate_filter_parameters_invalid(self, client):
        """Test POST /api/filters/{filter_name}/validate mit ungültigen Parametern."""
        response = client.post(
            "/api/filters/MeanLuma/validate",
            json={"parameters": {"min_y": 300.0, "max_y": 10.0}}  # Ungültige Werte
        )
        assert response.status_code == 200
        
        data = response.json()
        assert data["valid"] is False
        assert len(data["errors"]) > 0


class TestModelRegistryAPI:
    """Tests für Modell-Registry API."""
    
    def test_get_available_models(self, client):
        """Test GET /api/models/available."""
        response = client.get("/api/models/available")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, dict)
    
    def test_get_model_info(self, client):
        """Test GET /api/models/{model_name}/info."""
        # Teste mit existierendem Modell
        response = client.get("/api/models/shot_boundary/info")
        assert response.status_code == 200
        
        data = response.json()
        assert "name" in data
        assert "parameters" in data
        assert "description" in data
        assert "category" in data
        assert "device" in data
    
    def test_get_model_info_not_found(self, client):
        """Test GET /api/models/{model_name}/info mit nicht existierendem Modell."""
        response = client.get("/api/models/NonExistentModel/info")
        assert response.status_code == 404
    
    def test_get_models_by_category(self, client):
        """Test GET /api/models/category/{category}."""
        response = client.get("/api/models/category/video_analysis")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, dict)
    
    def test_validate_model_parameters(self, client):
        """Test POST /api/models/{model_name}/validate."""
        response = client.post(
            "/api/models/shot_boundary/validate",
            json={"parameters": {"threshold": 0.7, "feat_dim": 128}}
        )
        assert response.status_code == 200
        
        data = response.json()
        assert "valid" in data
        assert "errors" in data
        assert data["valid"] is True
        assert len(data["errors"]) == 0
    
    def test_validate_model_parameters_invalid(self, client):
        """Test POST /api/models/{model_name}/validate mit ungültigen Parametern."""
        response = client.post(
            "/api/models/shot_boundary/validate",
            json={"parameters": {"threshold": 1.5, "feat_dim": -10}}  # Ungültige Werte
        )
        assert response.status_code == 200
        
        data = response.json()
        assert data["valid"] is False
        assert len(data["errors"]) > 0
    
    def test_load_model(self, client):
        """Test POST /api/models/{model_name}/load."""
        response = client.post(
            "/api/models/shot_boundary/load",
            params={"device": "cpu", "parameters": "{}"}
        )
        assert response.status_code == 200
        
        data = response.json()
        assert "ok" in data
        assert "model_name" in data
        assert "device" in data
        assert "memory_usage_mb" in data
    
    def test_unload_model(self, client):
        """Test DELETE /api/models/{model_name}/unload."""
        # Lade zuerst ein Modell
        client.post("/api/models/shot_boundary/load")
        
        # Entlade das Modell
        response = client.delete("/api/models/shot_boundary/unload")
        assert response.status_code == 200
        
        data = response.json()
        assert "ok" in data
        assert "model_name" in data
    
    def test_unload_model_not_loaded(self, client):
        """Test DELETE /api/models/{model_name}/unload mit nicht geladenem Modell."""
        response = client.delete("/api/models/NonExistentModel/unload")
        assert response.status_code == 404
    
    def test_get_loaded_models(self, client):
        """Test GET /api/models/loaded."""
        response = client.get("/api/models/loaded")
        assert response.status_code == 200
        
        data = response.json()
        assert "loaded_models" in data
        assert "total_memory_usage_mb" in data
        assert isinstance(data["loaded_models"], dict)
        assert isinstance(data["total_memory_usage_mb"], int)


class TestRegistryStatusAPI:
    """Tests für Registry-Status API."""
    
    def test_get_registry_status(self, client):
        """Test GET /api/registry/status."""
        response = client.get("/api/registry/status")
        assert response.status_code == 200
        
        data = response.json()
        assert "filters" in data
        assert "models" in data
        
        # Prüfe Filter-Status
        filters = data["filters"]
        assert "total" in filters
        assert "categories" in filters
        assert isinstance(filters["total"], int)
        assert isinstance(filters["categories"], list)
        
        # Prüfe Modell-Status
        models = data["models"]
        assert "total" in models
        assert "loaded" in models
        assert "categories" in models
        assert "total_memory_usage_mb" in models
        assert isinstance(models["total"], int)
        assert isinstance(models["loaded"], int)
        assert isinstance(models["categories"], list)
        assert isinstance(models["total_memory_usage_mb"], int)


class TestAPIErrorHandling:
    """Tests für API-Fehlerbehandlung."""
    
    def test_invalid_json_request(self, client):
        """Test mit ungültigem JSON."""
        response = client.post(
            "/api/filters/MeanLuma/validate",
            data="invalid json",
            headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 422
    
    def test_missing_parameters(self, client):
        """Test mit fehlenden Parametern."""
        response = client.post(
            "/api/filters/MeanLuma/validate",
            json={}  # Keine Parameter
        )
        assert response.status_code == 200
        
        data = response.json()
        assert data["valid"] is False
        assert len(data["errors"]) > 0
    
    def test_internal_server_error_handling(self, client):
        """Test interne Server-Fehler."""
        # Simuliere einen Fehler durch ungültige Anfrage
        response = client.get("/api/filters/")
        # Sollte 404 zurückgeben, nicht 500
        assert response.status_code == 404
