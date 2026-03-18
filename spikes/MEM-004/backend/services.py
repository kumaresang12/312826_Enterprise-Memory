"""
Business logic and service layer for prompt operations
"""
from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from fastapi import HTTPException

from models import (
    Namespace, Prompt, PromptVersion, ActiveVersion, TenantVersionPin, AuditLog
)
from schemas import (
    PromptVersionResponse, PromptResponse, ActivateVersionResponse,
    TenantPinResponse, VersionListResponse
)
from utils import create_audit_log


class PromptService:
    """Service layer for prompt operations"""
    
    @staticmethod
    def get_or_create_namespace(db: Session, namespace_name: str) -> Namespace:
        """Get existing namespace or create new one"""
        ns = db.query(Namespace).filter(Namespace.name == namespace_name).first()
        if not ns:
            ns = Namespace(name=namespace_name)
            db.add(ns)
            db.flush()
        return ns
    
    @staticmethod
    def get_prompt_by_namespace_and_name(db: Session, namespace: str, name: str) -> Optional[Prompt]:
        """Get prompt by namespace and name (indexed lookup)"""
        ns = db.query(Namespace).filter(Namespace.name == namespace).first()
        if not ns:
            return None
        
        prompt = db.query(Prompt).filter(
            Prompt.namespace_id == ns.id,
            Prompt.name == name
        ).first()
        return prompt
    
    @staticmethod
    def get_version(db: Session, prompt_id: int, version: str) -> Optional[PromptVersion]:
        """Get specific version of a prompt"""
        return db.query(PromptVersion).filter(
            PromptVersion.prompt_id == prompt_id,
            PromptVersion.version == version
        ).first()
    
    @staticmethod
    def get_active_version(db: Session, prompt_id: int) -> Optional[PromptVersion]:
        """Get currently active version of a prompt"""
        active_record = db.query(ActiveVersion).filter(
            ActiveVersion.prompt_id == prompt_id
        ).first()
        
        if not active_record:
            return None
        
        return db.query(PromptVersion).filter(
            PromptVersion.id == active_record.version_id
        ).first()
    
    @staticmethod
    def get_tenant_pinned_version(db: Session, tenant_id: str, prompt_id: int) -> Optional[PromptVersion]:
        """Get tenant-specific pinned version, fallback to active version"""
        pin = db.query(TenantVersionPin).filter(
            TenantVersionPin.tenant_id == tenant_id,
            TenantVersionPin.prompt_id == prompt_id
        ).first()
        
        if pin:
            return db.query(PromptVersion).filter(
                PromptVersion.id == pin.version_id
            ).first()
        
        # Fallback to active version
        return PromptService.get_active_version(db, prompt_id)
    
    @staticmethod
    def get_version_tenant_ids(db: Session, version_id: int) -> List[str]:
        """Get list of tenants pinned to a specific version"""
        pins = db.query(TenantVersionPin).filter(
            TenantVersionPin.version_id == version_id
        ).all()
        return [p.tenant_id for p in pins]
    
    @staticmethod
    def is_version_active(db: Session, prompt_id: int, version_id: int) -> bool:
        """Check if a version is the active version"""
        active_record = db.query(ActiveVersion).filter(
            ActiveVersion.prompt_id == prompt_id
        ).first()
        return active_record and active_record.version_id == version_id
    
    @staticmethod
    def create_version_response(
        db: Session, version: PromptVersion, include_activation_status: bool = True
    ) -> PromptVersionResponse:
        """Build a PromptVersionResponse with all related data"""
        tenant_ids = PromptService.get_version_tenant_ids(db, version.id)
        is_activated = PromptService.is_version_active(db, version.prompt_id, version.id) if include_activation_status else False
        
        response = PromptVersionResponse.model_validate(version)
        response.tenant_ids = tenant_ids
        response.isActivated = is_activated
        return response


class VersionManagementService:
    """Service layer for version management operations"""
    
    @staticmethod
    def activate_version(
        db: Session, prompt: Prompt, version_str: str, activated_by: str = "system"
    ) -> ActivateVersionResponse:
        """Activate a specific version (instant rollback)"""
        version = PromptService.get_version(db, prompt.id, version_str)
        if not version:
            raise HTTPException(status_code=404, detail=f"Version {version_str} not found")
        
        # Get previous active version for audit
        prev_active = db.query(ActiveVersion).filter(
            ActiveVersion.prompt_id == prompt.id
        ).first()
        
        previous_version = None
        if prev_active:
            prev_v = db.query(PromptVersion).filter(
                PromptVersion.id == prev_active.version_id
            ).first()
            previous_version = prev_v.version if prev_v else None
            # Update existing
            prev_active.version_id = version.id
            prev_active.activated_by = activated_by
            prev_active.activated_at = func.now()
        else:
            # Create new active version record
            active = ActiveVersion(
                prompt_id=prompt.id,
                version_id=version.id,
                activated_by=activated_by
            )
            db.add(active)
        
        db.commit()
        
        # Audit log
        create_audit_log(
            db, "ACTIVATE", "PROMPT", prompt.id, version_str,
            details={"previous_version": previous_version},
            created_by=activated_by
        )
        
        return ActivateVersionResponse(
            status="activated",
            version=version_str,
            previous_version=previous_version
        )
    
    @staticmethod
    def pin_tenant_to_version(
        db: Session, prompt: Prompt, tenant_id: str, version_str: str, pinned_by: str = "system"
    ) -> TenantPinResponse:
        """Pin a tenant to a specific version"""
        version = PromptService.get_version(db, prompt.id, version_str)
        if not version:
            raise HTTPException(status_code=404, detail=f"Version {version_str} not found")
        
        # Check if tenant already has a pin
        existing_pin = db.query(TenantVersionPin).filter(
            TenantVersionPin.tenant_id == tenant_id,
            TenantVersionPin.prompt_id == prompt.id
        ).first()
        
        previous_version = None
        if existing_pin:
            previous_version_obj = db.query(PromptVersion).filter(
                PromptVersion.id == existing_pin.version_id
            ).first()
            previous_version = previous_version_obj.version if previous_version_obj else None
            db.delete(existing_pin)
        
        # Create new pin
        pin = TenantVersionPin(
            tenant_id=tenant_id,
            prompt_id=prompt.id,
            version_id=version.id,
            pinned_by=pinned_by
        )
        db.add(pin)
        db.commit()
        
        # Audit log
        create_audit_log(
            db, "PIN_TENANT", "PROMPT", prompt.id, version_str,
            tenant_id=tenant_id,
            details={"previous_version": previous_version},
            created_by=pinned_by
        )
        
        return TenantPinResponse(
            status="pinned",
            tenant_id=tenant_id,
            version=version_str,
            previous_version=previous_version
        )


