"""
Triage-Block Implementierung mit mehreren Filtern und Drag-and-Drop Sortierung.
"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
import time
from .base import BlockConfig, BlockType, BaseBlock
from ..filters.registry import registry as filter_registry, BaseFilter


@dataclass
class FilterInstance:
    """Instanz eines Filters mit Parametern."""
    name: str
    enabled: bool = True
    parameters: Dict[str, Any] = field(default_factory=dict)
    order: int = 0  # Reihenfolge in der Filter-Kette
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "enabled": self.enabled,
            "parameters": self.parameters,
            "order": self.order
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'FilterInstance':
        return cls(
            name=data.get("name", ""),
            enabled=data.get("enabled", True),
            parameters=data.get("parameters", {}),
            order=data.get("order", 0)
        )


@dataclass
class TriageBlockConfig(BlockConfig):
    """Konfiguration für Triage-Blöcke."""
    type: BlockType = field(default=BlockType.FILTER, init=False)
    filters: List[FilterInstance] = field(default_factory=list)
    top_k_enabled: bool = False
    top_k: int = 0
    window_size: int = 1000
    top_k_window: int = 100
    skip_triage: bool = False  # Debug-Option
    
    def add_filter(self, filter_name: str, parameters: Dict[str, Any] = None, enabled: bool = True) -> bool:
        """
        Fügt einen Filter zur Triage hinzu.
        
        Args:
            filter_name: Name des Filters aus der Registry
            parameters: Filter-Parameter
            enabled: Ob der Filter aktiviert ist
            
        Returns:
            True wenn erfolgreich hinzugefügt
        """
        filter_info = filter_registry.get_filter(filter_name)
        if not filter_info:
            return False
        
        # Standard-Parameter aus Schema laden
        if parameters is None:
            parameters = {}
        
        for param_name, param_info in filter_info.parameters.items():
            if param_name not in parameters:
                parameters[param_name] = param_info.default
        
        # Validierung
        errors = filter_registry.validate_parameters(filter_name, parameters)
        if errors:
            print(f"Filter-Parameter ungültig: {errors}")
            return False
        
        # Filter-Instanz erstellen
        filter_instance = FilterInstance(
            name=filter_name,
            enabled=enabled,
            parameters=parameters,
            order=len(self.filters)
        )
        
        self.filters.append(filter_instance)
        return True
    
    def remove_filter(self, filter_name: str) -> bool:
        """Entfernt einen Filter aus der Triage."""
        original_count = len(self.filters)
        self.filters = [f for f in self.filters if f.name != filter_name]
        
        # Reihenfolge neu setzen
        for i, filter_instance in enumerate(self.filters):
            filter_instance.order = i
        
        return len(self.filters) < original_count
    
    def reorder_filters(self, new_order: List[str]) -> bool:
        """
        Ändert die Reihenfolge der Filter.
        
        Args:
            new_order: Liste der Filter-Namen in neuer Reihenfolge
            
        Returns:
            True wenn erfolgreich
        """
        if len(new_order) != len(self.filters):
            return False
        
        # Prüfe ob alle Filter-Namen vorhanden sind
        current_names = {f.name for f in self.filters}
        if set(new_order) != current_names:
            return False
        
        # Erstelle neue Reihenfolge
        new_filters = []
        for i, filter_name in enumerate(new_order):
            for filter_instance in self.filters:
                if filter_instance.name == filter_name:
                    filter_instance.order = i
                    new_filters.append(filter_instance)
                    break
        
        self.filters = new_filters
        return True
    
    def get_enabled_filters(self) -> List[FilterInstance]:
        """Gibt alle aktivierten Filter in der richtigen Reihenfolge zurück."""
        enabled = [f for f in self.filters if f.enabled]
        return sorted(enabled, key=lambda x: x.order)
    
    def to_dict(self) -> Dict[str, Any]:
        data = super().to_dict()
        data.update({
            "filters": [f.to_dict() for f in self.filters],
            "top_k_enabled": self.top_k_enabled,
            "top_k": self.top_k,
            "window_size": self.window_size,
            "top_k_window": self.top_k_window,
            "skip_triage": self.skip_triage,
        })
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TriageBlockConfig':
        base = super().from_dict(data)
        filters = [FilterInstance.from_dict(f) for f in data.get("filters", [])]
        
        return cls(
            id=base.id,
            name=base.name,
            description=base.description,
            enabled=base.enabled,
            position=base.position,
            filters=filters,
            top_k_enabled=data.get("top_k_enabled", False),
            top_k=data.get("top_k", 0),
            window_size=data.get("window_size", 1000),
            top_k_window=data.get("top_k_window", 100),
            skip_triage=data.get("skip_triage", False),
        )


class TriageBlock(BaseBlock):
    """Triage-Block mit mehreren Filtern."""
    
    def __init__(self, config: TriageBlockConfig):
        super().__init__(config)
        self.config: TriageBlockConfig = config
        self._filter_instances: List[BaseFilter] = []
        self._stats = {
            "total_frames": 0,
            "passed_frames": 0,
            "filter_stats": {}
        }
    
    def initialize(self) -> None:
        """Initialisiert den Triage-Block und alle Filter."""
        if self._initialized:
            return
        
        self._filter_instances = []
        
        # Erstelle Filter-Instanzen
        for filter_instance in self.config.get_enabled_filters():
            try:
                filter_obj = filter_registry.create_filter_instance(
                    filter_instance.name, 
                    **filter_instance.parameters
                )
                if filter_obj:
                    self._filter_instances.append(filter_obj)
                    self._stats["filter_stats"][filter_instance.name] = {
                        "total": 0,
                        "passed": 0,
                        "time_ms": 0.0
                    }
                else:
                    print(f"Fehler beim Erstellen von Filter {filter_instance.name}")
            except Exception as e:
                print(f"Fehler beim Initialisieren von Filter {filter_instance.name}: {e}")
        
        self._initialized = True
    
    def process(self, frame_data: Any) -> Dict[str, Any]:
        """
        Verarbeitet einen Frame durch alle Filter.
        
        Args:
            frame_data: Frame-Daten (BGR-Array)
            
        Returns:
            Dict mit Verarbeitungsergebnissen
        """
        if not self._initialized:
            self.initialize()
        
        # Debug-Modus: Überspringe alle Filter
        if self.config.skip_triage:
            return {
                "passed": True,
                "time_ms": 0.0,
                "drop_reason": None,
                "filter_results": [],
                "total_filters": 0
            }
        
        start_time = time.perf_counter()
        self._stats["total_frames"] += 1
        
        filter_results = []
        passed = True
        drop_reason = None
        
        # Führe alle Filter in der konfigurierten Reihenfolge aus
        for i, filter_obj in enumerate(self._filter_instances):
            try:
                result = filter_obj.run(frame_data)
                filter_results.append(result)
                
                # Update Statistiken
                filter_name = self.config.get_enabled_filters()[i].name
                self._stats["filter_stats"][filter_name]["total"] += 1
                self._stats["filter_stats"][filter_name]["time_ms"] += result.get("time_ms", 0.0)
                
                if not result.get("passed", False):
                    passed = False
                    drop_reason = result.get("drop_reason", f"failed_filter_{i}")
                    break
                else:
                    self._stats["filter_stats"][filter_name]["passed"] += 1
                    
            except Exception as e:
                print(f"Fehler in Filter {i}: {e}")
                passed = False
                drop_reason = f"filter_error_{i}"
                break
        
        if passed:
            self._stats["passed_frames"] += 1
        
        total_time = (time.perf_counter() - start_time) * 1000.0
        
        return {
            "passed": passed,
            "time_ms": total_time,
            "drop_reason": drop_reason,
            "filter_results": filter_results,
            "total_filters": len(self._filter_instances)
        }
    
    def get_status(self) -> Dict[str, Any]:
        """Gibt den aktuellen Status des Triage-Blocks zurück."""
        if not self._initialized:
            return {"initialized": False}
        
        # Berechne Pass-Rate
        total = self._stats["total_frames"]
        passed = self._stats["passed_frames"]
        pass_rate = (passed / total * 100) if total > 0 else 0.0
        
        # Filter-spezifische Statistiken
        filter_stats = {}
        for filter_name, stats in self._stats["filter_stats"].items():
            filter_total = stats["total"]
            filter_passed = stats["passed"]
            filter_pass_rate = (filter_passed / filter_total * 100) if filter_total > 0 else 0.0
            avg_time = (stats["time_ms"] / filter_total) if filter_total > 0 else 0.0
            
            filter_stats[filter_name] = {
                "total": filter_total,
                "passed": filter_passed,
                "pass_rate": filter_pass_rate,
                "avg_time_ms": avg_time
            }
        
        return {
            "initialized": True,
            "total_frames": total,
            "passed_frames": passed,
            "pass_rate": pass_rate,
            "filter_stats": filter_stats,
            "enabled_filters": len(self._filter_instances),
            "total_filters": len(self.config.filters)
        }
    
    def get_filter_list(self) -> List[Dict[str, Any]]:
        """Gibt die Liste der konfigurierten Filter zurück."""
        return [f.to_dict() for f in self.config.filters]
    
    def update_filter_parameters(self, filter_name: str, parameters: Dict[str, Any]) -> bool:
        """
        Aktualisiert die Parameter eines Filters.
        
        Args:
            filter_name: Name des Filters
            parameters: Neue Parameter
            
        Returns:
            True wenn erfolgreich
        """
        # Finde den Filter
        filter_instance = None
        for f in self.config.filters:
            if f.name == filter_name:
                filter_instance = f
                break
        
        if not filter_instance:
            return False
        
        # Validiere Parameter
        errors = filter_registry.validate_parameters(filter_name, parameters)
        if errors:
            print(f"Filter-Parameter ungültig: {errors}")
            return False
        
        # Aktualisiere Parameter
        filter_instance.parameters.update(parameters)
        
        # Re-initialisiere den Block
        self._initialized = False
        self.initialize()
        
        return True
