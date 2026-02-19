"""
HandlerContext — Per-invocation, async-safe context for event handlers.

Injected automatically by EventBus when dispatching events.
Access via ContextVar in handler code.

Features:
- Frozen dataclass (immutable after creation)
- ContextVar-based (async-safe, per-Task scoped)
- Carries tenant_id and trace_id through the call chain

Usage:
    # Automatic — EventBus sets this before calling your handler
    ctx = _handler_context.get()
    tenant_id = ctx.tenant_id

    # Manual (testing or direct execution)
    ctx = HandlerContext(tenant_id="abc", trace_id="xyz")
    token = _handler_context.set(ctx)
    try:
        await my_handler(event)
    finally:
        _handler_context.reset(token)
"""

import contextvars
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class HandlerContext:
    """
    Immutable, per-invocation context for event handlers and skill execution.

    Set automatically by EventBus (for event handlers) and direct execution flows.
    Access via _handler_context ContextVar.

    Attributes:
        tenant_id: Tenant this handler is executing for.
        trace_id: Trace correlation ID (typically event_id).
        source: How this handler was invoked ("event", "execute", "workflow").
    """
    tenant_id: str
    trace_id: str
    source: str = "event"


# Module-level ContextVar — async-safe, per-Task scoped
_handler_context: contextvars.ContextVar[Optional[HandlerContext]] = contextvars.ContextVar(
    '_handler_context', default=None
)
