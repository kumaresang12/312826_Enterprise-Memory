"""
SQLAlchemy ORM Models for Memory Spikes API
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base

class Namespace(Base):
    """
    Represents a namespace for organizing prompts
    Example: customer_service, email, chat
    """
    __tablename__ = "namespaces"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    prompts = relationship("Prompt", back_populates="namespace_rel")


class Prompt(Base):
    """
    Represents a prompt with versions
    Example: customer_service/greeting
    """
    __tablename__ = "prompts"
    
    id = Column(Integer, primary_key=True, index=True)
    namespace_id = Column(Integer, ForeignKey("namespaces.id"), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    namespace_rel = relationship("Namespace", back_populates="prompts")
    versions = relationship("PromptVersion", back_populates="prompt", cascade="all, delete-orphan")
    active_version_rel = relationship("ActiveVersion", back_populates="prompt", uselist=False, cascade="all, delete-orphan")
    tenant_pins = relationship("TenantVersionPin", back_populates="prompt", cascade="all, delete-orphan")
    
    __table_args__ = (UniqueConstraint('namespace_id', 'name', name='unique_namespace_name'),)
    
    @property
    def namespace(self):
        """Get namespace name"""
        return self.namespace_rel.name if self.namespace_rel else None


class PromptVersion(Base):
    """
    Represents a specific version of a prompt
    Supports semantic versioning (e.g., 1.0.0, 1.1.0)
    """
    __tablename__ = "prompt_versions"
    
    id = Column(Integer, primary_key=True, index=True)
    prompt_id = Column(Integer, ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False)
    namespace_id = Column(Integer, ForeignKey("namespaces.id"), nullable=False)
    version = Column(String(50), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    created_by = Column(String(255), default="system")
    
    # Relationships
    prompt = relationship("Prompt", back_populates="versions")
    
    __table_args__ = (UniqueConstraint('prompt_id', 'version', name='unique_prompt_version'),)


class ActiveVersion(Base):
    """
    Tracks the currently active version for each prompt
    Enables instant rollback/activation by updating a single record
    """
    __tablename__ = "active_versions"
    
    id = Column(Integer, primary_key=True, index=True)
    prompt_id = Column(Integer, ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False, unique=True)
    version_id = Column(Integer, ForeignKey("prompt_versions.id", ondelete="CASCADE"), nullable=False)
    activated_at = Column(DateTime(timezone=True), server_default=func.now())
    activated_by = Column(String(255), default="system")
    
    # Relationships
    prompt = relationship("Prompt", back_populates="active_version_rel")


class TenantVersionPin(Base):
    """
    Maps a specific tenant to a specific version of a prompt
    Enables per-tenant version control
    """
    __tablename__ = "tenant_version_pins"
    
    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(255), nullable=False, index=True)
    prompt_id = Column(Integer, ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False)
    version_id = Column(Integer, ForeignKey("prompt_versions.id", ondelete="CASCADE"), nullable=False)
    pinned_at = Column(DateTime(timezone=True), server_default=func.now())
    pinned_by = Column(String(255), default="system")
    
    # Relationships
    prompt = relationship("Prompt", back_populates="tenant_pins")
    
    __table_args__ = (UniqueConstraint('tenant_id', 'prompt_id', name='unique_tenant_prompt_pin'),)


class AuditLog(Base):
    """
    Comprehensive audit trail for all operations
    Tracks what action was performed, when, by whom, and on what resource
    """
    __tablename__ = "audit_log"
    
    id = Column(Integer, primary_key=True, index=True)
    action = Column(String(50), nullable=False, index=True)
    resource_type = Column(String(50), nullable=False)
    resource_id = Column(Integer)
    tenant_id = Column(String(255))
    version = Column(String(50))
    details = Column(Text)  # JSON string with additional details
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    created_by = Column(String(255), default="system")
