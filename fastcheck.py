#!/usr/bin/env python3
"""Fast contract-guided C++ sampling prototype (not a proof checker)."""

from __future__ import annotations

import argparse
import itertools
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path


ARG_RE = re.compile(r"([A-Za-z_]\w*)\s*:\s*(int|long long)\Z")
IDENT_RE = re.compile(r"[A-Za-z_]\w*(?:::[A-Za-z_]\w*)*\Z")
CONTRACT_RE = re.compile(r"^\s*//\s*@fastcheck\s+(function|args|requires|ensures):\s*(.*?)\s*$")


class ContractError(Exception):
    pass


def read_contract(source: Path) -> tuple[str, list[tuple[str, str]], list[str], list[str]]:
    fields: dict[str, list[str]] = {"function": [], "args": [], "requires": [], "ensures": []}
    for line in source.read_text(encoding="utf-8").splitlines():
        match = CONTRACT_RE.match(line)
        if match:
            fields[match.group(1)].append(match.group(2))

    if len(fields["function"]) != 1:
        raise ContractError("expected exactly one '@fastcheck function: NAME' line")
    function = fields["function"][0]
    if not IDENT_RE.fullmatch(function):
        raise ContractError("function must be a simple or namespace-qualified C++ name")
    if len(fields["args"]) != 1:
        raise ContractError("expected exactly one '@fastcheck args: name:type, ...' line")
    args: list[tuple[str, str]] = []
    for item in fields["args"][0].split(","):
        match = ARG_RE.fullmatch(item.strip())
        if not match:
            raise ContractError(f"unsupported argument declaration: {item.strip()!r}")
        args.append((match.group(1), match.group(2)))
    if len({name for name, _ in args}) != len(args):
        raise ContractError("argument names must be unique")
    if not fields["ensures"]:
        raise ContractError("at least one '@fastcheck ensures: ...' line is required")
    return function, args, fields["requires"], fields["ensures"]


def build_cases(args: list[tuple[str, str]], random_samples: int, seed: int) -> list[tuple[int, ...]]:
    rng = random.Random(seed)
    boundaries = (-2, -1, 0, 1, 2)
    cases: list[tuple[int, ...]] = []
    # Small Cartesian boundary grid, capped to keep generation predictable.
    for row in itertools.islice(itertools.product(boundaries, repeat=len(args)), 4096):
        cases.append(tuple(row))
    # Include values close to each scalar type's representable edges.
    for index, (_, kind) in enumerate(args):
        lo, hi = (-(2**31), 2**31 - 1) if kind == "int" else (-(2**63), 2**63 - 1)
        for edge in (lo, lo + 1, hi - 1, hi):
            row = [0] * len(args)
            row[index] = edge
            cases.append(tuple(row))
    for _ in range(random_samples):
        row = []
        for _, kind in args:
            lo, hi = (-(2**31), 2**31 - 1) if kind == "int" else (-(2**63), 2**63 - 1)
            row.append(rng.randint(lo, hi))
        cases.append(tuple(row))
    return list(dict.fromkeys(cases))


def cpp_literal(value: int, kind: str) -> str:
    if kind == "long long":
        if value == -(2**63):
            return "(-9223372036854775807LL - 1LL)"
        return f"{value}LL"
    return str(value)


def make_harness(source: Path, function: str, args: list[tuple[str, str]],
                 requires: list[str], ensures: list[str],
                 cases: list[tuple[int, ...]]) -> str:
    include_path = str(source.resolve()).replace("\\", "\\\\").replace('"', '\\"')
    req = " && ".join(f"({expr})" for expr in requires) if requires else "true"
    post = " && ".join(f"({expr})" for expr in ensures)
    lines = [
        "#include <cstddef>",
        "#include <iostream>",
        f'#include "{include_path}"',
        "int main() {",
        "  std::size_t checked = 0;",
    ]
    for case_no, values in enumerate(cases):
        bindings = ", ".join(
            f"{kind} {name} = {cpp_literal(value, kind)};"
            for (name, kind), value in zip(args, values)
        )
        call = f"{function}({', '.join(name for name, _ in args)})"
        lines.extend([
            "  {",
            f"    {bindings}",
            f"    if ({req}) {{",
            f"      auto result = {call};",
            f"      if (!({post})) {{",
        ])
        print_expr = ' << "," << '.join(name for name, _ in args)
        lines.extend([
            f'        std::cerr << "COUNTEREXAMPLE case={case_no} inputs=" << {print_expr}',
            '                  << " result=" << result << "\\n";',
            "        return 1;",
            "      }",
            "      ++checked;",
            "    }",
            "  }",
        ])
    lines.extend([
        '  std::cout << "NO_VIOLATION_FOUND checked=" << checked << " generated="',
        f"            << {len(cases)} << '\\n';",
        "  return 0;",
        "}",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--samples", type=int, default=1024, help="seeded random cases (default: 1024)")
    parser.add_argument("--seed", type=int, default=1, help="random seed (default: 1)")
    parser.add_argument("--compiler", default="g++", help="C++ compiler executable (default: g++)")
    parser.add_argument("--std", default="c++20", help="C++ language standard (default: c++20)")
    parser.add_argument("--timeout", type=float, default=10.0,
                        help="per-process timeout in seconds (default: 10)")
    options = parser.parse_args()

    source = options.source.resolve()
    if not source.is_file():
        print(f"UNKNOWN: source file not found: {source}", file=sys.stderr)
        return 2
    if options.samples < 0:
        print("UNKNOWN: --samples must be non-negative", file=sys.stderr)
        return 2
    try:
        function, args, requires, ensures = read_contract(source)
        cases = build_cases(args, options.samples, options.seed)
        harness = make_harness(source, function, args, requires, ensures, cases)
    except (ContractError, OSError) as exc:
        print(f"UNKNOWN: {exc}", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="fastcheck-") as temp_dir:
        temp = Path(temp_dir)
        harness_path = temp / "harness.cpp"
        binary_path = temp / "harness"
        harness_path.write_text(harness, encoding="utf-8")
        command = [options.compiler, f"-std={options.std}", "-O1", "-fsanitize=undefined",
                   "-fno-sanitize-recover=undefined", str(harness_path), "-o", str(binary_path)]
        try:
            compiled = subprocess.run(command, text=True, capture_output=True,
                                      timeout=options.timeout)
        except subprocess.TimeoutExpired:
            print("UNKNOWN: C++ harness compilation timed out", file=sys.stderr)
            return 2
        if compiled.returncode != 0:
            print("UNKNOWN: C++ harness compilation failed", file=sys.stderr)
            sys.stderr.write(compiled.stderr)
            return 2
        try:
            run = subprocess.run([str(binary_path)], text=True, capture_output=True,
                                 timeout=options.timeout)
        except subprocess.TimeoutExpired:
            print("UNKNOWN: generated harness execution timed out", file=sys.stderr)
            return 2
        if run.returncode == 1 and run.stderr.startswith("COUNTEREXAMPLE "):
            print(run.stderr.strip())
            return 1
        if run.returncode != 0:
            print("UNKNOWN: generated harness failed at runtime", file=sys.stderr)
            if run.stdout:
                sys.stderr.write(run.stdout)
            if run.stderr:
                sys.stderr.write(run.stderr)
            return 2
        print(run.stdout.strip())
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
