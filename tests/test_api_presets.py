"""
Tests für Preset Management API-Endpoints.
"""

import pytest
import json
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from backend.api.presets import router, PRESETS_DIR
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


@pytest.fixture
def temp_presets_dir():
    """Erstellt ein temporäres Presets-Verzeichnis für Tests."""
    temp_dir = Path(tempfile.mkdtemp())
    original_dir = PRESETS_DIR
    
    # Temporär das Presets-Verzeichnis ändern
    import backend.api.presets
    backend.api.presets.PRESETS_DIR = temp_dir
    temp_dir.mkdir(exist_ok=True)
    
    yield temp_dir
    
    # Wiederherstellen
    backend.api.presets.PRESETS_DIR = original_dir


class TestPresetManagementAPI:
    """Tests für Preset Management API."""
    
    def test_list_presets_empty(self, client, temp_presets_dir):
        """Test GET /api/presets/ mit leerem Verzeichnis."""
        response = client.get("/api/presets/")
        assert response.status_code == 200
        
        data = response.json()
        assert "presets" in data
        assert data["presets"] == []
    
    def test_list_presets_with_files(self, client, temp_presets_dir):
        """Test GET /api/presets/ mit vorhandenen Presets."""
        # Erstelle Test-Preset-Dateien
        preset1 = {"name": "test1", "blocks": [], "metadata": {}}
        preset2 = {"name": "test2", "blocks": [], "metadata": {}}
        
        (temp_presets_dir / "test1.json").write_text(json.dumps(preset1))
        (temp_presets_dir / "test2.json").write_text(json.dumps(preset2))
        
        response = client.get("/api/presets/")
        assert response.status_code == 200
        
        data = response.json()
        assert "presets" in data
        assert len(data["presets"]) == 2
        assert "test1" in data["presets"]
        assert "test2" in data["presets"]
    
    def test_get_preset(self, client, temp_presets_dir):
        """Test GET /api/presets/{preset_name}."""
        # Erstelle Test-Preset
        preset_data = {
            "name": "test_preset",
            "description": "Test Description",
            "blocks": [{"id": "block1", "type": "source"}],
            "metadata": {"created_at": "2025-01-10T23:43:00Z"}
        }
        
        (temp_presets_dir / "test_preset.json").write_text(json.dumps(preset_data))
        
        response = client.get("/api/presets/test_preset")
        assert response.status_code == 200
        
        data = response.json()
        assert data["name"] == "test_preset"
        assert data["description"] == "Test Description"
        assert len(data["blocks"]) == 1
        assert data["blocks"][0]["id"] == "block1"
        assert "metadata" in data
    
    def test_get_preset_not_found(self, client, temp_presets_dir):
        """Test GET /api/presets/{preset_name} mit nicht existierendem Preset."""
        response = client.get("/api/presets/non_existent")
        assert response.status_code == 404
    
    def test_get_preset_invalid_json(self, client, temp_presets_dir):
        """Test GET /api/presets/{preset_name} mit ungültigem JSON."""
        # Erstelle Datei mit ungültigem JSON
        (temp_presets_dir / "invalid.json").write_text("invalid json content")
        
        response = client.get("/api/presets/invalid")
        assert response.status_code == 400
    
    def test_save_preset(self, client, temp_presets_dir):
        """Test POST /api/presets/{preset_name}."""
        preset_data = {
            "name": "new_preset",
            "description": "New Preset Description",
            "blocks": [{"id": "block1", "type": "source", "config": {}}],
            "metadata": {"created_at": "2025-01-10T23:43:00Z", "version": "2.0"}
        }
        
        response = client.post("/api/presets/new_preset", json=preset_data)
        assert response.status_code == 200
        
        data = response.json()
        assert data["ok"] is True
        assert "erfolgreich gespeichert" in data["message"]
        assert data["preset_name"] == "new_preset"
        
        # Prüfe dass Datei erstellt wurde
        preset_file = temp_presets_dir / "new_preset.json"
        assert preset_file.exists()
        
        # Prüfe Inhalt
        saved_data = json.loads(preset_file.read_text())
        assert saved_data["name"] == "new_preset"
        assert saved_data["description"] == "New Preset Description"
    
    def test_save_preset_empty_name(self, client, temp_presets_dir):
        """Test POST /api/presets/{preset_name} mit leerem Namen."""
        preset_data = {
            "name": "",
            "description": "Empty Name",
            "blocks": [],
            "metadata": {}
        }
        
        response = client.post("/api/presets/", json=preset_data)
        assert response.status_code == 400
    
    def test_save_preset_invalid_name(self, client, temp_presets_dir):
        """Test POST /api/presets/{preset_name} mit ungültigem Namen."""
        preset_data = {
            "name": "invalid/name",
            "description": "Invalid Name",
            "blocks": [],
            "metadata": {}
        }
        
        response = client.post("/api/presets/invalid_name", json=preset_data)
        assert response.status_code == 200  # Name wird bereinigt
        
        data = response.json()
        assert data["preset_name"] == "invalidname"  # Bereinigter Name
    
    def test_delete_preset(self, client, temp_presets_dir):
        """Test DELETE /api/presets/{preset_name}."""
        # Erstelle Test-Preset
        preset_data = {"name": "to_delete", "blocks": [], "metadata": {}}
        preset_file = temp_presets_dir / "to_delete.json"
        preset_file.write_text(json.dumps(preset_data))
        
        response = client.delete("/api/presets/to_delete")
        assert response.status_code == 200
        
        data = response.json()
        assert data["ok"] is True
        assert "erfolgreich gelöscht" in data["message"]
        
        # Prüfe dass Datei gelöscht wurde
        assert not preset_file.exists()
    
    def test_delete_preset_not_found(self, client, temp_presets_dir):
        """Test DELETE /api/presets/{preset_name} mit nicht existierendem Preset."""
        response = client.delete("/api/presets/non_existent")
        assert response.status_code == 404
    
    def test_duplicate_preset(self, client, temp_presets_dir):
        """Test POST /api/presets/{preset_name}/duplicate."""
        # Erstelle Original-Preset
        original_data = {
            "name": "original",
            "description": "Original Preset",
            "blocks": [{"id": "block1", "type": "source"}],
            "metadata": {"created_at": "2025-01-10T23:43:00Z"}
        }
        
        original_file = temp_presets_dir / "original.json"
        original_file.write_text(json.dumps(original_data))
        
        # Dupliziere Preset
        response = client.post("/api/presets/original/duplicate", params={"new_name": "duplicate"})
        assert response.status_code == 200
        
        data = response.json()
        assert data["ok"] is True
        assert "erfolgreich dupliziert" in data["message"]
        assert data["new_preset_name"] == "duplicate"
        
        # Prüfe dass beide Dateien existieren
        assert original_file.exists()
        duplicate_file = temp_presets_dir / "duplicate.json"
        assert duplicate_file.exists()
        
        # Prüfe Inhalt der Duplikat-Datei
        duplicate_data = json.loads(duplicate_file.read_text())
        assert duplicate_data["name"] == "duplicate"
        assert duplicate_data["description"] == "Original Preset"
        assert "duplicated_from" in duplicate_data["metadata"]
    
    def test_duplicate_preset_same_name(self, client, temp_presets_dir):
        """Test POST /api/presets/{preset_name}/duplicate mit gleichem Namen."""
        # Erstelle Original-Preset
        original_data = {"name": "original", "blocks": [], "metadata": {}}
        original_file = temp_presets_dir / "original.json"
        original_file.write_text(json.dumps(original_data))
        
        # Versuche mit gleichem Namen zu duplizieren
        response = client.post("/api/presets/original/duplicate", params={"new_name": "original"})
        assert response.status_code == 200  # Sollte erfolgreich sein (keine Änderung)
    
    def test_duplicate_preset_existing_name(self, client, temp_presets_dir):
        """Test POST /api/presets/{preset_name}/duplicate mit existierendem Namen."""
        # Erstelle zwei Presets
        preset1_data = {"name": "preset1", "blocks": [], "metadata": {}}
        preset2_data = {"name": "preset2", "blocks": [], "metadata": {}}
        
        (temp_presets_dir / "preset1.json").write_text(json.dumps(preset1_data))
        (temp_presets_dir / "preset2.json").write_text(json.dumps(preset2_data))
        
        # Versuche preset1 als preset2 zu duplizieren
        response = client.post("/api/presets/preset1/duplicate", params={"new_name": "preset2"})
        assert response.status_code == 400
    
    def test_get_preset_info(self, client, temp_presets_dir):
        """Test GET /api/presets/{preset_name}/info."""
        # Erstelle Test-Preset mit mehreren Blöcken
        preset_data = {
            "name": "info_test",
            "description": "Info Test Preset",
            "blocks": [
                {"id": "block1", "type": "source", "enabled": True},
                {"id": "block2", "type": "filter", "enabled": True, "config": {"filters": [{"enabled": True}]}},
                {"id": "block3", "type": "export", "enabled": False}
            ],
            "metadata": {"created_at": "2025-01-10T23:43:00Z"}
        }
        
        preset_file = temp_presets_dir / "info_test.json"
        preset_file.write_text(json.dumps(preset_data))
        
        response = client.get("/api/presets/info_test/info")
        assert response.status_code == 200
        
        data = response.json()
        assert data["name"] == "info_test"
        assert data["description"] == "Info Test Preset"
        assert "metadata" in data
        assert "statistics" in data
        assert "file_info" in data
        
        # Prüfe Statistiken
        stats = data["statistics"]
        assert stats["total_blocks"] == 3
        assert stats["enabled_blocks"] == 2
        assert "source" in stats["block_types"]
        assert "filter" in stats["block_types"]
        assert "export" in stats["block_types"]
        assert stats["total_filters"] == 1  # Ein Filter im Filter-Block
    
    def test_import_preset(self, client, temp_presets_dir):
        """Test POST /api/presets/import."""
        preset_json = json.dumps({
            "name": "imported_preset",
            "description": "Imported Preset",
            "blocks": [{"id": "block1", "type": "source"}],
            "metadata": {"version": "2.0"}
        })
        
        response = client.post("/api/presets/import", data=preset_json, params={"preset_name": "imported"})
        assert response.status_code == 200
        
        data = response.json()
        assert data["ok"] is True
        assert "erfolgreich importiert" in data["message"]
        assert data["preset_name"] == "imported"
        
        # Prüfe dass Datei erstellt wurde
        imported_file = temp_presets_dir / "imported.json"
        assert imported_file.exists()
    
    def test_import_preset_invalid_json(self, client, temp_presets_dir):
        """Test POST /api/presets/import mit ungültigem JSON."""
        response = client.post("/api/presets/import", data="invalid json")
        assert response.status_code == 400
    
    def test_import_preset_missing_blocks(self, client, temp_presets_dir):
        """Test POST /api/presets/import ohne blocks."""
        preset_json = json.dumps({
            "name": "incomplete_preset",
            "description": "Incomplete Preset"
            # Fehlt: blocks
        })
        
        response = client.post("/api/presets/import", data=preset_json)
        assert response.status_code == 400
    
    def test_export_preset(self, client, temp_presets_dir):
        """Test GET /api/presets/{preset_name}/export."""
        # Erstelle Test-Preset
        preset_data = {
            "name": "export_test",
            "description": "Export Test",
            "blocks": [{"id": "block1", "type": "source"}],
            "metadata": {"created_at": "2025-01-10T23:43:00Z"}
        }
        
        preset_file = temp_presets_dir / "export_test.json"
        preset_file.write_text(json.dumps(preset_data))
        
        response = client.get("/api/presets/export_test/export")
        assert response.status_code == 200
        
        data = response.json()
        assert data["preset_name"] == "export_test"
        assert "json_content" in data
        assert "size_bytes" in data
        
        # Prüfe JSON-Inhalt
        exported_data = json.loads(data["json_content"])
        assert exported_data["name"] == "export_test"
        assert exported_data["description"] == "Export Test"
        assert "exported_at" in exported_data["metadata"]
    
    def test_export_preset_not_found(self, client, temp_presets_dir):
        """Test GET /api/presets/{preset_name}/export mit nicht existierendem Preset."""
        response = client.get("/api/presets/non_existent/export")
        assert response.status_code == 404


class TestAPIErrorHandling:
    """Tests für API-Fehlerbehandlung."""
    
    def test_invalid_json_request(self, client, temp_presets_dir):
        """Test mit ungültigem JSON."""
        response = client.post(
            "/api/presets/test",
            data="invalid json",
            headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 422
    
    def test_missing_required_fields(self, client, temp_presets_dir):
        """Test mit fehlenden erforderlichen Feldern."""
        preset_data = {
            "description": "Missing name"
            # Fehlt: name, blocks
        }
        
        response = client.post("/api/presets/incomplete", json=preset_data)
        assert response.status_code == 400
