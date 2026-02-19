# The 17 Laws of Agentic Engineering

> Battle-tested rules from production agentic systems. Each law was born from a real failure.

## Architecture Laws

| # | Law | Description |
|---|-----|-------------|
| 1 | **Contracts have handlers** | If `consumes_events` declares an event, the agent MUST have `on_event_type()` method |
| 2 | **Coordinators emit, never call** | Coordinators publish events. They never call `skill.execute()` directly |
| 3 | **Sagas track via events** | Steps complete on event arrival, not `await skill.execute()` |
| 4 | **No orphan events** | Every emitted event MUST have at least one subscriber |

## Process Laws

| # | Law | Description |
|---|-----|-------------|
| 5 | **Search before create** | Before building anything, search for existing code that does it |
| 6 | **PRD before code** | Understand the problem. Write a spec. Get approval. THEN code |
| 7 | **Verify before done** | Run checks, show output. If it fails, it's NOT DONE |
| 8 | **No placeholder data** | Hardcoded/mock data = INCOMPLETE, not "done" |
| 9 | **No documentation theater** | Working code > beautiful docs |
| 10 | **No false confidence** | Show proof, not hopes. "This DOES work, here's proof" |

## Session Laws

| # | Law | Description |
|---|-----|-------------|
| 11 | **Read before act** | Read session memory and relevant docs before starting work |
| 12 | **Write before end** | Update session memory before ending a session |
| 13 | **Use the index** | Use code indexes for O(1) lookups instead of grep/find |

## Quality Laws

| # | Law | Description |
|---|-----|-------------|
| 14 | **Imports are code** | Every symbol used MUST be imported. No "it'll work at runtime" |
| 15 | **Match the API** | Read method signature before calling. `**kwargs` != positional args |
| 16 | **Definition of done** | Imports OK, Signatures OK, Required fields OK, Actually runs, Validator passes |
| 17 | **Verify interfaces before use** | READ model/RPC definition, validate locally, smoke test after deploy |

## Why These Laws Exist

Each law was created because violating it caused a production failure:

- **Law 1**: An agent declared `consumes_events=["PaymentReceived"]` but had no `on_payment_received()` method. Events were silently dropped. Payments went unprocessed for 6 hours.

- **Law 4**: A skill emitted `InvoiceGenerated` but no agent consumed it. The event fired into the void. Zero errors logged. Customer invoices never sent.

- **Law 14**: Code referenced `EventBuilder` without importing it. Local tests passed (module was cached). Production crashed on cold start.

- **Law 17**: Called a Pydantic model constructor with guessed field names. Compiled fine. Runtime ValidationError on the first real request.

## Enforcing the Laws

Use the `ContractValidator` to catch violations at build time:

```python
from openforgeai import ContractValidator

validator = ContractValidator(agents=[agent1, agent2, agent3])
result = validator.validate()

if not result.passed:
    for error in result.errors:
        print(f"FAIL: {error}")
    sys.exit(1)

for warning in result.warnings:
    print(f"WARN: {warning}")
```

Add this to your CI/CD pipeline. If the validator fails, the deploy fails.
