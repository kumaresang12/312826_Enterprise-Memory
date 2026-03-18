"""
Pydantic schemas for request/response validation
"""
from pydantic import BaseModel, field_validator, ConfigDict
from typing import List, Optional, Any, Dict
from datetime import datetime
import re
import json
from config import SEMVER_REGEX


# Request Schemas

class PromptVersionRequest(BaseModel):
    """Schema for creating a new prompt version"""
    version: str
    content: str
    created_by: str = "system"

    @field_validator('version')
    def version_must_be_semver(cls, v):
        """Validate semantic versioning format"""
        if not re.match(SEMVER_REGEX, v):
            raise ValueError('Version must follow semantic versioning (x.y.z)')
        return v


class PromptRequest(BaseModel):
    """Schema for creating a new prompt"""
    namespace: str
    name: str
    description: Optional[str] = None
    initial_content: str = ""
    initial_version: str = "1.0.0"


class TenantPinRequest(BaseModel):
    """Schema for pinning tenant to version"""
    tenant_id: str
    version: str
    pinned_by: str = "system"


# Response Schemas

class PromptResponse(BaseModel):
    """Schema for prompt response"""
    id: int
    namespace: str
    name: str
    description: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PromptCreateResponse(BaseModel):
    """Schema for prompt creation response"""
    id: int
    namespace: str
    name: str
    description: Optional[str]
    created_at: datetime
    updated_at: datetime
    initial_version: str

    model_config = ConfigDict(from_attributes=True)


class PromptVersionResponse(BaseModel):
    """Schema for prompt version response"""
    id: int
    prompt_id: int
    version: str
    content: str
    created_at: datetime
    created_by: str
    tenant_ids: List[str] = []
    isActivated: bool = False

    model_config = ConfigDict(from_attributes=True)


class PromptWithActiveVersion(BaseModel):
    """Schema for prompt with active version"""
    prompt: PromptResponse
    active_version: PromptVersionResponse
    all_versions: Optional[List[PromptVersionResponse]] = None


class VersionListResponse(BaseModel):
    """Schema for listing all versions"""
    prompt_id: int
    namespace: str
    name: str
    versions: List[PromptVersionResponse]
    active_version_id: Optional[int] = None


class ActivateVersionResponse(BaseModel):
    """Schema for version activation response"""
    status: str
    version: str
    previous_version: Optional[str] = None


class TenantPinResponse(BaseModel):
    """Schema for tenant pin response"""
    status: str
    tenant_id: str
    version: str
    previous_version: Optional[str] = None


class AuditLogResponse(BaseModel):
    """Schema for audit log entry"""
    id: int
    action: str
    resource_type: str
    resource_id: Optional[int]
    tenant_id: Optional[str]
    version: Optional[str]
    details: Optional[Dict[str, Any]]
    created_at: datetime
    created_by: str

    @field_validator('details', mode='before')
    def parse_details(cls, v):
        """Parse JSON string to dict if needed"""
        if isinstance(v, str) and v:
            try:
                return json.loads(v)
            except:
                return v
        return v

    model_config = ConfigDict(from_attributes=True)


class AuditLogListResponse(BaseModel):
    """Schema for audit log list response"""
    entries: List[AuditLogResponse]
    count: int


class HealthResponse(BaseModel):
    """Schema for health check response"""
    status: str
    timestamp: datetime
