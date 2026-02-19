"""
SagaCoordinator — Multi-step workflow orchestration with compensation.

Implements the Saga pattern for distributed transactions:
- Execute steps sequentially
- On failure, compensate completed steps in reverse order
- Full execution tracking with metrics

Usage:
    coordinator = SagaCoordinator(
        name="order_processing",
        steps=[
            SagaStep("validate", ValidateSkill()),
            SagaStep("reserve", ReserveSkill(), compensate=release_fn),
            SagaStep("charge", ChargeSkill(), compensate=refund_fn),
            SagaStep("fulfill", FulfillSkill()),
        ],
    )

    result = await coordinator.execute(order, context)
    if not result.success:
        logger.error(f"Order failed at {result.failed_step}")
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Coroutine, Optional

from openforgeai.agents.protocols import Skill, SkillContext, SkillResult

logger = logging.getLogger(__name__)


class SagaState(str, Enum):
    """State machine states for saga execution."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    COMPENSATING = "compensating"
    COMPENSATED = "compensated"


# Type alias for compensation function
CompensateFunc = Callable[[Any, SkillContext], Coroutine[Any, Any, None]]


@dataclass
class SagaStep:
    """
    Single step in a saga.

    Attributes:
        name: Step identifier.
        skill: The skill to execute.
        compensate: Optional compensation function (rollback on failure).
        timeout_ms: Optional timeout in milliseconds.
    """
    name: str
    skill: Skill
    compensate: Optional[CompensateFunc] = None
    timeout_ms: Optional[int] = None


@dataclass
class StepExecution:
    """Record of a step execution."""
    step_name: str
    success: bool
    data: Any = None
    error: Optional[str] = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    duration_ms: int = 0


@dataclass
class SagaResult:
    """
    Result of saga execution.

    Attributes:
        success: Whether all steps succeeded.
        data: Final output data.
        state: Final saga state.
        steps: Execution records for each step.
        failed_step: Name of failed step (if any).
        error: Error message (if failed).
        compensated: Whether compensation was executed.
    """
    success: bool
    data: Any = None
    state: SagaState = SagaState.PENDING
    steps: list[StepExecution] = field(default_factory=list)
    failed_step: Optional[str] = None
    error: Optional[str] = None
    compensated: bool = False

    @property
    def total_duration_ms(self) -> int:
        """Total execution time across all steps."""
        return sum(s.duration_ms for s in self.steps)


