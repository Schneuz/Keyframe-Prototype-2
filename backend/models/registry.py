"""
Modell-Registry System für automatische Registrierung und Verwaltung von AI-Modellen.

Dieses Modul ermöglicht es, AI-Modelle dynamisch zu registrieren und zu verwalten.
Modelle können über Decorators registriert werden und haben ein einheitliches Interface.
"""

from typing import Dict, Any, List, Type, Optional, Callable, Union
from dataclasses import dataclass
from abc import ABC, abstractmethod
import torch
import torch.nn as nn
import time
from pathlib import Path

# Optionales onnxruntime: zur Laufzeit optional, kein statischer Import
ort = None  # wird nur für Provider-Check verwendet


@dataclass
class ModelParameter:
    """Beschreibt einen Modell-Parameter."""
    name: str
    type: str  # "float", "int", "bool", "str", "list"
    default: Any
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    description: str = ""
    options: Optional[List[Any]] = None  # Für Enum-ähnliche Parameter


@dataclass
class ModelInfo:
    """Metadaten für ein registriertes Modell."""
    name: str
    class_ref: Type
    parameters: Dict[str, ModelParameter]
    description: str = ""
    category: str = "general"
    device: str = "auto"  # "auto", "cpu", "cuda"
    memory_usage_mb: Optional[int] = None


class BaseModel(ABC):
    """Basisklasse für alle AI-Modelle."""
    
    def __init__(self, device: str = "auto", **kwargs):
        """
        Initialisiert das Modell mit den gegebenen Parametern.
        
        Args:
            device: Device für das Modell ("auto", "cpu", "cuda")
            **kwargs: Modell-spezifische Parameter
        """
        # Device-Setup (vendor-agnostisch)
        self.device = self._resolve_device(device)
        
        # Parameter setzen
        for param_name, param_info in self.get_parameter_schema().items():
            value = kwargs.get(param_name, param_info.default)
            setattr(self, param_name, value)
        
        # Modell initialisieren
        self._model = None
        self._initialized = False

    @staticmethod
    def _resolve_device(device: str) -> str:
        """Löst das gewünschte Device in eine interne Repräsentation auf.
        Zulässige Werte: "auto", "cpu", "cuda", "dml", "rocm".
        - auto: cuda falls verfügbar, sonst cpu
        - dml: DirectML/ONNX (fällt auf cpu zurück, wenn ORT/DML nicht da)
        - rocm: wird als "cuda"/GPU-Pfad behandelt, falls PyTorch ROCm bereitstellt
        """
        dev = (device or "auto").lower()
        if dev == "auto":
            return "cuda" if torch.cuda.is_available() else "cpu"
        if dev in ("cuda", "cpu"):
            return dev
        if dev == "rocm":
            # PyTorch ROCm meldet sich häufig als CUDA-kompatibel; wir leiten auf GPU-Pfad
            return "cuda" if torch.cuda.is_available() else "cpu"
        if dev == "dml":
            # ONNX Runtime mit DirectML – eigentliche Providerwahl passiert im ONNX-Wrapper
            return "dml" if ort is not None else ("cuda" if torch.cuda.is_available() else "cpu")
        return "cpu"
    
    @abstractmethod
    def _create_model(self) -> nn.Module:
        """Erstellt das PyTorch-Modell."""
        pass
    
    @abstractmethod
    def _preprocess(self, batch: torch.Tensor) -> torch.Tensor:
        """Preprocessing für die Eingabe."""
        pass
    
    @abstractmethod
    def _postprocess(self, output: torch.Tensor) -> Dict[str, Any]:
        """Postprocessing für die Ausgabe."""
        pass
    
    def initialize(self) -> None:
        """Initialisiert das Modell."""
        if self._initialized:
            return
        
        self._model = self._create_model()
        self._model = self._model.to(self.device)
        self._model.eval()
        self._initialized = True
    
    def infer(self, batch: Union[torch.Tensor, List[torch.Tensor]]) -> Dict[str, Any]:
        """
        Führt Inferenz auf einem Batch von Frames aus.
        
        Args:
            batch: Batch von Frames (Tensor oder Liste von Tensoren)
            
        Returns:
            Dict mit Inferenz-Ergebnissen:
            - "scores": Tensor - Scores für jeden Frame
            - "predictions": Tensor - Vorhersagen
            - "features": Optional[Tensor] - Features falls verfügbar
            - "time_ms": float - Inferenz-Zeit in Millisekunden
        """
        if not self._initialized:
            self.initialize()
        
        start_time = time.perf_counter()
        
        # Batch zu Tensor konvertieren falls nötig
        if isinstance(batch, list):
            batch = torch.stack(batch)
        
        # Preprocessing
        processed_batch = self._preprocess(batch)
        
        # Inferenz
        with torch.inference_mode():
            output = self._model(processed_batch)
        
        # Postprocessing
        result = self._postprocess(output)
        result["time_ms"] = (time.perf_counter() - start_time) * 1000.0
        
        return result


