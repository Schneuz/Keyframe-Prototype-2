"""
Filter-Registry System für automatische Registrierung und Verwaltung von Filtern.

Dieses Modul ermöglicht es, Filter dynamisch zu registrieren und zu verwalten.
Filter können über Decorators registriert werden und haben ein einheitliches Interface.
"""

from typing import Dict, Any, List, Type, Optional, Callable
from dataclasses import dataclass
from abc import ABC, abstractmethod
import inspect
import importlib
import pkgutil
from pathlib import Path


@dataclass
class FilterParameter:
    """Beschreibt einen Filter-Parameter."""
    name: str
    type: str  # "float", "int", "bool", "str", "list"
    default: Any
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    description: str = ""
    options: Optional[List[Any]] = None  # Für Enum-ähnliche Parameter


@dataclass
class FilterInfo:
    """Metadaten für einen registrierten Filter."""
    name: str
    class_ref: Type
    parameters: Dict[str, FilterParameter]
    description: str = ""
    category: str = "general"


class BaseFilter(ABC):
    """Basisklasse für alle Filter."""
    
    def __init__(self, **kwargs):
        """Initialisiert den Filter mit den gegebenen Parametern."""
        for param_name, param_info in self.get_parameter_schema().items():
            value = kwargs.get(param_name, param_info.default)
            setattr(self, param_name, value)
    
    @abstractmethod
    def run(self, frame_data: Any) -> Dict[str, Any]:
        """
        Führt den Filter auf einem Frame aus.
        
        Args:
            frame_data: Das zu verarbeitende Frame (BGR-Array oder ähnlich)
            
        Returns:
            Dict mit Filter-Ergebnissen:
            - "passed": bool - ob der Filter bestanden wurde
            - "time_ms": float - Verarbeitungszeit in Millisekunden
            - "drop_reason": str - Grund für das Verwerfen (falls passed=False)
            - "diag": dict - Diagnose-Informationen
        """
        pass
    
    @classmethod
    @abstractmethod
    def get_parameter_schema(cls) -> Dict[str, FilterParameter]:
        """Gibt das Parameter-Schema für diesen Filter zurück."""
        pass
    
    @classmethod
    def get_name(cls) -> str:
        """Gibt den Namen des Filters zurück."""
        return cls.__name__


