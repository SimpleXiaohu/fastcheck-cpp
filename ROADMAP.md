# FastCheck roadmap

## Goal

Give an LLM coding loop fast, local feedback on C++ function contracts. The
tool favors short latency and useful counterexamples. It reports what it
actually checked and does not turn sampling into a proof claim.

## Milestones

### M0 — Contract feedback prototype

- [x] Define a compact `requires` / `ensures` comment format.
- [x] Generate deterministic boundary cases and seeded random calls.
- [x] Compile one harness and return `COUNTEREXAMPLE`,
      `NO_VIOLATION_FOUND`, or `UNKNOWN`.
- [ ] Run the example and fix prototype defects.

### M1 — Stabilize the feedback loop

- [ ] Add small positive and negative examples with expected diagnostics.
- [ ] Make generated cases and reports reproducible.
- [ ] Handle precondition filtering and sanitizer failures distinctly.
- [ ] Measure edit-to-result latency on small standalone functions.

### M2 — Improve input generation

- [ ] Add user-declared input ranges and boundary values.
- [ ] Add relational generators for preconditions so valid cases are not
      mostly discarded.
- [ ] Minimize failing inputs before reporting them.

### M3 — Add a fast local analysis backend

- [ ] Define the supported expression and control-flow subset.
- [ ] Add interval reasoning for integer expressions and branch conditions.
- [ ] Add a strict per-query budget and preserve `UNKNOWN` on timeout.
- [ ] Keep sampling as a fallback for unsupported constructs.

### M4 — Incremental C++ frontend

- [ ] Read compile commands and source locations through Clang tooling.
- [ ] Discover annotated functions and resolve types from the AST.
- [ ] Cache summaries by function body, contract, and relevant callee summaries.
- [ ] Recheck only changed functions and affected callers.

## First-version boundaries

The current prototype supports one free function per source file, scalar
`int` / `long long` arguments, deterministic functions, and contracts written
as C++ expressions. Sampling results are bug-finding evidence only. Heap
state, templates, overload selection, loop invariants, concurrency, and a
whole-program proof are out of scope for M0.

## Project decisions to revisit

- Keep contracts in comments for the prototype; evaluate custom attributes
  after AST integration exists.
- Prefer a Clang frontend over a Clang fork.
- Optimize the common path for low latency and clear counterexamples; never
  report a timeout or unsupported construct as success.
