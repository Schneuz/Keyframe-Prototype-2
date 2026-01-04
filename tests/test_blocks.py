"""
Tests für das Block-System.
"""

import pytest
from backend.core.blocks.base import BlockType, BlockConfig, BaseBlock
from backend.core.blocks.triage import TriageBlockConfig, TriageBlock, FilterInstance


class TestBlock(BaseBlock):
    """Test-Block für Unit-Tests."""
    
    def initialize(self):
        self._initialized = True
    
    def process(self, data):
        return {"processed": True, "data": data}
    
    def get_status(self):
        return {"initialized": self._initialized}


class TestBlockSystem:
    """Tests für das Block-System."""
    
    def test_block_type_enum(self):
        """Test BlockType-Enum."""
        assert BlockType.SOURCE.value == "source"
        assert BlockType.DOWNSCALE.value == "downscale"
        assert BlockType.FILTER.value == "filter"
        assert BlockType.AI.value == "ai"
        assert BlockType.EXPORT.value == "export"
        assert BlockType.ANALYSIS_LIMIT.value == "analysis_limit"
    
    def test_block_config_creation(self):
        """Test BlockConfig-Erstellung."""
        config = BlockConfig(
            type=BlockType.SOURCE,
            name="Test Block",
            description="Test Description",
            enabled=True,
            position=(0, 0)
        )
        
        assert config.type == BlockType.SOURCE
        assert config.name == "Test Block"
        assert config.description == "Test Description"
        assert config.enabled is True
        assert config.position == (0, 0)
        assert config.id is not None  # Auto-generiert
    
    def test_block_config_serialization(self):
        """Test BlockConfig-Serialisierung."""
        config = BlockConfig(
            type=BlockType.FILTER,
            name="Serialization Test",
            enabled=False
        )
        
        # Zu Dict
        config_dict = config.to_dict()
        assert config_dict["type"] == "filter"
        assert config_dict["name"] == "Serialization Test"
        assert config_dict["enabled"] is False
        assert "id" in config_dict
        
        # Von Dict
        restored_config = BlockConfig.from_dict(config_dict)
        assert restored_config.type == BlockType.FILTER
        assert restored_config.name == "Serialization Test"
        assert restored_config.enabled is False
        assert restored_config.id == config.id
    
    def test_base_block(self):
        """Test BaseBlock-Funktionalität."""
        config = BlockConfig(
            type=BlockType.SOURCE,
            name="Test Block"
        )
        
        block = TestBlock(config)
        assert block.config == config
        assert block.get_id() == config.id
        assert block.get_type() == BlockType.SOURCE
        assert block.is_enabled() is True
        
        # Teste Initialisierung
        assert block._initialized is False
        block.initialize()
        assert block._initialized is True
        
        # Teste Verarbeitung
        result = block.process("test_data")
        assert result["processed"] is True
        assert result["data"] == "test_data"
        
        # Teste Status
        status = block.get_status()
        assert status["initialized"] is True


