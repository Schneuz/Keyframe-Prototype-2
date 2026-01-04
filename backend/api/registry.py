"""
API-Endpoints für Filter- und Modell-Registry.
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Dict, Any, List, Optional
from pydantic import BaseModel

from ..core.filters.registry import registry as filter_registry
from ..models.registry import registry as model_registry

router = APIRouter(prefix="/api", tags=["registry"])


# Pydantic Models für API-Requests/Responses
class FilterParameterSchema(BaseModel):
    name: str
    type: str
    default: Any
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    description: str = ""
    options: Optional[List[Any]] = None


class FilterInfoResponse(BaseModel):
    name: str
    parameters: Dict[str, FilterParameterSchema]
    description: str = ""
    category: str = "general"


class ModelParameterSchema(BaseModel):
    name: str
    type: str
    default: Any
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    description: str = ""
    options: Optional[List[Any]] = None


class ModelInfoResponse(BaseModel):
    name: str
    parameters: Dict[str, ModelParameterSchema]
    description: str = ""
    category: str = "general"
    device: str = "auto"
    memory_usage_mb: Optional[int] = None


class ParameterValidationRequest(BaseModel):
    parameters: Dict[str, Any]


class ParameterValidationResponse(BaseModel):
    valid: bool
    errors: List[str]


# Filter Registry Endpoints
@router.get("/filters/available", response_model=Dict[str, FilterInfoResponse])
async def get_available_filters():
    """Gibt alle verfügbaren Filter zurück."""
    try:
        filters = filter_registry.get_all_filters()
        result = {}
        
        for name, filter_info in filters.items():
            # Konvertiere FilterParameter zu Pydantic-Modell
            parameters = {}
            for param_name, param_info in filter_info.parameters.items():
                parameters[param_name] = FilterParameterSchema(
                    name=param_info.name,
                    type=param_info.type,
                    default=param_info.default,
                    min_value=param_info.min_value,
                    max_value=param_info.max_value,
                    description=param_info.description,
                    options=param_info.options
                )
            
            result[name] = FilterInfoResponse(
                name=filter_info.name,
                parameters=parameters,
                description=filter_info.description,
                category=filter_info.category
            )
        
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Laden der Filter: {str(e)}")


@router.get("/filters/{filter_name}/schema", response_model=FilterInfoResponse)
async def get_filter_schema(filter_name: str):
    """Gibt das Schema für einen spezifischen Filter zurück."""
    try:
        filter_info = filter_registry.get_filter(filter_name)
        if not filter_info:
            raise HTTPException(status_code=404, detail=f"Filter '{filter_name}' nicht gefunden")
        
        # Konvertiere FilterParameter zu Pydantic-Modell
        parameters = {}
        for param_name, param_info in filter_info.parameters.items():
            parameters[param_name] = FilterParameterSchema(
                name=param_info.name,
                type=param_info.type,
                default=param_info.default,
                min_value=param_info.min_value,
                max_value=param_info.max_value,
                description=param_info.description,
                options=param_info.options
            )
        
        return FilterInfoResponse(
            name=filter_info.name,
            parameters=parameters,
            description=filter_info.description,
            category=filter_info.category
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Laden des Filter-Schemas: {str(e)}")


@router.get("/filters/category/{category}", response_model=Dict[str, FilterInfoResponse])
async def get_filters_by_category(category: str):
    """Gibt alle Filter einer bestimmten Kategorie zurück."""
    try:
        filters = filter_registry.get_filters_by_category(category)
        result = {}
        
        for name, filter_info in filters.items():
            # Konvertiere FilterParameter zu Pydantic-Modell
            parameters = {}
            for param_name, param_info in filter_info.parameters.items():
                parameters[param_name] = FilterParameterSchema(
                    name=param_info.name,
                    type=param_info.type,
                    default=param_info.default,
                    min_value=param_info.min_value,
                    max_value=param_info.max_value,
                    description=param_info.description,
                    options=param_info.options
                )
            
            result[name] = FilterInfoResponse(
                name=filter_info.name,
                parameters=parameters,
                description=filter_info.description,
                category=filter_info.category
            )
        
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Laden der Filter: {str(e)}")


@router.post("/filters/{filter_name}/validate", response_model=ParameterValidationResponse)
async def validate_filter_parameters(filter_name: str, request: ParameterValidationRequest):
    """Validiert Parameter für einen Filter."""
    try:
        errors = filter_registry.validate_parameters(filter_name, request.parameters)
        return ParameterValidationResponse(
            valid=len(errors) == 0,
            errors=errors
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler bei der Parameter-Validierung: {str(e)}")


# Model Registry Endpoints
@router.get("/models/available", response_model=Dict[str, ModelInfoResponse])
async def get_available_models():
    """Gibt alle verfügbaren Modelle zurück."""
    try:
        models = model_registry.get_all_models()
        result = {}
        
        for name, model_info in models.items():
            # Konvertiere ModelParameter zu Pydantic-Modell
            parameters = {}
            for param_name, param_info in model_info.parameters.items():
                parameters[param_name] = ModelParameterSchema(
                    name=param_info.name,
                    type=param_info.type,
                    default=param_info.default,
                    min_value=param_info.min_value,
                    max_value=param_info.max_value,
                    description=param_info.description,
                    options=param_info.options
                )
            
            result[name] = ModelInfoResponse(
                name=model_info.name,
                parameters=parameters,
                description=model_info.description,
                category=model_info.category,
                device=model_info.device,
                memory_usage_mb=model_info.memory_usage_mb
            )
        
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Laden der Modelle: {str(e)}")


@router.get("/models/{model_name}/info", response_model=ModelInfoResponse)
async def get_model_info(model_name: str):
    """Gibt Informationen über ein spezifisches Modell zurück."""
    try:
        model_info = model_registry.get_model(model_name)
        if not model_info:
            raise HTTPException(status_code=404, detail=f"Modell '{model_name}' nicht gefunden")
        
        # Konvertiere ModelParameter zu Pydantic-Modell
        parameters = {}
        for param_name, param_info in model_info.parameters.items():
            parameters[param_name] = ModelParameterSchema(
                name=param_info.name,
                type=param_info.type,
                default=param_info.default,
                min_value=param_info.min_value,
                max_value=param_info.max_value,
                description=param_info.description,
                options=param_info.options
            )
        
        return ModelInfoResponse(
            name=model_info.name,
            parameters=parameters,
            description=model_info.description,
            category=model_info.category,
            device=model_info.device,
            memory_usage_mb=model_info.memory_usage_mb
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Laden der Modell-Informationen: {str(e)}")


@router.get("/models/category/{category}", response_model=Dict[str, ModelInfoResponse])
async def get_models_by_category(category: str):
    """Gibt alle Modelle einer bestimmten Kategorie zurück."""
    try:
        models = model_registry.get_models_by_category(category)
        result = {}
        
        for name, model_info in models.items():
            # Konvertiere ModelParameter zu Pydantic-Modell
            parameters = {}
            for param_name, param_info in model_info.parameters.items():
                parameters[param_name] = ModelParameterSchema(
                    name=param_info.name,
                    type=param_info.type,
                    default=param_info.default,
                    min_value=param_info.min_value,
                    max_value=param_info.max_value,
                    description=param_info.description,
                    options=param_info.options
                )
            
            result[name] = ModelInfoResponse(
                name=model_info.name,
                parameters=parameters,
                description=model_info.description,
                category=model_info.category,
                device=model_info.device,
                memory_usage_mb=model_info.memory_usage_mb
            )
        
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Laden der Modelle: {str(e)}")


@router.post("/models/{model_name}/validate", response_model=ParameterValidationResponse)
async def validate_model_parameters(model_name: str, request: ParameterValidationRequest):
    """Validiert Parameter für ein Modell."""
    try:
        errors = model_registry.validate_parameters(model_name, request.parameters)
        return ParameterValidationResponse(
            valid=len(errors) == 0,
            errors=errors
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler bei der Parameter-Validierung: {str(e)}")


@router.post("/models/{model_name}/load")
async def load_model(model_name: str, device: str = "auto", parameters: Dict[str, Any] = None):
    """Lädt ein Modell in den Speicher."""
    try:
        if parameters is None:
            parameters = {}
        
        model = model_registry.load_model(model_name, device, **parameters)
        if not model:
            raise HTTPException(status_code=400, detail=f"Fehler beim Laden des Modells '{model_name}'")
        
        return {
            "ok": True,
            "model_name": model_name,
            "device": model.device,
            "memory_usage_mb": model.get_memory_usage()
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Laden des Modells: {str(e)}")


@router.delete("/models/{model_name}/unload")
async def unload_model(model_name: str):
    """Entlädt ein Modell aus dem Speicher."""
    try:
        success = model_registry.unload_model(model_name)
        if not success:
            raise HTTPException(status_code=404, detail=f"Modell '{model_name}' nicht geladen")
        
        return {"ok": True, "model_name": model_name}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Entladen des Modells: {str(e)}")


@router.get("/models/loaded")
async def get_loaded_models():
    """Gibt alle geladenen Modelle zurück."""
    try:
        loaded_models = model_registry.get_loaded_models()
        result = {}
        
        for name, model in loaded_models.items():
            result[name] = {
                "device": model.device,
                "memory_usage_mb": model.get_memory_usage(),
                "initialized": model._initialized
            }
        
        return {
            "loaded_models": result,
            "total_memory_usage_mb": model_registry.get_total_memory_usage()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen der geladenen Modelle: {str(e)}")


# Registry Status
@router.get("/registry/status")
async def get_registry_status():
    """Gibt den Status beider Registrys zurück."""
    try:
        filter_count = len(filter_registry.get_all_filters())
        model_count = len(model_registry.get_all_models())
        loaded_model_count = len(model_registry.get_loaded_models())
        
        return {
            "filters": {
                "total": filter_count,
                "categories": list(set(info.category for info in filter_registry.get_all_filters().values()))
            },
            "models": {
                "total": model_count,
                "loaded": loaded_model_count,
                "categories": list(set(info.category for info in model_registry.get_all_models().values())),
                "total_memory_usage_mb": model_registry.get_total_memory_usage()
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fehler beim Abrufen des Registry-Status: {str(e)}")
