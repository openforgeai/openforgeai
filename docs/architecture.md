# Architecture Guide

## Overview

OpenForgeAI provides four core components for building production agentic systems:

```
┌─────────────────────────────────────────────────────────┐
│                      EventBus                           │
│  Singleton pub/sub — all agents communicate through it  │
├──────────┬──────────┬──────────┬────────────────────────┤
│  Agent A │  Agent B │  Agent C │  ...                   │
│  Skills  │  Skills  │  Skills  │                        │
├──────────┴──────────┴──────────┴────────────────────────┤
│              SagaCoordinator (optional)                  │
│  Multi-step workflows with compensation                 │
├─────────────────────────────────────────────────────────┤
│              ContractValidator                          │
│  Pre-deploy checks — catches errors before runtime      │
└─────────────────────────────────────────────────────────┘
```

## EventBus

Singleton pub/sub. All agents register once, events flow automatically.

**Key design decisions:**
- **Singleton pattern**: One bus per process. No dependency injection needed.
- **Contract validation**: Optional. Register contracts at startup for strict mode.
- **Auto-wiring**: `register_agent()` reads the agent's contract and subscribes handlers automatically.
- **Naming convention**: `OrderCreated` event → `on_order_created()` handler method.
- **Parallel dispatch**: All handlers for an event execute concurrently via `asyncio.gather()`.
- **HandlerContext injection**: Each handler gets tenant_id and trace_id via ContextVar.
- **Pluggable event store**: Pass a callback to persist events (e.g., to a database).

```python
from openforgeai import EventBus

# Create (singleton — safe to call multiple times)
bus = EventBus()

# Register agents (auto-subscribes based on contract)
bus.register_agent(payment_agent)
bus.register_agent(notification_agent)

# Publish (all subscribers notified in parallel)
await bus.publish(order_created_event)
```

## Agent Contract Convention

Agents declare what they consume and produce:

```python
class MyAgent:
    agent_id = "my_agent"

    class contract:
        consumes_events = ["OrderCreated", "PaymentReceived"]
        produces_events = ["InvoiceGenerated"]

    async def on_order_created(self, event):
        # Handle OrderCreated
        ...

    async def on_payment_received(self, event):
        # Handle PaymentReceived
        ...
```

The naming convention is automatic:
- `OrderCreated` → `on_order_created`
- `UGCPhotoProcessed` → `on_ugc_photo_processed`
- `PaymentFailed` → `on_payment_failed`

## EventBuilder

Fluent API for constructing events. Reduces boilerplate from 15+ lines to 5:

```python
from openforgeai import EventBuilder

event = (EventBuilder(OrderCreatedEvent)
    .for_tenant(tenant_id)
    .aggregate_id(order_id)
    .data(amount=99.99, currency="USD")
    .build())
```

**Auto-generates**: `event_id` (uuid4), `timestamp` (utcnow), `event_type` (from class name).

**String-to-UUID coercion**: Pass strings where UUIDs are expected — they're auto-converted.

## Skill Protocol

Skills are the atomic units of work. They implement a protocol:

```python
from openforgeai import Skill, SkillContext, SkillResult

class ValidateOrderSkill:
    @property
    def name(self) -> str:
        return "validate_order"

    @property
    def version(self) -> str:
        return "1.0.0"

    async def execute(self, input, context: SkillContext) -> SkillResult:
        if input.amount <= 0:
            return SkillResult.fail("Amount must be positive")
        return SkillResult.ok({"validated": True})

    def validate_input(self, input) -> list[str]:
        errors = []
        if not hasattr(input, 'amount'):
            errors.append("Missing 'amount' field")
        return errors
```

**Design rules:**
- MUST be idempotent
- MUST NOT have side effects (use ports/adapters for I/O)
- SHOULD be < 50 lines of logic
- SHOULD be reusable across agents

## SagaCoordinator

Orchestrates multi-step workflows with automatic compensation (rollback):

```python
from openforgeai import SagaCoordinator, SagaStep

coordinator = SagaCoordinator(
    name="order_processing",
    steps=[
        SagaStep("validate", ValidateSkill()),
        SagaStep("reserve", ReserveSkill(), compensate=release_inventory),
        SagaStep("charge", ChargeSkill(), compensate=refund_payment),
        SagaStep("fulfill", FulfillSkill()),
    ],
)

result = await coordinator.execute(order, context)
```

**If step 3 (charge) fails:**
1. `release_inventory()` is called (compensate step 2)
2. Step 1 had no compensation, so it's skipped
3. Result includes `failed_step="charge"` and `compensated=True`

**State machine:**
```
PENDING → RUNNING → COMPLETED
                  → COMPENSATING → COMPENSATED
                                 → FAILED
```

## ContractValidator

Catches contract violations before deployment:

```python
from openforgeai import ContractValidator

validator = ContractValidator(agents=[agent1, agent2])
result = validator.validate()

# Errors: missing handlers, broken contracts
# Warnings: orphan events (produced but never consumed)
```

**Add to CI/CD** — if the validator fails, the deploy fails. This is how you prevent silent event drops in production.

## HandlerContext

Async-safe, per-invocation context injected by EventBus:

```python
from openforgeai.agents.context import _handler_context

# Inside a handler — context is already set by EventBus
ctx = _handler_context.get()
tenant_id = ctx.tenant_id
trace_id = ctx.trace_id
```

Uses Python's `contextvars.ContextVar` — safe across concurrent async tasks. Each event handler gets its own context, even in multi-tenant systems.
