# Profile: `sdd-core` (Always Enabled)

Audit the PR strictly against the provided SDD specification(s):

1. **Contract Fidelity (`REQ-*` & §4):** Verify every in-scope `REQ-*`, public input/output shape, exit code, and error contract is accurately implemented without silent defaults or loosened validation.
2. **Non-Goals & Blast Radius (§2):** Flag any implemented Non-Goal, drive-by refactor outside the PR's scope, or unrequested dependency addition.
3. **Invariants & Failure Modes (§5):** Verify critical invariants hold across edge cases (null/empty inputs, idempotency, zero secret leakage, fail-fast bounds, no partial corrupted writes).
4. **Acceptance Coverage (`TC-*` & §6):** Report any `TC-*` scenario missing meaningful automated verification or relying on tautological assertions in `coverage_gaps`.
5. **Exception & Error Hygiene:** Flag swallowed exception causes, generic catch-all masking operational errors, or missing diagnostic context.

**Severity Guidance:**
- `Critical`: Violates a spec invariant, security/secret boundary, Non-Goal safety rule, or core `REQ-*` contract.
- `High`: Missing `TC-*` test coverage, subtle edge-case/idempotency/error-handling bug, or public contract mismatch.
- `Minor`: Non-blocking clarity, naming, or test-strength improvement.
- `Nit`: Optional idiomatic polish.

Report **exceptions only**—do not pad output with praise or passing items.