class FilterRegistry:
    """Zentrale Registry für alle verfügbaren Filter."""
    
    def __init__(self):
        self._filters: Dict[str, FilterInfo] = {}
        self._auto_discovery_enabled = True
    
    def register(self, name: str, parameters: Dict[str, Any] = None, 
                 description: str = "", category: str = "general") -> Callable:
        """
        Decorator zum Registrieren eines Filters.
        
        Args:
            name: Eindeutiger Name des Filters
            parameters: Parameter-Schema als Dict
            description: Beschreibung des Filters
            category: Kategorie des Filters
        """
        def decorator(filter_class: Type[BaseFilter]) -> Type[BaseFilter]:
            if not issubclass(filter_class, BaseFilter):
                raise ValueError(f"Filter {name} muss von BaseFilter erben")
            
            # Parameter-Schema aus der Klasse extrahieren
            param_schema = filter_class.get_parameter_schema()
            
            # Parameter aus Decorator-Argumenten überschreiben
            if parameters:
                for param_name, param_config in parameters.items():
                    if param_name in param_schema:
                        # Aktualisiere existierende Parameter
                        param_info = param_schema[param_name]
                        for key, value in param_config.items():
                            if hasattr(param_info, key):
                                setattr(param_info, key, value)
                    else:
                        # Erstelle neuen Parameter
                        param_schema[param_name] = FilterParameter(
                            name=param_name,
                            **param_config
                        )
            
            # Filter registrieren
            filter_info = FilterInfo(
                name=name,
                class_ref=filter_class,
                parameters=param_schema,
                description=description,
                category=category
            )
            
            self._filters[name] = filter_info
            return filter_class
        
        return decorator
    
    def get_filter(self, name: str) -> Optional[FilterInfo]:
        """Gibt Informationen über einen Filter zurück."""
        return self._filters.get(name)
    
    def get_all_filters(self) -> Dict[str, FilterInfo]:
        """Gibt alle registrierten Filter zurück."""
        return self._filters.copy()
    
    def get_filters_by_category(self, category: str) -> Dict[str, FilterInfo]:
        """Gibt alle Filter einer bestimmten Kategorie zurück."""
        return {name: info for name, info in self._filters.items() 
                if info.category == category}
    
    def create_filter_instance(self, name: str, **kwargs) -> Optional[BaseFilter]:
        """Erstellt eine Instanz eines Filters mit den gegebenen Parametern."""
        filter_info = self.get_filter(name)
        if not filter_info:
            return None
        
        try:
            return filter_info.class_ref(**kwargs)
        except Exception as e:
            print(f"Fehler beim Erstellen von Filter {name}: {e}")
            return None
    
    def validate_parameters(self, name: str, parameters: Dict[str, Any]) -> List[str]:
        """
        Validiert Parameter für einen Filter.
        
        Returns:
            Liste von Fehlermeldungen (leer wenn gültig)
        """
        filter_info = self.get_filter(name)
        if not filter_info:
            return [f"Filter '{name}' nicht gefunden"]
        
        errors = []
        schema = filter_info.parameters
        
        # Prüfe alle gegebenen Parameter
        for param_name, value in parameters.items():
            if param_name not in schema:
                errors.append(f"Unbekannter Parameter '{param_name}'")
                continue
            
            param_info = schema[param_name]
            
            # Typ-Validierung
            if param_info.type == "float":
                try:
                    float_val = float(value)
                    if param_info.min_value is not None and float_val < param_info.min_value:
                        errors.append(f"Parameter '{param_name}' muss >= {param_info.min_value} sein")
                    if param_info.max_value is not None and float_val > param_info.max_value:
                        errors.append(f"Parameter '{param_name}' muss <= {param_info.max_value} sein")
                except (ValueError, TypeError):
                    errors.append(f"Parameter '{param_name}' muss ein Float sein")
            
            elif param_info.type == "int":
                try:
                    int_val = int(value)
                    if param_info.min_value is not None and int_val < param_info.min_value:
                        errors.append(f"Parameter '{param_name}' muss >= {param_info.min_value} sein")
                    if param_info.max_value is not None and int_val > param_info.max_value:
                        errors.append(f"Parameter '{param_name}' muss <= {param_info.max_value} sein")
                except (ValueError, TypeError):
                    errors.append(f"Parameter '{param_name}' muss ein Integer sein")
            
            elif param_info.type == "bool":
                if not isinstance(value, bool):
                    errors.append(f"Parameter '{param_name}' muss ein Boolean sein")
            
            elif param_info.type == "list":
                if not isinstance(value, list):
                    errors.append(f"Parameter '{param_name}' muss eine Liste sein")
                if param_info.options and value not in param_info.options:
                    errors.append(f"Parameter '{param_name}' muss einer der Optionen {param_info.options} sein")
        
        # Prüfe fehlende erforderliche Parameter
        for param_name, param_info in schema.items():
            if param_name not in parameters and param_info.default is None:
                errors.append(f"Erforderlicher Parameter '{param_name}' fehlt")
        
        return errors
    
    def auto_discover_filters(self, package_path: str = None) -> None:
        """
        Automatische Entdeckung und Registrierung von Filtern.
        
        Lädt alle Module in einem Package und registriert Filter automatisch.
        """
        if not self._auto_discovery_enabled:
            return
        
        if package_path is None:
            # Standard-Pfad: backend/core/filters
            package_path = str(Path(__file__).parent)
        
        try:
            # Importiere alle Module im Package
            for importer, modname, ispkg in pkgutil.iter_modules([package_path]):
                if modname.startswith('_'):
                    continue  # Überspringe private Module
                
                try:
                    module = importlib.import_module(f"backend.core.filters.{modname}")
                    # Module wird automatisch registriert durch Decorators
                except Exception as e:
                    print(f"Fehler beim Laden von Filter-Modul {modname}: {e}")
        except Exception as e:
            print(f"Fehler bei der automatischen Filter-Entdeckung: {e}")


# Globale Registry-Instanz
registry = FilterRegistry()

# Convenience-Funktionen
def register_filter(name: str, parameters: Dict[str, Any] = None, 
                   description: str = "", category: str = "general"):
    """Convenience-Funktion für die Filter-Registrierung."""
    return registry.register(name, parameters, description, category)

def get_filter(name: str) -> Optional[FilterInfo]:
    """Convenience-Funktion zum Abrufen von Filter-Informationen."""
    return registry.get_filter(name)

def get_all_filters() -> Dict[str, FilterInfo]:
    """Convenience-Funktion zum Abrufen aller Filter."""
    return registry.get_all_filters()

def create_filter_instance(name: str, **kwargs) -> Optional[BaseFilter]:
    """Convenience-Funktion zum Erstellen von Filter-Instanzen."""
    return registry.create_filter_instance(name, **kwargs)