class TestTriageBlockConfig:
    """Tests für TriageBlockConfig."""
    
    def test_triage_config_creation(self):
        """Test TriageBlockConfig-Erstellung."""
        config = TriageBlockConfig(
            name="Test Triage",
            description="Test Description"
        )
        
        assert config.name == "Test Triage"
        assert config.description == "Test Description"
        assert config.type == BlockType.FILTER
        assert config.filters == []
        assert config.top_k_enabled is False
        assert config.top_k == 0
    
    def test_add_filter(self):
        """Test Filter hinzufügen."""
        config = TriageBlockConfig(name="Filter Test")
        
        # Mock Filter-Info für Registry
        from backend.core.filters.registry import registry
        from backend.core.filters.registry import FilterParameter
        
        # Temporär Filter registrieren
        class MockFilter:
            @classmethod
            def get_parameter_schema(cls):
                return {
                    "min_y": FilterParameter(
                        name="min_y",
                        type="float",
                        default=10.0,
                        min_value=0.0,
                        max_value=255.0
                    )
                }
        
        # Simuliere Filter in Registry
        registry._filters["TestFilter"] = type('FilterInfo', (), {
            'parameters': MockFilter.get_parameter_schema()
        })()
        
        # Füge Filter hinzu
        success = config.add_filter("TestFilter", {"min_y": 15.0})
        assert success is True
        assert len(config.filters) == 1
        assert config.filters[0].name == "TestFilter"
        assert config.filters[0].parameters["min_y"] == 15.0
        assert config.filters[0].order == 0
    
    def test_remove_filter(self):
        """Test Filter entfernen."""
        config = TriageBlockConfig(name="Remove Test")
        
        # Füge Filter hinzu
        config.add_filter("TestFilter1", {})
        config.add_filter("TestFilter2", {})
        assert len(config.filters) == 2
        
        # Entferne Filter
        success = config.remove_filter("TestFilter1")
        assert success is True
        assert len(config.filters) == 1
        assert config.filters[0].name == "TestFilter2"
        assert config.filters[0].order == 0  # Reihenfolge neu gesetzt
    
    def test_reorder_filters(self):
        """Test Filter-Reihenfolge ändern."""
        config = TriageBlockConfig(name="Reorder Test")
        
        # Füge Filter hinzu
        config.add_filter("Filter1", {})
        config.add_filter("Filter2", {})
        config.add_filter("Filter3", {})
        
        # Ändere Reihenfolge
        new_order = ["Filter3", "Filter1", "Filter2"]
        success = config.reorder_filters(new_order)
        assert success is True
        
        # Prüfe neue Reihenfolge
        assert config.filters[0].name == "Filter3"
        assert config.filters[0].order == 0
        assert config.filters[1].name == "Filter1"
        assert config.filters[1].order == 1
        assert config.filters[2].name == "Filter2"
        assert config.filters[2].order == 2
    
    def test_get_enabled_filters(self):
        """Test aktivierte Filter abrufen."""
        config = TriageBlockConfig(name="Enabled Test")
        
        # Füge Filter hinzu
        config.add_filter("Filter1", {})
        config.add_filter("Filter2", {})
        config.add_filter("Filter3", {})
        
        # Deaktiviere einen Filter
        config.filters[1].enabled = False
        
        enabled_filters = config.get_enabled_filters()
        assert len(enabled_filters) == 2
        assert enabled_filters[0].name == "Filter1"
        assert enabled_filters[1].name == "Filter3"
    
    def test_triage_config_serialization(self):
        """Test TriageBlockConfig-Serialisierung."""
        config = TriageBlockConfig(
            name="Serialization Test",
            top_k_enabled=True,
            top_k=50
        )
        
        # Füge Filter hinzu
        config.add_filter("TestFilter", {"param": 1.0})
        
        # Zu Dict
        config_dict = config.to_dict()
        assert config_dict["name"] == "Serialization Test"
        assert config_dict["top_k_enabled"] is True
        assert config_dict["top_k"] == 50
        assert len(config_dict["filters"]) == 1
        assert config_dict["filters"][0]["name"] == "TestFilter"
        
        # Von Dict
        restored_config = TriageBlockConfig.from_dict(config_dict)
        assert restored_config.name == "Serialization Test"
        assert restored_config.top_k_enabled is True
        assert restored_config.top_k == 50
        assert len(restored_config.filters) == 1
        assert restored_config.filters[0].name == "TestFilter"


