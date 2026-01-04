from typing import Dict, Any, List
from pydantic import BaseModel


class PipelineConfigRequest(BaseModel):
    blocks: List[Dict[str, Any]]
    metadata: Dict[str, Any] = {}


class PipelineConfigResponse(BaseModel):
    blocks: List[Dict[str, Any]]
    metadata: Dict[str, Any]


class ValidationResponse(BaseModel):
    valid: bool
    errors: List[str]
    warnings: List[str]


class PipelinePresetRequest(BaseModel):
    name: str
    description: str = ""
    blocks: List[Dict[str, Any]]
    metadata: Dict[str, Any] = {}
    filename: str | None = None  # optionaler Dateiname inkl. .json


class PipelinePresetResponse(BaseModel):
    name: str
    description: str
    created_at: str
    blocks: List[Dict[str, Any]]
    metadata: Dict[str, Any]