class OnnxBaseModel(BaseModel):
    """Basisklasse für ONNX-Modelle mit Provider-Auswahl (DML/CUDA/CPU)."""

    def __init__(self, device: str = "auto", **kwargs):
        super().__init__(device=device, **kwargs)
        self._session = None
        self._input_name = None

    def _create_model(self) -> nn.Module:  # type: ignore[override]
        """Nicht genutzt – ONNX verwendet InferenceSession statt nn.Module."""
        return nn.Identity()

    def _create_session(self) -> Optional[Any]:
        raise NotImplementedError("ONNX-Modelle müssen _create_session implementieren")

    def _preprocess(self, batch: torch.Tensor) -> torch.Tensor:  # abstract in BaseModel
        raise NotImplementedError

    def _postprocess(self, output):  # type: ignore[override]
        raise NotImplementedError

    def initialize(self) -> None:  # type: ignore[override]
        if self._initialized:
            return
        if ort is None:
            raise RuntimeError("onnxruntime ist nicht installiert")
        self._session = self._create_session()
        if self._session is None:
            raise RuntimeError("ONNX Session konnte nicht erstellt werden")
        # Eingangsname bestimmen
        self._input_name = self._session.get_inputs()[0].name
        self._initialized = True

    def infer(self, batch: Union[torch.Tensor, List[torch.Tensor]]):  # type: ignore[override]
        if not self._initialized:
            self.initialize()
        start_time = time.perf_counter()
        if isinstance(batch, list):
            batch = torch.stack(batch)
        processed = self._preprocess(batch)
        # Torch -> NumPy (NCHW)
        input_np = processed.detach().cpu().numpy()
        outputs = self._session.run(None, {self._input_name: input_np})
        result = self._postprocess(outputs)
        result["time_ms"] = (time.perf_counter() - start_time) * 1000.0
        return result

    @staticmethod
    def preferred_providers(target: str = "auto") -> List[str]:
        """Provider-Priorität für ONNX Runtime.
        - dml → [DmlExecutionProvider, CPU]
        - cuda → [CUDAExecutionProvider, CPU]
        - cpu/auto → [CPUExecutionProvider]
        """
        tgt = (target or "auto").lower()
        providers: List[str] = []
        if tgt == "dml":
            providers = ["DmlExecutionProvider", "CPUExecutionProvider"]
        elif tgt == "cuda":
            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        else:
            providers = ["CPUExecutionProvider"]
        # Filter nach verfügbaren Providern
        if ort is not None:
            available = set(ort.get_available_providers())
            providers = [p for p in providers if p in available]
            if not providers:
                providers = ["CPUExecutionProvider"]
        return providers
    
    @classmethod
    @abstractmethod
    def get_parameter_schema(cls) -> Dict[str, ModelParameter]:
        """Gibt das Parameter-Schema für dieses Modell zurück."""
        pass
    
    @classmethod
    def get_name(cls) -> str:
        """Gibt den Namen des Modells zurück."""
        return cls.__name__
    
    def get_memory_usage(self) -> int:
        """Gibt den geschätzten Speicherverbrauch in MB zurück."""
        if not self._initialized:
            return 0
        
        total_params = sum(p.numel() for p in self._model.parameters())
        # Grobe Schätzung: 4 Bytes pro Parameter (float32)
        return total_params * 4 // (1024 * 1024)


