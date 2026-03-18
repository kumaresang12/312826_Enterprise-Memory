"""
Prompt management endpoints (REST controllers)
"""
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import Prompt
from schemas import (
    PromptRequest, PromptVersionRequest, PromptWithActiveVersion,
    PromptVersionResponse, VersionListResponse, ActivateVersionResponse,
    TenantPinResponse
)
from services import (
    PromptService, PromptCreationService, VersionManagementService
)
from utils import create_audit_log

router = APIRouter(prefix="/prompts", tags=["prompts"])


@router.post("", response_model=dict)
async def create_prompt(request: PromptRequest, db: Session = Depends(get_db)):
    """
    Create a new prompt with initial version
    
    Args:
        request: Prompt creation request
        db: Database session
    
    Returns:
        Created prompt details with initial version
    """
    return PromptCreationService.create_or_update_prompt(
        db, request.namespace, request.name, request.description,
        request.initial_content, request.initial_version
    )


@router.get("/{namespace}/{name}", response_model=PromptWithActiveVersion)
async def get_prompt(
    namespace: str,
    name: str,
    version: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Get prompt with specific version
    
    If version not specified, returns active version.
    If tenant_id provided, returns tenant-pinned version (with fallback to active).
    
    Negligible latency with indexed namespace/name lookups.
    
    Args:
        namespace: Prompt namespace
        name: Prompt name
        version: Specific version to retrieve (optional)
        tenant_id: Tenant ID for pinned version lookup (optional)
        db: Database session
    
    Returns:
        Prompt with active/requested version
    """
    # Look up prompt (indexed query)
    prompt = PromptService.get_prompt_by_namespace_and_name(db, namespace, name)
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")
    
    # Determine which version to fetch
    prompt_version = None
    
    if version:
        # Specific version requested
        prompt_version = PromptService.get_version(db, prompt.id, version)
        if not prompt_version:
            raise HTTPException(status_code=404, detail=f"Version {version} not found")
    elif tenant_id:
        # Tenant-pinned version with fallback to active
        prompt_version = PromptService.get_tenant_pinned_version(db, tenant_id, prompt.id)
    else:
        # Active version
        prompt_version = PromptService.get_active_version(db, prompt.id)
    
    if not prompt_version:
        raise HTTPException(status_code=404, detail="No version found")
    
    # Audit log for retrieval
    create_audit_log(
        db, "RETRIEVE", "PROMPT", prompt.id, prompt_version.version,
        tenant_id=tenant_id,
        details={"requested_version": version}
    )
    
    # Build response
    active_version_resp = PromptService.create_version_response(db, prompt_version)
    
    return PromptWithActiveVersion(
        prompt=prompt,
        active_version=active_version_resp,
        all_versions=None
    )


@router.get("/{namespace}/{name}/latest", response_model=PromptVersionResponse)
async def get_latest_prompt_version(
    namespace: str,
    name: str,
    db: Session = Depends(get_db)
):
    """
    Get the latest version of a prompt (by creation date)
    
    Returns the most recently created version.
    
    Args:
        namespace: Prompt namespace
        name: Prompt name
        db: Database session
    
    Returns:
        Latest prompt version
    """
    prompt = PromptService.get_prompt_by_namespace_and_name(db, namespace, name)
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")
    
    # Get latest by creation date
    from sqlalchemy import desc
    from models import PromptVersion
    prompt_version = db.query(PromptVersion).filter(
        PromptVersion.prompt_id == prompt.id
    ).order_by(desc(PromptVersion.created_at)).first()
    
    if not prompt_version:
        raise HTTPException(status_code=404, detail="No versions found for this prompt")
    
    create_audit_log(
        db, "RETRIEVE_LATEST", "PROMPT", prompt.id, prompt_version.version,
        details={"strategy": "latest"}
    )
    
    return PromptService.create_version_response(db, prompt_version)


@router.post("/{namespace}/{name}/versions", response_model=PromptVersionResponse)
async def create_version(
    namespace: str,
    name: str,
    request: PromptVersionRequest,
    db: Session = Depends(get_db)
):
    """
    Create a new version of a prompt
    
    Args:
        namespace: Prompt namespace
        name: Prompt name
        request: Version creation request
        db: Database session
    
    Returns:
        Created prompt version
    """
    return PromptCreationService.create_new_version(
        db, namespace, name, request.version, request.content, request.created_by
    )


@router.post("/{namespace}/{name}/activate", response_model=ActivateVersionResponse)
async def activate_version(
    namespace: str,
    name: str,
    version: str,
    activated_by: str = "system",
    db: Session = Depends(get_db)
):
    """
    Activate a specific version (instant rollback without downtime)
    
    Uses atomic database operations for instant activation.
    
    Args:
        namespace: Prompt namespace
        name: Prompt name
        version: Version to activate
        activated_by: User/system that activated
        db: Database session
    
    Returns:
        Activation result with previous version
    """
    prompt = PromptService.get_prompt_by_namespace_and_name(db, namespace, name)
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")
    
    return VersionManagementService.activate_version(
        db, prompt, version, activated_by
    )


@router.post("/{namespace}/{name}/pin-tenant", response_model=TenantPinResponse)
async def pin_tenant_to_version(
    namespace: str,
    name: str,
    tenant_id: str,
    version: str,
    pinned_by: str = "system",
    db: Session = Depends(get_db)
):
    """
    Pin a specific tenant to a specific version
    
    Args:
        namespace: Prompt namespace
        name: Prompt name
        tenant_id: Tenant ID to pin
        version: Version to pin to
        pinned_by: User/system that pinned
        db: Database session
    
    Returns:
        Pin result with previous version
    """
    prompt = PromptService.get_prompt_by_namespace_and_name(db, namespace, name)
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")
    
    return VersionManagementService.pin_tenant_to_version(
        db, prompt, tenant_id, version, pinned_by
    )


@router.get("/{namespace}/{name}/versions", response_model=VersionListResponse)
async def list_versions(
    namespace: str,
    name: str,
    db: Session = Depends(get_db)
):
    """
    List all versions of a prompt
    
    Args:
        namespace: Prompt namespace
        name: Prompt name
        db: Database session
    
    Returns:
        List of all versions with activation status and tenant pins
    """
    prompt = PromptService.get_prompt_by_namespace_and_name(db, namespace, name)
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")
    
    from sqlalchemy import desc
    from models import PromptVersion, ActiveVersion, TenantVersionPin
    
    # Get all versions
    versions = db.query(PromptVersion).filter(
        PromptVersion.prompt_id == prompt.id
    ).order_by(desc(PromptVersion.created_at)).all()
    
    # Get active version
    active = db.query(ActiveVersion).filter(
        ActiveVersion.prompt_id == prompt.id
    ).first()
    active_version_id = active.version_id if active else None
    
    # Get all tenant pins for this prompt
    pins = db.query(TenantVersionPin).filter(
        TenantVersionPin.prompt_id == prompt.id
    ).all()
    
    # Map version_id to list of tenant_ids
    version_pins = {}
    for pin in pins:
        if pin.version_id not in version_pins:
            version_pins[pin.version_id] = []
        version_pins[pin.version_id].append(pin.tenant_id)
    
    # Build responses
    version_responses = []
    for v in versions:
        v_resp = PromptService.create_version_response(db, v)
        v_resp.tenant_ids = version_pins.get(v.id, [])
        version_responses.append(v_resp)
    
    return VersionListResponse(
        prompt_id=prompt.id,
        namespace=namespace,
        name=name,
        versions=version_responses,
        active_version_id=active_version_id
    )
