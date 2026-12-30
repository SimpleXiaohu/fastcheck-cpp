# FastCheck: contract-guided C++ feedback loop

FastCheck is a first prototype for a fast, incremental feedback loop around
small C++ functions. It does not modify the compiler and it does not claim a
proof. Version 0 turns a small contract into deterministic boundary cases plus
seeded random calls, compiles one native harness, and checks the postcondition.

The purpose of v0 is to validate the authoring workflow and the result format
before adding a Clang-based source frontend or symbolic analysis.

## Contract syntax

Put one `@fastcheck` block at the top of a standalone `.cpp` translation unit:

```cpp
// @fastcheck function: clamp
// @fastcheck args: x:int, lo:int, hi:int
// @fastcheck requires: lo <= hi
// @fastcheck ensures: lo <= result && result <= hi
```

The function must be a callable free function in that translation unit. `args`
lists the names and scalar types used by the function. In `requires`, arguments
are in scope. In `ensures`, arguments and `result` are in scope. Multiple
`requires` or `ensures` lines are combined with logical AND. The initial
prototype supports `int` and `long long` arguments and non-void scalar returns.

## Run

```sh
python3 fastcheck.py examples/clamp.cpp
```

The harness includes the source file, compiles it once with the configured C++
compiler, then runs the generated cases. Use `--samples N` to change the number
of seeded random cases, `--seed N` for repeatability, and `--compiler PATH` to
select a compiler.

## Result meaning

- `COUNTEREXAMPLE`: a generated input satisfied `requires` and violated
  `ensures`.
- `NO_VIOLATION_FOUND`: all generated inputs satisfying `requires` also
  satisfied `ensures`.
- `UNKNOWN`: parsing, compilation, execution, or a runtime sanitizer failed.

`NO_VIOLATION_FOUND` is not a proof. The generator samples a tiny subset of the
input domain and can miss bugs. The prototype is intended for fast iteration
with an LLM, not for security-critical assurance.

## Current boundaries

- One contract block and one free function per source file.
- Pure, deterministic functions only; stateful behavior is outside the v0
  contract.
- `int` and `long long` arguments; return values must be streamable.
- No `old(...)`, heap model, loop invariant, templates, overload selection,
  symbolic execution, or interprocedural proof.
- The source file must not define `main` because the generated harness includes
  it directly.

## Next design step

Replace the sampling backend with a local symbolic/abstract checker while
preserving the contract format and three-valued result protocol. A Clang AST
frontend can later provide reliable function discovery and type information;
the current prototype intentionally keeps the checking core independent of
Clang.
