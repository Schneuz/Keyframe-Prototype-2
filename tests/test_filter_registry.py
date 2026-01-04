"""
Tests für das Filter-Registry System.
"""

import pytest
import numpy as np
from backend.core.filters.registry import registry, BaseFilter, FilterParameter, register_filter


class TestFilter(BaseFilter):
    """Test-Filter für Unit-Tests."""
    
    def run(self, frame_data):
        return {
            "passed": True,
            "time_ms": 1.0,
            "drop_reason": None,
            "diag": {"test": True}
        }
    
    @classmethod
    def get_parameter_schema(cls):
        return {
            "test_param": FilterParameter(
                name="test_param",
                type="float",
                default=0.5,
                min_value=0.0,
                max_value=1.0,
                description="Test Parameter"
            )
        }


class TestFilterRegistry:
    """Tests für die Filter-Registry."""
    
    def test_register_filter(self):
        """Test Filter-Registrierung."""
        # Filter registrieren
        @register_filter("TestFilter", {
            "test_param": {"default": 0.7}
        }, description="Test Filter", category="test")
        class MyTestFilter(TestFilter):
            pass
        
        # Prüfe Registrierung
        filter_info = registry.get_filter("TestFilter")
        assert filter_info is not None
        assert filter_info.name == "TestFilter"
        assert filter_info.description == "Test Filter"
        assert filter_info.category == "test"
    
    def test_get_all_filters(self):
        """Test Abrufen aller Filter."""
        # Registriere mehrere Filter
        @register_filter("Filter1", {}, category="test")
        class Filter1(TestFilter):
            pass
        
        @register_filter("Filter2", {}, category="test")
        class Filter2(TestFilter):
            pass
        
        filters = registry.get_all_filters()
        assert len(filters) >= 2
        assert "Filter1" in filters
        assert "Filter2" in filters
    
    def test_get_filters_by_category(self):
        """Test Filter nach Kategorie abrufen."""
        @register_filter("CategoryFilter", {}, category="special")
        class CategoryFilter(TestFilter):
            pass
        
        filters = registry.get_filters_by_category("special")
        assert "CategoryFilter" in filters
        
        # Prüfe andere Kategorie
        other_filters = registry.get_filters_by_category("test")
        assert "CategoryFilter" not in other_filters
    
    def test_create_filter_instance(self):
        """Test Filter-Instanz erstellen."""
        @register_filter("InstanceFilter", {
            "test_param": {"default": 0.8}
        })
        class InstanceFilter(TestFilter):
            pass
        
        # Erstelle Instanz
        instance = registry.create_filter_instance("InstanceFilter", test_param=0.9)
        assert instance is not None
        assert instance.test_param == 0.9
        
        # Teste mit Standard-Parametern
        instance2 = registry.create_filter_instance("InstanceFilter")
        assert instance2.test_param == 0.8
    
    def test_validate_parameters(self):
        """Test Parameter-Validierung."""
        @register_filter("ValidationFilter", {
            "min_val": {"type": "float", "default": 0.0, "min": 0.0, "max": 1.0},
            "max_val": {"type": "float", "default": 1.0, "min": 0.0, "max": 1.0}
        })
        class ValidationFilter(TestFilter):
            pass
        
        # Gültige Parameter
        errors = registry.validate_parameters("ValidationFilter", {
            "min_val": 0.5,
            "max_val": 0.8
        })
        assert len(errors) == 0
        
        # Ungültige Parameter
        errors = registry.validate_parameters("ValidationFilter", {
            "min_val": 1.5,  # Zu hoch
            "max_val": -0.1   # Zu niedrig
        })
        assert len(errors) > 0
        assert any("min_val" in error for error in errors)
        assert any("max_val" in error for error in errors)
    
    def test_filter_not_found(self):
        """Test Verhalten bei nicht gefundenem Filter."""
        filter_info = registry.get_filter("NonExistentFilter")
        assert filter_info is None
        
        instance = registry.create_filter_instance("NonExistentFilter")
        assert instance is None
        
        errors = registry.validate_parameters("NonExistentFilter", {})
        assert len(errors) == 1
        assert "nicht gefunden" in errors[0]
    
    def test_filter_run(self, sample_frame_data):
        """Test Filter-Ausführung."""
        @register_filter("RunFilter", {})
        class RunFilter(TestFilter):
            def run(self, frame_data):
                return {
                    "passed": True,
                    "time_ms": 2.0,
                    "drop_reason": None,
                    "diag": {"processed": True}
                }
        
        instance = registry.create_filter_instance("RunFilter")
        result = instance.run(sample_frame_data)
        
        assert result["passed"] is True
        assert result["time_ms"] == 2.0
        assert result["diag"]["processed"] is True


class TestFilterParameter:
    """Tests für Filter-Parameter."""
    
    def test_filter_parameter_creation(self):
        """Test FilterParameter-Erstellung."""
        param = FilterParameter(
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
    
    def test_filter_parameter_validation(self):
        """Test Parameter-Validierung."""
        param = FilterParameter(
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


class TestBaseFilter:
    """Tests für BaseFilter."""
    
    def test_base_filter_initialization(self):
        """Test BaseFilter-Initialisierung."""
        @register_filter("InitFilter", {
            "param1": {"default": 1.0},
            "param2": {"default": "test"}
        })
        class InitFilter(TestFilter):
            pass
        
        instance = InitFilter(param1=2.0, param2="modified")
        assert instance.param1 == 2.0
        assert instance.param2 == "modified"
    
    def test_base_filter_default_parameters(self):
        """Test Standard-Parameter."""
        @register_filter("DefaultFilter", {
            "default_param": {"default": 42}
        })
        class DefaultFilter(TestFilter):
            pass
        
        instance = DefaultFilter()
        assert instance.default_param == 42
    
    def test_base_filter_abstract_methods(self):
        """Test abstrakte Methoden."""
        # BaseFilter kann nicht direkt instanziiert werden
        with pytest.raises(TypeError):
            BaseFilter()
        
        # Aber TestFilter (die BaseFilter implementiert) kann
        instance = TestFilter()
        assert instance is not None
