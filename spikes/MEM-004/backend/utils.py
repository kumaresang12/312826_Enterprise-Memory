"""
Utility functions for the API
"""
import json
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from models import AuditLog


def create_audit_log(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: int,
    version: str = None,
    tenant_id: str = None,
    details: dict = None,
    created_by: str = "system"
) -> AuditLog:
    """
    Create an audit log entry
    
    Args:
        db: Database session
        action: Action name (e.g., 'CREATE', 'ACTIVATE', 'PIN_TENANT')
        resource_type: Type of resource (e.g., 'PROMPT')
        resource_id: ID of the resource
        version: Version string if applicable
        tenant_id: Tenant ID if applicable
        details: Additional details as dictionary
        created_by: User or system that performed the action
    
    Returns:
        The created AuditLog entry
    """
    audit_entry = AuditLog(
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        tenant_id=tenant_id,
        version=version,
        details=json.dumps(details) if details else None,
        created_by=created_by
    )
    db.add(audit_entry)
    db.commit()
    return audit_entry