class TestFilterInstance:
    """Tests für FilterInstance."""
    
    def test_filter_instance_creation(self):
        """Test FilterInstance-Erstellung."""
        instance = FilterInstance(
            name="TestFilter",
            enabled=True,
            parameters={"param1": 1.0, "param2": "test"},
            order=0
        )
        
        assert instance.name == "TestFilter"
        assert instance.enabled is True
        assert instance.parameters == {"param1": 1.0, "param2": "test"}
        assert instance.order == 0
    
    def test_filter_instance_serialization(self):
        """Test FilterInstance-Serialisierung."""
        instance = FilterInstance(
            name="SerializationFilter",
            enabled=False,
            parameters={"test_param": 42},
            order=5
        )
        
        # Zu Dict
        instance_dict = instance.to_dict()
        assert instance_dict["name"] == "SerializationFilter"
        assert instance_dict["enabled"] is False
        assert instance_dict["parameters"]["test_param"] == 42
        assert instance_dict["order"] == 5
        
        # Von Dict
        restored_instance = FilterInstance.from_dict(instance_dict)
        assert restored_instance.name == "SerializationFilter"
        assert restored_instance.enabled is False
        assert restored_instance.parameters["test_param"] == 42
        assert restored_instance.order == 5


class TestTriageBlock:
    """Tests für TriageBlock."""
    
    def test_triage_block_creation(self):
        """Test TriageBlock-Erstellung."""
        config = TriageBlockConfig(name="Test Triage")
        block = TriageBlock(config)
        
        assert block.config == config
        assert block._initialized is False
        assert block._stats["total_frames"] == 0
        assert block._stats["passed_frames"] == 0
    
    def test_triage_block_initialization(self):
        """Test TriageBlock-Initialisierung."""
        config = TriageBlockConfig(name="Init Test")
        block = TriageBlock(config)
        
        # Mock Filter für Registry
        from backend.core.filters.registry import registry
        from backend.core.filters.registry import FilterParameter
        
        class MockFilter:
            def __init__(self, **kwargs):
                pass
            
            def run(self, frame_data):
                return {
                    "passed": True,
                    "time_ms": 1.0,
                    "drop_reason": None,
                    "diag": {}
                }
            
            @classmethod
            def get_parameter_schema(cls):
                return {
                    "test_param": FilterParameter(
                        name="test_param",
                        type="float",
                        default=1.0
                    )
                }
        
        # Simuliere Filter in Registry
        registry._filters["MockFilter"] = type('FilterInfo', (), {
            'parameters': MockFilter.get_parameter_schema()
        })()
        
        # Füge Filter hinzu
        config.add_filter("MockFilter", {})
        
        # Initialisiere Block
        block.initialize()
        assert block._initialized is True
        assert len(block._filter_instances) == 1
    
    def test_triage_block_skip_mode(self):
        """Test Triage-Block im Skip-Modus."""
        config = TriageBlockConfig(name="Skip Test", skip_triage=True)
        block = TriageBlock(config)
        
        # Teste Verarbeitung im Skip-Modus
        result = block.process("test_frame")
        assert result["passed"] is True
        assert result["time_ms"] == 0.0
        assert result["drop_reason"] is None
        assert result["total_filters"] == 0
    
    def test_triage_block_status(self):
        """Test TriageBlock-Status."""
        config = TriageBlockConfig(name="Status Test")
        block = TriageBlock(config)
        
        # Status vor Initialisierung
        status = block.get_status()
        assert status["initialized"] is False
        
        # Initialisiere und teste Status
        block.initialize()
        status = block.get_status()
        assert status["initialized"] is True
        assert status["total_frames"] == 0
        assert status["passed_frames"] == 0
        assert status["pass_rate"] == 0.0
        assert status["enabled_filters"] == 0
        assert status["total_filters"] == 0
    
    def test_triage_block_filter_list(self):
        """Test Filter-Liste abrufen."""
        config = TriageBlockConfig(name="Filter List Test")
        block = TriageBlock(config)
        
        # Füge Filter hinzu
        config.add_filter("Filter1", {"param": 1.0})
        config.add_filter("Filter2", {"param": 2.0})
        
        filter_list = block.get_filter_list()
        assert len(filter_list) == 2
        assert filter_list[0]["name"] == "Filter1"
        assert filter_list[1]["name"] == "Filter2"
