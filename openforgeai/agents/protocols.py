"""
Skill Protocol — Polymorphic interface for composable agent skills.

Core types:
- SkillContext: Immutable context passed to all skills
- SkillResult: Unified result with success/error/metrics
- Skill: Protocol that all skills must implement

Design Rules:
- Skills MUST be idempotent
- Skills MUST NOT have side effects (use ports for I/O)
- Skills SHOULD be < 50 lines of logic
- Skills SHOULD be reusable across agents

Usage:
    class MySkill:
        @property
        def name(self) -> str:
            return "my_skill"

        @property
        def version(self) -> str:
            return "1.0.0"

        async def execute(
            self,
            input: MyInput,
            context: SkillContext,
        ) -> SkillResult[MyOutput]:
            return SkillResult.ok(MyOutput(...))
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, Optional, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel


# Type Variables
TInput = TypeVar("TInput", contravariant=True)
TOutput = TypeVar("TOutput", covariant=True)
TSchema = TypeVar("TSchema", bound=BaseModel)


@dataclass(frozen=True)
class SkillContext:
    """
    Immutable context passed to all skills.

    Provides:
    - Tenant isolation (tenant_id)
    - Trace correlation (trace_id)
    - User context (user_id)
    - Learned preferences (preferences)
    - Arbitrary metadata (metadata)
    """
    tenant_id: str
    trace_id: str
    user_id: Optional[str] = None
    preferences: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)

    def with_metadata(self, **kwargs: Any) -> "SkillContext":
        """Create new context with additional metadata."""
        new_metadata = {**self.metadata, **kwargs}
        return SkillContext(
            tenant_id=self.tenant_id,
            trace_id=self.trace_id,
            user_id=self.user_id,
            preferences=self.preferences,
            metadata=new_metadata,
        )


@dataclass
class SkillResult(Generic[TOutput]):
    """
    Unified result from all skills.

    Attributes:
        success: Whether the skill executed successfully.
        data: The output data (typed via generic).
        error: Error message if failed.
        metrics: Execution metrics (latency_ms, tokens, cost, etc.).
        trace_id: Trace correlation ID.
    """
    success: bool
    data: Optional[TOutput] = None
    error: Optional[str] = None
    metrics: dict = field(default_factory=dict)
    trace_id: Optional[str] = None

    @classmethod
    def ok(cls, data: TOutput, **metrics: Any) -> "SkillResult[TOutput]":
        """Create successful result."""
        return cls(success=True, data=data, metrics=metrics)

    @classmethod
    def fail(cls, error: str, **metrics: Any) -> "SkillResult[TOutput]":
        """Create failed result."""
        return cls(success=False, error=error, metrics=metrics)


@runtime_checkable
class Skill(Protocol[TInput, TOutput]):
    """
    Polymorphic skill interface.

    ALL skills MUST implement this protocol for composability.
    This enables skills to be reused by multiple agents.

    Design Rules:
    - MUST be idempotent
    - MUST NOT have side effects (use ports for I/O)
    - SHOULD be < 50 lines of logic
    - SHOULD be reusable across agents
    """

    @property
    def name(self) -> str:
        """Unique skill identifier."""
        ...

    @property
    def version(self) -> str:
        """Skill version for compatibility."""
        ...

    async def execute(
        self,
        input: TInput,
        context: SkillContext,
    ) -> SkillResult[TOutput]:
        """Execute the skill. MUST be idempotent."""
        ...

    def validate_input(self, input: TInput) -> list[str]:
        """Validate input before execution. Returns list of errors."""
        ...
