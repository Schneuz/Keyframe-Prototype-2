"""
Tests für das Modell-Registry System.
"""

import pytest
import torch
import torch.nn as nn
from backend.models.registry import registry, BaseModel, ModelParameter, register_model


class TestModel(nn.Module):
    """Test-Modell für Unit-Tests."""
    
    def __init__(self, input_size: int = 10):
        super().__init__()
        self.linear = nn.Linear(input_size, 1)
    
    def forward(self, x):
        return self.linear(x)


class TestBaseModel(BaseModel):
    """Test-BaseModel für Unit-Tests."""
    
    def _create_model(self):
        return TestModel(input_size=self.input_size)
    
    def _preprocess(self, batch):
        if isinstance(batch, torch.Tensor):
            return batch.float()
        return torch.tensor(batch, dtype=torch.float32)
    
    def _postprocess(self, output):
        return {
            "scores": output,
            "predictions": output > self.threshold,
            "features": output
        }
    
    @classmethod
    def get_parameter_schema(cls):
        return {
            "input_size": ModelParameter(
                name="input_size",
                type="int",
                default=10,
                min_value=1,
                max_value=1000,
                description="Input Size"
            ),
            "threshold": ModelParameter(
                name="threshold",
                type="float",
                default=0.5,
                min_value=0.0,
                max_value=1.0,
                description="Threshold"
            )
        }


class TestModelRegistry:
    """Tests für die Modell-Registry."""
    
    def test_register_model(self):
        """Test Modell-Registrierung."""
        @register_model("TestModel", {
            "input_size": {"default": 20}
        }, description="Test Model", category="test")
        class MyTestModel(TestBaseModel):
            pass
        
        # Prüfe Registrierung
        model_info = registry.get_model("TestModel")
        assert model_info is not None
        assert model_info.name == "TestModel"
        assert model_info.description == "Test Model"
        assert model_info.category == "test"
    
    def test_get_all_models(self):
        """Test Abrufen aller Modelle."""
        @register_model("Model1", {}, category="test")
        class Model1(TestBaseModel):
            pass
        
        @register_model("Model2", {}, category="test")
        class Model2(TestBaseModel):
            pass
        
        models = registry.get_all_models()
        assert len(models) >= 2
        assert "Model1" in models
        assert "Model2" in models
    
    def test_get_models_by_category(self):
        """Test Modelle nach Kategorie abrufen."""
        @register_model("CategoryModel", {}, category="special")
        class CategoryModel(TestBaseModel):
            pass
        
        models = registry.get_models_by_category("special")
        assert "CategoryModel" in models
        
        # Prüfe andere Kategorie
        other_models = registry.get_models_by_category("test")
        assert "CategoryModel" not in other_models
    
    def test_create_model_instance(self):
        """Test Modell-Instanz erstellen."""
        @register_model("InstanceModel", {
            "input_size": {"default": 15}
        })
        class InstanceModel(TestBaseModel):
            pass
        
        # Erstelle Instanz
        instance = registry.create_model_instance("InstanceModel", input_size=25)
        assert instance is not None
        assert instance.input_size == 25
        
        # Teste mit Standard-Parametern
        instance2 = registry.create_model_instance("InstanceModel")
        assert instance2.input_size == 15
    
    def test_load_model(self):
        """Test Modell laden."""
        @register_model("LoadModel", {})
        class LoadModel(TestBaseModel):
            pass
        
        # Lade Modell
        model = registry.load_model("LoadModel")
        assert model is not None
        assert model._initialized is True
        
        # Prüfe dass Modell in geladenen Modellen ist
        loaded_models = registry.get_loaded_models()
        assert "LoadModel" in loaded_models
    
    def test_unload_model(self):
        """Test Modell entladen."""
        @register_model("UnloadModel", {})
        class UnloadModel(TestBaseModel):
            pass
        
        # Lade und entlade Modell
        registry.load_model("UnloadModel")
        success = registry.unload_model("UnloadModel")
        assert success is True
        
        # Prüfe dass Modell nicht mehr geladen ist
        loaded_models = registry.get_loaded_models()
        assert "UnloadModel" not in loaded_models
    
    def test_validate_parameters(self):
        """Test Parameter-Validierung."""
        @register_model("ValidationModel", {
            "input_size": {"type": "int", "default": 10, "min": 1, "max": 100},
            "threshold": {"type": "float", "default": 0.5, "min": 0.0, "max": 1.0}
        })
        class ValidationModel(TestBaseModel):
            pass
        
        # Gültige Parameter
        errors = registry.validate_parameters("ValidationModel", {
            "input_size": 50,
            "threshold": 0.7
        })
        assert len(errors) == 0
        
        # Ungültige Parameter
        errors = registry.validate_parameters("ValidationModel", {
            "input_size": 150,  # Zu hoch
            "threshold": -0.1   # Zu niedrig
        })
        assert len(errors) > 0
        assert any("input_size" in error for error in errors)
        assert any("threshold" in error for error in errors)
    
    def test_model_not_found(self):
        """Test Verhalten bei nicht gefundenem Modell."""
        model_info = registry.get_model("NonExistentModel")
        assert model_info is None
        
        instance = registry.create_model_instance("NonExistentModel")
        assert instance is None
        
        loaded = registry.load_model("NonExistentModel")
        assert loaded is None
        
        success = registry.unload_model("NonExistentModel")
        assert success is False
        
        errors = registry.validate_parameters("NonExistentModel", {})
        assert len(errors) == 1
        assert "nicht gefunden" in errors[0]
    
    def test_model_inference(self):
        """Test Modell-Inferenz."""
        @register_model("InferenceModel", {})
        class InferenceModel(TestBaseModel):
            pass
        
        instance = registry.create_model_instance("InferenceModel")
        instance.initialize()
        
        # Teste Inferenz
        batch = torch.randn(2, 10)  # Batch von 2 Samples mit 10 Features
        result = instance.infer(batch)
        
        assert "scores" in result
        assert "predictions" in result
        assert "features" in result
        assert "time_ms" in result
        assert result["scores"].shape == (2, 1)
    
    def test_memory_usage(self):
        """Test Speicherverbrauch."""
        @register_model("MemoryModel", {})
        class MemoryModel(TestBaseModel):
            pass
        
        instance = registry.create_model_instance("MemoryModel")
        memory_before = instance.get_memory_usage()
        assert memory_before == 0  # Nicht initialisiert
        
        instance.initialize()
        memory_after = instance.get_memory_usage()
        assert memory_after > 0  # Jetzt initialisiert
    
    def test_total_memory_usage(self):
        """Test Gesamtspeicherverbrauch."""
        @register_model("MemoryModel1", {})
        class MemoryModel1(TestBaseModel):
            pass
        
        @register_model("MemoryModel2", {})
        class MemoryModel2(TestBaseModel):
            pass
        
        # Lade beide Modelle
        registry.load_model("MemoryModel1")
        registry.load_model("MemoryModel2")
        
        total_memory = registry.get_total_memory_usage()
        assert total_memory > 0


