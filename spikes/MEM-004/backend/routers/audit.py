"""
Audit log endpoints
"""
from typing import Optional
from fastapi import APIRouter, Query, Depends
from sqlalchemy.orm import Session
from sqlalchemy import desc

from database import get_db
from models import AuditLog
from schemas import AuditLogListResponse, AuditLogResponse

router = APIRouter(prefix="/audit-log", tags=["audit"])


@router.get("", response_model=AuditLogListResponse)
async def get_audit_log(
    resource_type: Optional[str] = Query(None),
    resource_id: Optional[int] = Query(None),
    limit: int = Query(100),
    db: Session = Depends(get_db)
):
    """
    Get audit log entries
    
    Supports filtering by resource type and ID.
    Returns most recent entries first.
    
    Args:
        resource_type: Filter by resource type (e.g., 'PROMPT')
        resource_id: Filter by resource ID
        limit: Maximum number of entries to return
        db: Database session
    
    Returns:
        List of audit log entries
    """
    query = db.query(AuditLog)
    
    if resource_type:
        query = query.filter(AuditLog.resource_type == resource_type)
    if resource_id:
        query = query.filter(AuditLog.resource_id == resource_id)
    
    entries = query.order_by(desc(AuditLog.created_at)).limit(limit).all()
    
    return AuditLogListResponse(
        entries=entries,
        count=len(entries)
    )
