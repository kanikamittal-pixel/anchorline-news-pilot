# SDLC status (follows the SDLC Agent workflow: new_project)

This project is run through the same stage and gate model as the SDLC Agent (`kanikamittal-pixel/sdlc-agent`):
`DISCOVERY -> REQUIREMENTS -> DATA_MODEL -> HLD -> LLD -> IMPLEMENTATION -> VERIFICATION -> READY_FOR_RELEASE`.
Core rule carried over: **the application and the human own state and approval; the LLM only proposes.**
Claude drafted every document below. **Only the human approves a gate.** Nothing here is pre-approved.

| Stage | Required artifacts | Draft | Approved by human |
|---|---|---|---|
| DISCOVERY | brief (the original spec) | done | n/a |
| REQUIREMENTS | [requirements](requirements.md) | done | PENDING |
| DATA_MODEL | [data-model](data-model.md) | done | PENDING |
| HLD | [HLD](architecture/HLD.md), [threat-model](security/threat-model.md) | done | PENDING |
| LLD | [LLD](architecture/LLD.md), [implementation-plan](implementation-plan.md), [deployment-plan](operations/deployment-plan.md) | done | PENDING |
| IMPLEMENTATION | code (see implementation plan for what is built) | partial | n/a |
| VERIFICATION | [verification-report](verification-report.md) | partial (built parts only) | PENDING |

Decisions are recorded as ADRs in `docs/decisions/` and are superseded, never deleted.
Design-time analysis here is not a formal security audit or compliance certification.
Note: stages were drafted retroactively for code already written (steps 1-3); that is stated, not hidden.
