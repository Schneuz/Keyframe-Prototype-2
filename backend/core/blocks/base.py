"""
Basisklassen für Pipeline-Blöcke.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from enum import Enum
import uuid


class BlockType(Enum):
    """Typen von Pipeline-Blöcken."""
    SOURCE = "source"
    DOWNSCALE = "downscale"
    FILTER = "filter"
    AI = "ai"
    BATCH_ANALYZER = "batch_analyzer"
    AUDIO_PEAK = "audio_peak"
    EXPORT = "export"
    ANALYSIS_LIMIT = "analysis_limit"


@dataclass
class BlockConfig:
    """Basisklasse für alle Block-Konfigurationen."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    type: BlockType = BlockType.SOURCE
    name: str = ""
    description: str = ""
    enabled: bool = True
    position: tuple[int, int] = (0, 0)  # Für UI-Layout

    def to_dict(self) -> Dict[str, Any]:
        """Serialisiert die Konfiguration zu einem Dictionary."""
        return {
            "id": self.id,
            "type": self.type.value,
            "name": self.name,
            "description": self.description,
            "enabled": self.enabled,
            "position": self.position,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BlockConfig':
        """Erstellt eine Konfiguration aus einem Dictionary."""
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            name=data.get("name", ""),
            description=data.get("description", ""),
            enabled=data.get("enabled", True),
            position=tuple(data.get("position", (0, 0))),
        )


class BaseBlock(ABC):
    """Basisklasse für alle Pipeline-Blöcke."""
    
    def __init__(self, config: BlockConfig):
        self.config = config
        self._initialized = False
    
    @abstractmethod
    def initialize(self) -> None:
        """Initialisiert den Block."""
        pass
    
    @abstractmethod
    def process(self, data: Any) -> Any:
        """Verarbeitet die Eingabedaten."""
        pass
    
    @abstractmethod
    def get_status(self) -> Dict[str, Any]:
        """Gibt den aktuellen Status des Blocks zurück."""
        pass
    
    def is_enabled(self) -> bool:
        """Prüft ob der Block aktiviert ist."""
        return self.config.enabled
    
    def get_id(self) -> str:
        """Gibt die ID des Blocks zurück."""
        return self.config.id
    
    def get_type(self) -> BlockType:
        """Gibt den Typ des Blocks zurück."""
        return self.config.type
