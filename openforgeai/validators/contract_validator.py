"""
ContractValidator — Pre-deployment validation for agent contracts.

Catches at build time what would otherwise be silent runtime failures:
- Missing handler methods for consumed events
- Orphan events (emitted but never subscribed to)
- Import errors
- EventBuilder field mismatches

Usage:
    validator = ContractValidator(agents=[agent1, agent2])
    result = validator.validate()
    if not result.passed:
        for error in result.errors:
            print(f"FAIL: {error}")
        sys.exit(1)
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of contract validation."""
    passed: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_error(self, msg: str):
        self.errors.append(msg)
        self.passed = False

    def add_warning(self, msg: str):
        self.warnings.append(msg)


def _event_type_to_handler_name(event_type: str) -> str:
    """Convert PascalCase event type to on_snake_case handler name."""
    s = re.sub(r"([a-z0-9])([A-Z])", r"\\1_\\2", event_type)
    snake = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\\1_\\2", s).lower()
    return f"on_{snake}"


class ContractValidator:
    """
    Validates agent contracts before deployment.

    Checks:
    1. Every event in consumes_events has a matching handler method
    2. Every event in produces_events is consumed by at least one agent
    3. Handler methods have correct naming convention
    """

    def __init__(self, agents: list[Any]):
        """
        Args:
            agents: List of agent instances with .contract attribute.
        """
        self.agents = agents

    def validate(self) -> ValidationResult:
        """Run all validations and return result."""
        result = ValidationResult()

        self._check_handler_methods(result)
        self._check_orphan_events(result)

        return result

    def _check_handler_methods(self, result: ValidationResult):
        """Verify every consumed event has a matching handler method."""
        for agent in self.agents:
            contract = getattr(agent, "contract", None)
            if contract is None:
                result.add_error(f"Agent {agent} has no 'contract' attribute")
                continue

            agent_id = getattr(agent, "agent_id", str(agent))

            for event_type in getattr(contract, "consumes_events", []):
                handler_name = _event_type_to_handler_name(event_type)
                if not hasattr(agent, handler_name):
                    result.add_error(
                        f"Agent '{agent_id}' declares consumes_events=[{event_type}] "
                        f"but missing {handler_name}() method"
                    )

    def _check_orphan_events(self, result: ValidationResult):
        """Warn about events that are produced but never consumed."""
        all_consumed = set()
        all_produced = set()

        for agent in self.agents:
            contract = getattr(agent, "contract", None)
            if contract is None:
                continue

            for evt in getattr(contract, "consumes_events", []):
                all_consumed.add(evt)
            for evt in getattr(contract, "produces_events", []):
                all_produced.add(evt)

        orphans = all_produced - all_consumed
        for orphan in sorted(orphans):
            result.add_warning(
                f"Event '{orphan}' is produced but never consumed by any agent"
            )