class SagaCoordinator:
    """
    Orchestrates multi-step workflows with compensation.

    Features:
    - State machine for workflow progression
    - Compensation on failure (rollback completed steps in reverse)
    - Full execution tracking with metrics
    - Optional trace callback for observability

    Design Principles:
    - Each step is idempotent
    - Compensation is best-effort
    - State is tracked for observability
    """

    def __init__(
        self,
        name: str,
        steps: list[SagaStep],
        on_step_start: Optional[Callable[[str], None]] = None,
        on_step_end: Optional[Callable[[str, bool], None]] = None,
    ):
        """
        Initialize saga coordinator.

        Args:
            name: Saga name for logging/tracing.
            steps: List of saga steps to execute.
            on_step_start: Optional callback when a step starts.
            on_step_end: Optional callback when a step ends (name, success).
        """
        self.name = name
        self.steps = steps
        self._state = SagaState.PENDING
        self._on_step_start = on_step_start
        self._on_step_end = on_step_end

    @property
    def state(self) -> SagaState:
        """Current saga state."""
        return self._state

    async def execute(
        self,
        input: Any,
        context: SkillContext,
    ) -> SagaResult:
        """
        Execute saga with all steps.

        Steps run sequentially. On failure, completed steps are
        compensated in reverse order.

        Args:
            input: Initial input data (passed to first step).
            context: Skill context for tenant/trace isolation.

        Returns:
            SagaResult with all step execution records.
        """
        self._state = SagaState.RUNNING
        completed_steps: list[tuple[SagaStep, StepExecution]] = []
        current_data = input

        try:
            for step in self.steps:
                if self._on_step_start:
                    self._on_step_start(step.name)

                execution = await self._execute_step(
                    step=step,
                    input_data=current_data,
                    context=context,
                )

                if self._on_step_end:
                    self._on_step_end(step.name, execution.success)

                if not execution.success:
                    self._state = SagaState.COMPENSATING
                    logger.warning(
                        f"Saga '{self.name}' step '{step.name}' failed: {execution.error}"
                    )

                    compensated = await self._compensate(
                        completed_steps=completed_steps,
                        context=context,
                    )

                    self._state = (
                        SagaState.COMPENSATED if compensated else SagaState.FAILED
                    )

                    return SagaResult(
                        success=False,
                        state=self._state,
                        steps=[e for _, e in completed_steps] + [execution],
                        failed_step=step.name,
                        error=execution.error,
                        compensated=compensated,
                    )

                completed_steps.append((step, execution))
                current_data = execution.data

            # All steps succeeded
            self._state = SagaState.COMPLETED
            logger.info(f"Saga '{self.name}' completed successfully")

            return SagaResult(
                success=True,
                data=current_data,
                state=self._state,
                steps=[e for _, e in completed_steps],
            )

        except Exception as e:
            logger.exception(f"Saga '{self.name}' failed: {e}")
            self._state = SagaState.COMPENSATING

            compensated = await self._compensate(
                completed_steps=completed_steps,
                context=context,
            )

            self._state = (
                SagaState.COMPENSATED if compensated else SagaState.FAILED
            )

            return SagaResult(
                success=False,
                state=self._state,
                steps=[e for _, e in completed_steps],
                error=str(e),
                compensated=compensated,
            )

    async def _execute_step(
        self,
        step: SagaStep,
        input_data: Any,
        context: SkillContext,
    ) -> StepExecution:
        """Execute a single saga step."""
        start_time = time.time()
        started_at = datetime.now(timezone.utc)

        try:
            # Validate input
            errors = step.skill.validate_input(input_data)
            if errors:
                error_msg = f"Validation failed: {', '.join(errors)}"
                return StepExecution(
                    step_name=step.name,
                    success=False,
                    error=error_msg,
                    started_at=started_at,
                    completed_at=datetime.now(timezone.utc),
                    duration_ms=int((time.time() - start_time) * 1000),
                )

            # Execute skill
            result = await step.skill.execute(input_data, context)

            completed_at = datetime.now(timezone.utc)
            duration_ms = int((time.time() - start_time) * 1000)

            if result.success:
                return StepExecution(
                    step_name=step.name,
                    success=True,
                    data=result.data,
                    started_at=started_at,
                    completed_at=completed_at,
                    duration_ms=duration_ms,
                )
            else:
                return StepExecution(
                    step_name=step.name,
                    success=False,
                    error=result.error,
                    started_at=started_at,
                    completed_at=completed_at,
                    duration_ms=duration_ms,
                )

        except Exception as e:
            logger.exception(f"Step '{step.name}' raised exception: {e}")
            return StepExecution(
                step_name=step.name,
                success=False,
                error=str(e),
                started_at=started_at,
                completed_at=datetime.now(timezone.utc),
                duration_ms=int((time.time() - start_time) * 1000),
            )

    async def _compensate(
        self,
        completed_steps: list[tuple[SagaStep, StepExecution]],
        context: SkillContext,
    ) -> bool:
        """
        Compensate completed steps in reverse order.

        Returns:
            True if all compensations succeeded.
        """
        all_compensated = True

        for step, execution in reversed(completed_steps):
            if step.compensate is None:
                logger.debug(f"Step '{step.name}' has no compensation function")
                continue

            try:
                await step.compensate(execution.data, context)
                logger.info(f"Compensated step '{step.name}'")
            except Exception as e:
                logger.error(f"Compensation failed for '{step.name}': {e}")
                all_compensated = False

        return all_compensated