class PromptCreationService:
    """Service layer for prompt creation and versioning"""
    
    @staticmethod
    def create_or_update_prompt(
        db: Session, namespace: str, name: str, description: Optional[str],
        initial_content: str, initial_version: str
    ) -> dict:
        """
        Create a new prompt or update existing one with new version
        Uses upsert pattern
        """
        ns = PromptService.get_or_create_namespace(db, namespace)
        
        # Check if prompt already exists
        existing = db.query(Prompt).filter(
            Prompt.namespace_id == ns.id,
            Prompt.name == name
        ).first()
        
        if existing:
            # Prompt exists, check if version exists
            existing_version = PromptService.get_version(db, existing.id, initial_version)
            
            if existing_version:
                raise HTTPException(status_code=400, detail="Prompt version already exists")
            
            # Create new version
            version = PromptVersion(
                prompt_id=existing.id,
                namespace_id=ns.id,
                version=initial_version,
                content=initial_content,
                created_by="system"
            )
            db.add(version)
            db.flush()
            
            # Update description if provided
            if description:
                existing.description = description
                existing.updated_at = func.now()
            
            # Update active version
            active_record = db.query(ActiveVersion).filter(
                ActiveVersion.prompt_id == existing.id
            ).first()
            
            if active_record:
                active_record.version_id = version.id
                active_record.activated_at = func.now()
            else:
                active = ActiveVersion(prompt_id=existing.id, version_id=version.id)
                db.add(active)
            
            db.commit()
            db.refresh(existing)
            
            create_audit_log(
                db, "VERSION_CREATE", "PROMPT", existing.id, initial_version,
                details={"namespace": namespace, "name": name, "note": "Added via upsert"}
            )
            
            return {
                "id": existing.id,
                "namespace": existing.namespace,
                "name": existing.name,
                "description": existing.description,
                "created_at": existing.created_at,
                "updated_at": existing.updated_at,
                "initial_version": initial_version
            }
        
        # Create new prompt
        prompt = Prompt(namespace_id=ns.id, name=name, description=description)
        db.add(prompt)
        db.flush()
        db.refresh(prompt)
        
        # Create initial version
        version = PromptVersion(
            prompt_id=prompt.id,
            namespace_id=ns.id,
            version=initial_version,
            content=initial_content,
            created_by="system"
        )
        db.add(version)
        db.flush()
        
        # Set as active version
        active = ActiveVersion(prompt_id=prompt.id, version_id=version.id)
        db.add(active)
        
        db.commit()
        db.refresh(prompt)
        
        # Audit log
        create_audit_log(
            db, "CREATE", "PROMPT", prompt.id, initial_version,
            details={"namespace": namespace, "name": name}
        )
        
        return {
            "id": prompt.id,
            "namespace": prompt.namespace,
            "name": prompt.name,
            "description": prompt.description,
            "created_at": prompt.created_at,
            "updated_at": prompt.updated_at,
            "initial_version": initial_version
        }
    
    @staticmethod
    def create_new_version(
        db: Session, namespace: str, name: str, version_str: str,
        content: str, created_by: str = "system"
    ) -> PromptVersionResponse:
        """Create a new version of an existing prompt (or update if exists)"""
        prompt = PromptService.get_prompt_by_namespace_and_name(db, namespace, name)
        if not prompt:
            raise HTTPException(status_code=404, detail="Prompt not found")
        
        # Check if version already exists
        existing_version = PromptService.get_version(db, prompt.id, version_str)
        
        if existing_version:
            # Update existing version (upsert behavior)
            existing_version.content = content
            if created_by:
                existing_version.created_by = created_by
            db.commit()
            db.refresh(existing_version)
            
            create_audit_log(
                db, "VERSION_UPDATE", "PROMPT", prompt.id, version_str,
                details={"content_length": len(content), "note": "Updated via upsert"},
                created_by=created_by
            )
            
            return PromptService.create_version_response(db, existing_version)
        
        # Create new version
        version = PromptVersion(
            prompt_id=prompt.id,
            namespace_id=prompt.namespace_id,
            version=version_str,
            content=content,
            created_by=created_by
        )
        db.add(version)
        db.commit()
        db.refresh(version)
        
        # Audit log
        create_audit_log(
            db, "VERSION_CREATE", "PROMPT", prompt.id, version_str,
            details={"content_length": len(content)},
            created_by=created_by
        )
        
        return PromptService.create_version_response(db, version)
