"""
EventBuilder — Fluent API for constructing domain events.

Reduces event creation from 15+ lines of boilerplate to 5 lines:

    event = (EventBuilder(OrderCreatedEvent)
        .for_tenant(tenant_id)
        .aggregate_id(order_id)
        .data(amount=99.99, currency="USD")
        .build())

Features:
- Auto-generates event_id (uuid4) and timestamp (utcnow)
- Fluent chainable API
- Type-safe (uses event class annotations)
- String-to-UUID coercion for convenience
"""

from datetime import datetime, timezone
from typing import Any, Type, TypeVar
from uuid import UUID, NAMESPACE_DNS, uuid4, uuid5

from openforgeai.events.base import DomainEvent

T = TypeVar("T", bound=DomainEvent)

# Namespace for deterministic UUIDs from string identifiers (RFC 4122)
_UUID_NAMESPACE = NAMESPACE_DNS


class EventBuilder:
    """
    Fluent builder for constructing domain events.

    Thread-safety: Not thread-safe (one instance per event).
    """

    def __init__(self, event_class: Type[T]):
        self._event_class = event_class
        self._event_id: UUID | None = None
        self._event_type: str | None = None
        self._aggregate_id: UUID | None = None
        self._tenant_id: UUID | None = None
        self._timestamp: datetime | None = None
        self._data: Any = None
        self._metadata: dict = {}

    def event_id(self, event_id: UUID | str) -> "EventBuilder":
        """Set event ID (auto-generated if not provided)."""
        self._event_id = UUID(event_id) if isinstance(event_id, str) else event_id
        return self

    def event_type(self, event_type: str) -> "EventBuilder":
        """Set event type (usually auto-detected from class)."""
        self._event_type = event_type
        return self

    def aggregate_id(self, aggregate_id: UUID | str) -> "EventBuilder":
        """Set aggregate ID (the entity this event is about)."""
        if isinstance(aggregate_id, str):
            try:
                self._aggregate_id = UUID(aggregate_id)
            except ValueError:
                self._aggregate_id = uuid5(_UUID_NAMESPACE, aggregate_id)
        else:
            self._aggregate_id = aggregate_id
        return self

    def tenant_id(self, tenant_id: UUID | str) -> "EventBuilder":
        """Set tenant ID. Accepts UUID or string (auto-converts via uuid5)."""
        if isinstance(tenant_id, str):
            try:
                self._tenant_id = UUID(tenant_id)
            except ValueError:
                self._tenant_id = uuid5(_UUID_NAMESPACE, tenant_id)
        else:
            self._tenant_id = tenant_id
        return self

    def timestamp(self, timestamp: datetime) -> "EventBuilder":
        """Set event timestamp (auto-set to utcnow if not provided)."""
        self._timestamp = timestamp
        return self

    def data(self, _data_instance=None, **kwargs) -> "EventBuilder":
        """Set event data payload.

        Supports two calling conventions:
            .data(SomeDataClass(...))        # pre-constructed
            .data(field1=val1, field2=val2)   # kwargs auto-constructed
        """
        if _data_instance is not None:
            self._data = _data_instance
        elif hasattr(self._event_class, "__annotations__"):
            data_type = self._event_class.__annotations__.get("data")
            if data_type:
                self._data = data_type(**kwargs)
            else:
                self._data = kwargs
        else:
            self._data = kwargs
        return self

    def metadata(self, _dict_instance=None, **kwargs) -> "EventBuilder":
        """Set event metadata (additional context)."""
        if _dict_instance is not None and isinstance(_dict_instance, dict):
            self._metadata.update(_dict_instance)
        self._metadata.update(kwargs)
        return self

    # ── Convenience Methods ──────────────────────────────────────────

    def for_tenant(self, tenant_id: UUID | str) -> "EventBuilder":
        """Alias for .tenant_id()."""
        return self.tenant_id(tenant_id)

    def aggregate(self, aggregate_id: UUID | str, aggregate_type: str | None = None) -> "EventBuilder":
        """Set aggregate_id with optional type metadata."""
        self.aggregate_id(aggregate_id)
        if aggregate_type:
            self._metadata["aggregate_type"] = aggregate_type
        return self

    def with_saga_id(self, saga_id: str | UUID) -> "EventBuilder":
        """Add saga_id to metadata for correlation."""
        saga_id_str = str(saga_id)
        self._metadata["saga_id"] = saga_id_str
        if self._aggregate_id is None:
            try:
                self._aggregate_id = UUID(saga_id_str)
            except (ValueError, AttributeError):
                self._aggregate_id = uuid4()
        return self

    def with_trace_id(self, trace_id: str) -> "EventBuilder":
        """Add trace_id to metadata for distributed tracing."""
        self._metadata["trace_id"] = trace_id
        return self

    def with_user(self, user_id: UUID | str) -> "EventBuilder":
        """Add user_id to metadata."""
        user_uuid = UUID(user_id) if isinstance(user_id, str) else user_id
        self._metadata["user_id"] = str(user_uuid)
        return self

    def with_duration(self, duration_ms: int) -> "EventBuilder":
        """Add duration_ms to metadata."""
        self._metadata["duration_ms"] = duration_ms
        return self

    # ── Build ────────────────────────────────────────────────────────

    def build(self) -> T:
        """Build the event instance.

        Auto-generates event_id, timestamp, and event_type if not set.

        Raises:
            ValueError: If aggregate_id, tenant_id, or data are missing.
        """
        if self._event_id is None:
            self._event_id = uuid4()

        if self._timestamp is None:
            self._timestamp = datetime.now(timezone.utc).replace(tzinfo=None)

        if self._event_type is None:
            if hasattr(self._event_class, "model_fields"):
                event_type_field = self._event_class.model_fields.get("event_type")
                if event_type_field and event_type_field.default and isinstance(event_type_field.default, str):
                    self._event_type = event_type_field.default
            if self._event_type is None and hasattr(self._event_class, "event_type"):
                event_type_attr = getattr(self._event_class, "event_type", None)
                if isinstance(event_type_attr, str):
                    self._event_type = event_type_attr
            if self._event_type is None:
                self._event_type = self._event_class.__name__.replace("Event", "")

        if self._aggregate_id is None:
            raise ValueError("aggregate_id is required (use .aggregate_id() or .with_saga_id())")
        if self._tenant_id is None:
            raise ValueError("tenant_id is required (use .tenant_id() or .for_tenant())")
        if self._data is None:
            raise ValueError("data is required (use .data(...))")

        kwargs = dict(
            event_id=self._event_id,
            aggregate_id=self._aggregate_id,
            tenant_id=self._tenant_id,
            timestamp=self._timestamp,
            data=self._data,
            metadata=self._metadata,
        )

        event_type_is_property = isinstance(
            getattr(self._event_class, "event_type", None), property
        )
        if not event_type_is_property:
            kwargs["event_type"] = self._event_type

        return self._event_class(**kwargs)
