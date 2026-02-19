"""
EventBus — Singleton pub/sub infrastructure for agent communication.

Features:
- Singleton pattern (all agents share one bus)
- Contract validation at publish time
- Auto-registration from agent contracts (PascalCase → on_snake_case convention)
- Pattern subscriptions (e.g., subscribe to all *Failed events)
- Parallel handler execution with timeout
- HandlerContext injection via ContextVar (async-safe)
- Pluggable event store (optional persistence)

Usage:
    bus = EventBus()
    bus.register_agent(my_agent)  # Auto-subscribes based on contract
    await bus.publish(my_event)   # All subscribers notified in parallel
"""

import asyncio
import logging
import re
import time
from typing import Any, Callable, Coroutine, Optional

from openforgeai.events.base import DomainEvent
from openforgeai.agents.context import HandlerContext, _handler_context

logger = logging.getLogger(__name__)

# Type for event store callback
EventStoreFunc = Callable[[DomainEvent], Coroutine[Any, Any, None]]


class EventBus:
    """
    Singleton EventBus — pub/sub for agent communication.

    All agents register with the same instance. publish() from anywhere
    in the app notifies all subscribers.

    Convention: Event "OrderCreated" → handler method "on_order_created"
    """

    _instance: Optional["EventBus"] = None

    def __new__(cls, event_store: Optional[EventStoreFunc] = None):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, event_store: Optional[EventStoreFunc] = None):
        if self._initialized:
            return

        self.subscribers: dict[str, list] = {}
        self.registered_agents: dict[str, object] = {}
        self._pattern_subscribers: list[tuple[str, Any]] = []
        self._event_store = event_store
        self._event_contracts: dict[str, type] = {}
        self._initialized = True

        logger.info("[EventBus] Singleton instance created")

    @classmethod
    def reset(cls):
        """Reset singleton (for testing)."""
        cls._instance = None

    def register_contract(self, event_type: str, event_class: type):
        """Register an event contract for validation at publish time."""
        self._event_contracts[event_type] = event_class

    async def publish(self, event: DomainEvent):
        """Publish a domain event to all subscribers.

        Validates against registered contracts, optionally stores event,
        then notifies all subscribers in parallel.
        """
        event_type = event.event_type

        # Validate against contract if registered
        if self._event_contracts:
            if event_type not in self._event_contracts:
                raise ValueError(
                    f"Unknown event type: {event_type}. "
                    f"Register it with bus.register_contract()."
                )
            expected = self._event_contracts[event_type]
            if not isinstance(event, expected):
                raise ValueError(
                    f"Event {event_type} does not match contract {expected.__name__}"
                )

        logger.info(f"[EventBus] Publishing {event_type} for {event.aggregate_id}")

        # Store event (fire-and-forget) if store is configured
        if self._event_store:
            asyncio.create_task(self._event_store(event))

        # Notify subscribers
        await self._notify_subscribers(event)

    async def _notify_subscribers(self, event: DomainEvent):
        """Notify all subscribers in parallel with timeout and context injection."""
        event_type = event.event_type

        async def _safe_call(handler, evt):
            try:
                ctx = HandlerContext(
                    tenant_id=str(evt.tenant_id),
                    trace_id=str(evt.event_id),
                    source="event",
                )
                token = _handler_context.set(ctx)
                try:
                    await asyncio.wait_for(handler(evt), timeout=30.0)
                finally:
                    _handler_context.reset(token)
            except asyncio.TimeoutError:
                logger.error(f"Handler {handler.__qualname__} timed out for {evt.event_type}")
            except Exception as e:
                logger.error(
                    f"Handler {handler.__qualname__} failed for {evt.event_type}: {e}",
                    exc_info=True,
                )

        # Exact-match subscribers
        handlers = list(self.subscribers.get(event_type, []))

        # Pattern-match subscribers
        for suffix, handler in self._pattern_subscribers:
            if event_type.endswith(suffix):
                handlers.append(handler)

        if not handlers:
            logger.debug(f"No subscribers for {event_type}")
            return

        start = time.time()
        await asyncio.gather(
            *[_safe_call(handler, event) for handler in handlers],
            return_exceptions=True,
        )
        duration_ms = (time.time() - start) * 1000
        if duration_ms > 100:
            logger.warning(f"Event {event_type} handlers took {duration_ms:.0f}ms (target: <100ms)")

    def subscribe(self, event_type: str, handler):
        """Subscribe a handler to an event type."""
        if event_type not in self.subscribers:
            self.subscribers[event_type] = []
        self.subscribers[event_type].append(handler)
        logger.info(f"Subscribed to {event_type}")

    def subscribe_pattern(self, suffix: str, handler):
        """Subscribe to all events matching a suffix (e.g., "Failed")."""
        self._pattern_subscribers.append((suffix, handler))
        logger.info(f"Subscribed to pattern *{suffix}")

    def register_agent(self, agent):
        """Auto-register agent based on its contract.

        Reads contract.consumes_events and subscribes matching handler methods.
        Convention: "OrderCreated" → agent.on_order_created()
        """
        agent_id = agent.agent_id
        contract = agent.contract

        if agent_id in self.registered_agents:
            logger.warning(f"Agent {agent_id} already registered, skipping")
            return

        logger.info(f"[EventBus] Registering agent: {agent_id}")

        for event_type in contract.consumes_events:
            handler_name = self._event_type_to_handler_name(event_type)

            if not hasattr(agent, handler_name):
                raise ValueError(
                    f"Agent {agent_id} contract violation: "
                    f"declares consumes_events=[{event_type}] but missing {handler_name}() method"
                )

            handler = getattr(agent, handler_name)
            self.subscribe(event_type, handler)

            logger.info(f"[EventBus] Auto-subscribed: {event_type} → {agent_id}.{handler_name}()")

        self.registered_agents[agent_id] = agent
        logger.info(
            f"[EventBus] Registered {agent_id} "
            f"(consumes: {contract.consumes_events}, produces: {contract.produces_events})"
        )

    @staticmethod
    def _event_type_to_handler_name(event_type: str) -> str:
        """Convert PascalCase event type to on_snake_case handler name.

        "OrderCreated" → "on_order_created"
        "UGCPhotoProcessed" → "on_ugc_photo_processed"
        """
        s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", event_type)
        snake_case = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s).lower()
        return f"on_{snake_case}"