class TestModelParameter:
    """Tests für Modell-Parameter."""
    
    def test_model_parameter_creation(self):
        """Test ModelParameter-Erstellung."""
        param = ModelParameter(
            name="test_param",
            type="float",
            default=0.5,
            min_value=0.0,
            max_value=1.0,
            description="Test Parameter"
        )
        
        assert param.name == "test_param"
        assert param.type == "float"
        assert param.default == 0.5
        assert param.min_value == 0.0
        assert param.max_value == 1.0
        assert param.description == "Test Parameter"
    
    def test_model_parameter_validation(self):
        """Test Parameter-Validierung."""
        param = ModelParameter(
            name="int_param",
            type="int",
            default=10,
            min_value=0,
            max_value=100
        )
        
        # Gültige Werte
        assert param.min_value <= 50 <= param.max_value
        assert param.min_value <= param.default <= param.max_value
        
        # Ungültige Werte
        assert not (param.min_value <= 150 <= param.max_value)
        assert not (param.min_value <= -10 <= param.max_value)


class TestBaseModel:
    """Tests für BaseModel."""
    
    def test_base_model_initialization(self):
        """Test BaseModel-Initialisierung."""
        @register_model("InitModel", {
            "param1": {"default": 1.0},
            "param2": {"default": "test"}
        })
        class InitModel(TestBaseModel):
            pass
        
        instance = InitModel(param1=2.0, param2="modified")
        assert instance.param1 == 2.0
        assert instance.param2 == "modified"
    
    def test_base_model_default_parameters(self):
        """Test Standard-Parameter."""
        @register_model("DefaultModel", {
            "default_param": {"default": 42}
        })
        class DefaultModel(TestBaseModel):
            pass
        
        instance = DefaultModel()
        assert instance.default_param == 42
    
    def test_base_model_device_handling(self):
        """Test Device-Handling."""
        @register_model("DeviceModel", {})
        class DeviceModel(TestBaseModel):
            pass
        
        # Auto-Device
        instance = DeviceModel()
        assert instance.device in ["cpu", "cuda"]
        
        # Explizites CPU-Device
        instance_cpu = DeviceModel(device="cpu")
        assert instance_cpu.device == "cpu"
    
    def test_base_model_abstract_methods(self):
        """Test abstrakte Methoden."""
        # BaseModel kann nicht direkt instanziiert werden
        with pytest.raises(TypeError):
            BaseModel()
        
        # Aber TestBaseModel (die BaseModel implementiert) kann
        instance = TestBaseModel()
        assert instance is not None
