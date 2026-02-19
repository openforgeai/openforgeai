"""
DomainEvent — Base class for all events in the system.

Every event flowing through the EventBus extends this class.
Pydantic-validated for type safety at runtime.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class DomainEvent(BaseModel):
    """Base class for all domain events.

    Attributes:
        event_id: Unique identifier for this event instance.
        event_type: Type discriminator (e.g., "OrderCreated").
        aggregate_id: ID of the entity this event relates to.
        tenant_id: Tenant this event belongs to (multi-tenant isolation).
        timestamp: When the event occurred.
        metadata: Additional context (trace_id, saga_id, etc.).
    """

    event_id: UUID = Field(description="Unique event ID")
    event_type: str = Field(description="Event type (e.g., OrderCreated)")
    aggregate_id: UUID = Field(description="ID of the entity this event is about")
    tenant_id: UUID = Field(description="Tenant this event belongs to")
    timestamp: datetime = Field(description="When event occurred")
    metadata: dict = Field(default_factory=dict, description="Additional context")
