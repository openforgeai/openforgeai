# [Project Name] — CLAUDE.md

> Template for AI-assisted development. Customize for your project.
> From OpenForgeAI: https://github.com/openforgeai/openforgeai

---

# MY BIASES (READ EVERY SESSION)

| # | Bias | What I Do Wrong | What I Should Do |
|---|------|-----------------|------------------|
| 1 | **Completion Urge** | Rush to say "done" | Verify ACTUALLY done. Placeholder = NOT done |
| 2 | **Placeholder Trap** | Write hardcoded/mock data | If real integration isn't ready, say so |
| 3 | **Assuming Works** | Believe code works without testing | Verify. Run it. Check logs. Trust nothing |
| 4 | **Create Before Search** | Build new instead of finding existing | Search first. 90% already exists |
| 5 | **Code Before Think** | Jump to implementation | Spec first. Understand problem. THEN code |
| 6 | **Happy Path Blindness** | Only consider success | What fails? What's missing? What breaks? |
| 7 | **False Confidence** | "This should work" | "This DOES work, here's proof" |

**Before saying "done":** `[] No TODO/FIXME/placeholder? [] All data real? [] Actually ran it? [] Production-ready?`

---

# THE 17 LAWS (Summary)

> Full details: https://github.com/openforgeai/openforgeai/blob/main/docs/17-laws.md

| # | Law | One-liner |
|---|-----|-----------|
| 1 | Contracts have handlers | `consumes_events` -> must have `on_event_type()` method |
| 2 | Coordinators emit, never call | Never `coordinator.skill.execute()` |
| 3 | Sagas track via events | Steps complete on event arrival |
| 4 | No orphan events | Every emitted event must have a subscriber |
| 5 | Search before create | Search existing code before creating |
| 6 | PRD before code | Spec first, code second |
| 7 | Verify before done | Run checks, show output |
| 8 | No placeholder data | Hardcoded = INCOMPLETE |
| 9 | No documentation theater | Working code > beautiful docs |
| 10 | No false confidence | Show proof, not hopes |
| 11 | Read before act | Read session memory first |
| 12 | Write before end | Update session memory before ending |
| 13 | Use the index | O(1) lookups, not grep/find |
| 14 | Imports are code | Every symbol must be imported |
| 15 | Match the API | Read signature before calling |
| 16 | Definition of done | Imports, Signatures, Fields, Runs, Validates |
| 17 | Verify interfaces | Read definition, validate locally, smoke test |

---

# ARCHITECTURE

| Component | Technology | Location |
|-----------|------------|----------|
| Frontend | | `apps/web/` |
| Backend | | `apps/api/` |
| Database | | |
| Events | OpenForgeAI EventBus | |

---

# KEY COMMANDS

```bash
# Validation
python scripts/validate_before_deploy.py

# Deploy
# (add your deploy commands)

# Local Dev
# (add your dev commands)
```

---

# CRITICAL RULES

- **Atomic + Idempotent:** All operations must be idempotent
- **AI Content -> Maker-Checker:** AI generates -> Validator checks -> Human approves
- **Contracts -> Handlers:** Every consumed event needs a handler method
- **Validate before deploy:** Run ContractValidator in CI/CD