class ModelRegistry:
    """Zentrale Registry für alle verfügbaren AI-Modelle."""
    
    def __init__(self):
        self._models: Dict[str, ModelInfo] = {}
        self._loaded_models: Dict[str, BaseModel] = {}
    
    def register(self, name: str, parameters: Dict[str, Any] = None, 
                 description: str = "", category: str = "general",
                 device: str = "auto", memory_usage_mb: Optional[int] = None) -> Callable:
        """
        Decorator zum Registrieren eines Modells.
        
        Args:
            name: Eindeutiger Name des Modells
            parameters: Parameter-Schema als Dict
            description: Beschreibung des Modells
            category: Kategorie des Modells
            device: Standard-Device für das Modell
            memory_usage_mb: Geschätzter Speicherverbrauch in MB
        """
        def decorator(model_class: Type[BaseModel]) -> Type[BaseModel]:
            if not issubclass(model_class, BaseModel):
                raise ValueError(f"Modell {name} muss von BaseModel erben")
            
            # Parameter-Schema aus der Klasse extrahieren
            param_schema = model_class.get_parameter_schema()
            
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
                        param_schema[param_name] = ModelParameter(
                            name=param_name,
                            **param_config
                        )
            
            # Modell registrieren
            model_info = ModelInfo(
                name=name,
                class_ref=model_class,
                parameters=param_schema,
                description=description,
                category=category,
                device=device,
                memory_usage_mb=memory_usage_mb
            )
            
            self._models[name] = model_info
            return model_class
        
        return decorator
    
    def get_model(self, name: str) -> Optional[ModelInfo]:
        """Gibt Informationen über ein Modell zurück."""
        return self._models.get(name)
    
    def get_all_models(self) -> Dict[str, ModelInfo]:
        """Gibt alle registrierten Modelle zurück."""
        return self._models.copy()
    
    def get_models_by_category(self, category: str) -> Dict[str, ModelInfo]:
        """Gibt alle Modelle einer bestimmten Kategorie zurück."""
        return {name: info for name, info in self._models.items() 
                if info.category == category}
    
    def create_model_instance(self, name: str, device: str = "auto", **kwargs) -> Optional[BaseModel]:
        """Erstellt eine Instanz eines Modells mit den gegebenen Parametern."""
        model_info = self.get_model(name)
        if not model_info:
            return None
        
        try:
            return model_info.class_ref(device=device, **kwargs)
        except Exception as e:
            print(f"Fehler beim Erstellen von Modell {name}: {e}")
            return None
    
    def load_model(self, name: str, device: str = "auto", **kwargs) -> Optional[BaseModel]:
        """
        Lädt ein Modell und behält es im Speicher.
        
        Args:
            name: Name des Modells
            device: Device für das Modell
            **kwargs: Modell-Parameter
            
        Returns:
            Geladenes Modell oder None bei Fehler
        """
        if name in self._loaded_models:
            return self._loaded_models[name]
        
        model = self.create_model_instance(name, device, **kwargs)
        if model:
            model.initialize()
            self._loaded_models[name] = model
        
        return model
    
    def unload_model(self, name: str) -> bool:
        """
        Entlädt ein Modell aus dem Speicher.
        
        Args:
            name: Name des Modells
            
        Returns:
            True wenn erfolgreich entladen
        """
        if name in self._loaded_models:
            del self._loaded_models[name]
            return True
        return False
    
    def get_loaded_models(self) -> Dict[str, BaseModel]:
        """Gibt alle geladenen Modelle zurück."""
        return self._loaded_models.copy()
    
    def get_total_memory_usage(self) -> int:
        """Gibt den gesamten Speicherverbrauch aller geladenen Modelle zurück."""
        total = 0
        for model in self._loaded_models.values():
            total += model.get_memory_usage()
        return total
    
    def validate_parameters(self, name: str, parameters: Dict[str, Any]) -> List[str]:
        """
        Validiert Parameter für ein Modell.
        
        Returns:
            Liste von Fehlermeldungen (leer wenn gültig)
        """
        model_info = self.get_model(name)
        if not model_info:
            return [f"Modell '{name}' nicht gefunden"]
        
        errors = []
        schema = model_info.parameters
        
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


# Globale Registry-Instanz
registry = ModelRegistry()

# Convenience-Funktionen
def register_model(name: str, parameters: Dict[str, Any] = None, 
                  description: str = "", category: str = "general",
                  device: str = "auto", memory_usage_mb: Optional[int] = None):
    """Convenience-Funktion für die Modell-Registrierung."""
    return registry.register(name, parameters, description, category, device, memory_usage_mb)

def get_model(name: str) -> Optional[ModelInfo]:
    """Convenience-Funktion zum Abrufen von Modell-Informationen."""
    return registry.get_model(name)

def get_all_models() -> Dict[str, ModelInfo]:
    """Convenience-Funktion zum Abrufen aller Modelle."""
    return registry.get_all_models()

def create_model_instance(name: str, device: str = "auto", **kwargs) -> Optional[BaseModel]:
    """Convenience-Funktion zum Erstellen von Modell-Instanzen."""
    return registry.create_model_instance(name, device, **kwargs)

def load_model(name: str, device: str = "auto", **kwargs) -> Optional[BaseModel]:
    """Convenience-Funktion zum Laden von Modellen."""
    return registry.load_model(name, device, **kwargs)
