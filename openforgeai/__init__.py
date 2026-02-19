"""
OpenForgeAI — Open-source agentic architecture for production systems.

Core components:
- EventBus: Pub/sub agent communication
- EventBuilder: Fluent event construction
- DomainEvent: Base event type
- HandlerContext: Async-safe per-invocation context
- SagaCoordinator: Multi-step orchestration with compensation
- SkillResult / SkillContext: Skill execution contracts

Usage:
    from openforgeai import EventBus, EventBuilder, DomainEvent

    bus = EventBus()
    bus.register_agent(my_agent)
    await bus.publish(my_event)
"""

from openforgeai.events.base import DomainEvent
from openforgeai.events.builder import EventBuilder
from openforgeai.events.bus import EventBus
from openforgeai.agents.context import HandlerContext, _handler_context
from openforgeai.agents.protocols import Skill, SkillContext, SkillResult
from openforgeai.sagas.coordinator import SagaCoordinator, SagaStep, SagaResult, SagaState
from openforgeai.validators.contract_validator import ContractValidator

__version__ = "0.1.0"

__all__ = [
    "DomainEvent",
    "EventBuilder",
    "EventBus",
    "HandlerContext",
    "Skill",
    "SkillContext",
    "SkillResult",
    "SagaCoordinator",
    "SagaStep",
    "SagaResult",
    "SagaState",
    "ContractValidator",
]
